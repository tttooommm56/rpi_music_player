"""Service de conversion : surveillance de l'inbox et synchronisation des playlists (F09)."""

from __future__ import annotations

import csv
import logging
import os
import shutil
import socket
import time
from pathlib import Path
from typing import Callable

from converter.inbox import (
    InboxFile,
    PLAYLIST_SUFFIXES,
    StabilityTracker,
    list_playlists,
    playlist_name,
    split_latest,
)
from converter.sync import (
    DELETING_NAME,
    compute_sync,
    load_manifest,
    make_entry,
    now_iso,
    order_entries,
    remove_from_archive,
    save_manifest,
    write_json_atomic,
)
from converter.playlist_to_mp3 import Track, download_track, read_tracks

log = logging.getLogger(__name__)

POLL_INTERVAL_S = 5.0
RETRY_INTERVAL_S = 60.0
BITRATE = "192"
STATUS_NAME = "converter.json"
REQUIRED_TOOLS = ("yt-dlp", "ffmpeg", "ffprobe")

IDLE = "idle"
WAITING_NETWORK = "waiting_network"
CONVERTING = "converting"
ERROR = "error"

# Résultats du traitement d'un CSV
DONE = "done"
REJECTED = "rejected"
SKIPPED = "skipped"
RETRY = "retry"


def network_available(host: str = "www.youtube.com", port: int = 443, timeout: float = 5.0) -> bool:
    try:
        socket.create_connection((host, port), timeout=timeout).close()
    except OSError:
        return False
    return True


def tools_available() -> bool:
    missing = [tool for tool in REQUIRED_TOOLS if shutil.which(tool) is None]
    if missing:
        log.error("converter: outil(s) manquant(s) : %s", ", ".join(missing))
    return not missing


class Converter:
    def __init__(
        self,
        inbox: str | Path,
        music: str | Path,
        state_dir: str | Path,
        download: Callable[..., Path | None] = download_track,
        network_check: Callable[[], bool] = network_available,
        tools_check: Callable[[], bool] = tools_available,
    ) -> None:
        self.inbox = Path(inbox)
        self.music = Path(music)
        self.state_dir = Path(state_dir)
        self._download = download
        self._network_ok = network_check
        self._tools_ok = tools_check
        self._tracker = StabilityTracker()
        self.status: dict = {"state": IDLE}

    # --- statut -----------------------------------------------------------

    def _set_status(self, state: str, **fields) -> None:
        last_result = self.status.get("last_result")
        self.status = {"state": state, **fields}
        if "last_result" not in fields and last_result:
            self.status["last_result"] = last_result
        self.status["updated"] = now_iso()
        try:
            self.state_dir.mkdir(parents=True, exist_ok=True)
            write_json_atomic(self.state_dir / STATUS_NAME, self.status)
        except OSError as exc:
            log.warning("converter: écriture du statut impossible (%s)", exc)

    # --- cycle principal ----------------------------------------------------

    def tick(self) -> float:
        """Une scrutation de l'inbox. Retourne le délai avant la suivante."""
        stable = self._tracker.update(list_playlists(self.inbox))
        ready, superseded = split_latest(stable)
        for item in superseded:
            log.info("converter: %s remplacé par une playlist plus récente, archivé", item.path.name)
            self._move(item.path, self.inbox / "archived")
        if not ready:
            if self.status.get("state") == WAITING_NETWORK:
                self._set_status(IDLE)
            return POLL_INTERVAL_S
        for item in ready:
            try:
                outcome = self.process(item)
            except OSError as exc:
                log.exception("converter: traitement de %s impossible", item.path.name)
                self._set_status(ERROR, playlist=playlist_name(item.path), error=str(exc))
                return RETRY_INTERVAL_S
            if outcome == RETRY:
                return RETRY_INTERVAL_S
        return POLL_INTERVAL_S

    def run(self) -> None:
        """Boucle sans fin ; s'arrête sur KeyboardInterrupt (SIGINT ou SIGTERM)."""
        self._set_status(IDLE)  # efface un état « converting » laissé par une coupure
        try:
            while True:
                time.sleep(self.tick())
        except KeyboardInterrupt:
            log.info("converter: arrêt")
        finally:
            self._set_status(IDLE)

    # --- traitement d'une playlist --------------------------------------------

    def process(self, item: InboxFile) -> str:
        path = item.path
        name = playlist_name(path)
        try:
            tracks = read_tracks(path)
        except (OSError, UnicodeError, csv.Error, ValueError) as exc:
            return self._reject(path, name, exc)

        target = self.music / name
        if self._deleting(target):
            log.info("converter: %s en cours de suppression, CSV conservé", name)
            return SKIPPED

        existing = {f.name for f in target.iterdir() if f.is_file()} if target.is_dir() else set()
        plan = compute_sync(tracks, load_manifest(target), existing)

        if plan.to_add:
            if not self._tools_ok():
                self._set_status(ERROR, playlist=name, error="outils manquants")
                return RETRY
            if not self._network_ok():
                self._set_status(WAITING_NETWORK, playlist=name)
                return RETRY

        target.mkdir(parents=True, exist_ok=True)
        entries = dict(plan.kept)
        for entry in plan.to_remove:
            (target / Path(entry["file"]).name).unlink(missing_ok=True)
        remove_from_archive(target, {e["media_id"] for e in plan.to_remove})
        remove_from_archive(target, {t.media_id for t in plan.to_add})
        if not self._save(target, name, path, tracks, entries):
            return SKIPPED

        total, done, failed, added = len(plan.to_add), 0, 0, 0
        for track in plan.to_add:
            if self._deleting(target):
                self._set_status(IDLE)
                return SKIPPED
            self._set_status(
                CONVERTING, playlist=name, done=done, total=total,
                failed=failed, current_title=track.title,
            )
            file = self._download(track, target, BITRATE, overwrite=True)
            if file is not None and file.name not in {e["file"] for e in entries.values()}:
                entries[track.media_id] = make_entry(track, file)
                if not self._save(target, name, path, tracks, entries):
                    return SKIPPED
                added += 1
            else:
                failed += 1
                log.warning("converter: échec du téléchargement de %s", track.title)
                if not self._network_ok():
                    self._set_status(WAITING_NETWORK, playlist=name)
                    return RETRY
            done += 1

        if self._deleting(target):
            self._set_status(IDLE)
            return SKIPPED
        self._archive_processed(path, name)
        self._set_status(
            IDLE,
            last_result={
                "playlist": name, "added": added, "removed": len(plan.to_remove),
                "failed": failed, "finished": now_iso(),
            },
        )
        log.info("converter: %s : +%d, -%d, %d échec(s)", name, added, len(plan.to_remove), failed)
        return DONE

    # --- utilitaires ------------------------------------------------------------

    @staticmethod
    def _deleting(target: Path) -> bool:
        return (target / DELETING_NAME).exists()

    def _save(self, target: Path, name: str, csv_path: Path, tracks: list[Track], entries: dict) -> bool:
        """Écrit le manifeste, sauf si la playlist est marquée pour suppression."""
        if self._deleting(target):
            self._set_status(IDLE)
            return False
        save_manifest(target, name, csv_path.name, order_entries(tracks, entries))
        return True

    @staticmethod
    def _move(src: Path, dest_dir: Path) -> Path:
        dest_dir.mkdir(parents=True, exist_ok=True)
        dest = dest_dir / src.name
        os.replace(src, dest)
        return dest

    def _reject(self, path: Path, name: str, exc: Exception) -> str:
        log.warning("converter: playlist invalide %s : %s", path.name, exc)
        errors = self.inbox / "errors"
        moved = self._move(path, errors)
        moved.with_name(moved.name + ".log").write_text(f"{exc}\n", encoding="utf-8")
        self._set_status(ERROR, playlist=name, error=str(exc))
        return REJECTED

    def _archive_processed(self, path: Path, name: str) -> None:
        """Déplace la playlist dans `processed/` en ne gardant que la dernière."""
        processed = self.inbox / "processed"
        moved = self._move(path, processed)
        for suffix in PLAYLIST_SUFFIXES:
            for other in processed.glob(f"*{suffix}"):
                if other != moved and playlist_name(other) == name:
                    other.unlink(missing_ok=True)
