"""Manifeste `.tracks.json`, archive yt-dlp et calcul de synchronisation (F09)."""

from __future__ import annotations

import json
import logging
import os
import tempfile
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import Any

from converter.playlist_to_mp3 import Track

log = logging.getLogger(__name__)

MANIFEST_NAME = ".tracks.json"
ARCHIVE_NAME = ".downloaded.txt"
DELETING_NAME = ".deleting"


def now_iso() -> str:
    return datetime.now().isoformat(timespec="seconds")


def write_json_atomic(path: Path, data: Any) -> None:
    """Écrit `data` dans un fichier temporaire du même dossier, puis `os.replace`."""
    fd, tmp = tempfile.mkstemp(dir=path.parent, prefix=f".{path.name}.", suffix=".tmp")
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as fh:
            json.dump(data, fh, ensure_ascii=False, indent=2)
            fh.flush()
            os.fsync(fh.fileno())
        os.replace(tmp, path)
    except BaseException:
        try:
            os.unlink(tmp)
        except OSError:
            pass
        raise


def load_manifest(folder: Path) -> list[dict]:
    """Entrées valides du manifeste ; liste vide s'il est absent ou illisible."""
    try:
        with (folder / MANIFEST_NAME).open(encoding="utf-8") as fh:
            data = json.load(fh)
    except FileNotFoundError:
        return []
    except (OSError, ValueError) as exc:
        log.warning("converter: manifeste de %s illisible (%s)", folder, exc)
        return []
    entries = data.get("tracks") if isinstance(data, dict) else None
    if not isinstance(entries, list):
        return []
    return [
        e for e in entries
        if isinstance(e, dict) and isinstance(e.get("media_id"), str) and isinstance(e.get("file"), str)
    ]


def save_manifest(folder: Path, playlist: str, source_csv: str, entries: list[dict]) -> None:
    write_json_atomic(
        folder / MANIFEST_NAME,
        {"playlist": playlist, "source_csv": source_csv, "updated": now_iso(), "tracks": entries},
    )


def make_entry(track: Track, file: Path) -> dict:
    return {
        "media_id": track.media_id,
        "file": file.name,
        "title": track.title,
        "artist": track.artists,
    }


def order_entries(tracks: list[Track], entries: dict[str, dict]) -> list[dict]:
    """Entrées au format du manifeste, dans l'ordre du CSV."""
    return [entries[t.media_id] for t in tracks if t.media_id in entries]


@dataclass
class SyncPlan:
    to_add: list[Track]
    to_remove: list[dict]
    kept: dict[str, dict]  # media_id -> entrée


def compute_sync(tracks: list[Track], manifest: list[dict], existing_files: set[str]) -> SyncPlan:
    """Diff entre le CSV et le manifeste.

    Une entrée dont le fichier a disparu du dossier est considérée comme absente
    (le morceau est retéléchargé).
    """
    wanted = {t.media_id for t in tracks}
    kept: dict[str, dict] = {}
    to_remove: list[dict] = []
    for entry in manifest:
        media_id = entry["media_id"]
        if media_id not in wanted:
            to_remove.append(entry)
        elif entry["file"] in existing_files and media_id not in kept:
            kept[media_id] = entry
    to_add = [t for t in tracks if t.media_id not in kept]
    return SyncPlan(to_add=to_add, to_remove=to_remove, kept=kept)


def remove_from_archive(folder: Path, media_ids: set[str]) -> None:
    """Retire de `.downloaded.txt` les lignes « <extracteur> <id> » concernées."""
    path = folder / ARCHIVE_NAME
    try:
        lines = path.read_text(encoding="utf-8").splitlines()
    except FileNotFoundError:
        return
    except (OSError, UnicodeError) as exc:
        log.warning("converter: archive de %s illisible (%s)", folder, exc)
        return
    remaining = [ln for ln in lines if ln.split()[-1:] and ln.split()[-1] not in media_ids]
    if len(remaining) == len(lines):
        return
    fd, tmp = tempfile.mkstemp(dir=folder, prefix=f".{ARCHIVE_NAME}.", suffix=".tmp")
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as fh:
            fh.write("".join(f"{ln}\n" for ln in remaining))
        os.replace(tmp, path)
    except BaseException:
        try:
            os.unlink(tmp)
        except OSError:
            pass
        raise
