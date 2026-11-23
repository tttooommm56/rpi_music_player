"""Bibliothèque musicale : index des playlists et des morceaux de `music/` (F04)."""

from __future__ import annotations

import json
import logging
import re
import time
import unicodedata
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Callable

from mutagen.mp3 import MP3

log = logging.getLogger(__name__)

CHECK_INTERVAL_S = 5.0
MANIFEST_NAME = ".tracks.json"
STATUS_NAME = "converter.json"

_ARTIST_SUFFIX = re.compile(r"^(?P<title>.*\S)\s+\[(?P<artist>[^\[\]]+)\]$")


@dataclass(frozen=True)
class Track:
    title: str
    artist: str
    duration: float  # secondes
    path: Path


@dataclass
class Playlist:
    name: str
    path: Path
    tracks: list[Track] = field(default_factory=list)
    converting: bool = False


def _sort_key(text: str) -> str:
    """Clé de tri sans casse ni accents."""
    decomposed = unicodedata.normalize("NFKD", text)
    return "".join(c for c in decomposed if not unicodedata.combining(c)).casefold()


def _is_track_file(path: Path) -> bool:
    name = path.name.lower()
    return (
        not name.startswith(".")
        and name.endswith(".mp3")
        and ".temp." not in name
        and path.is_file()
    )


def parse_filename(stem: str) -> tuple[str, str]:
    """Sépare « Titre [Artiste] » en (titre, artiste) ; artiste vide si absent."""
    match = _ARTIST_SUFFIX.match(stem)
    if match:
        return match["title"].strip(), match["artist"].strip()
    return stem.strip(), ""


def _first_text(tags: Any, frame: str) -> str:
    if tags is None:
        return ""
    values = tags.get(frame)
    if values is None or not getattr(values, "text", None):
        return ""
    return str(values.text[0]).strip()


def read_track(path: Path) -> Track:
    """Lit un MP3. Lève une exception si le fichier est illisible."""
    audio = MP3(path)
    file_title, file_artist = parse_filename(path.stem)
    title = _first_text(audio.tags, "TIT2") or file_title
    artist = _first_text(audio.tags, "TPE1") or file_artist
    return Track(title=title, artist=artist, duration=float(audio.info.length), path=path)


def _read_json(path: Path) -> dict | None:
    try:
        with path.open(encoding="utf-8") as fh:
            data = json.load(fh)
    except FileNotFoundError:
        return None
    except (OSError, ValueError) as exc:
        log.warning("library: lecture de %s impossible (%s)", path, exc)
        return None
    return data if isinstance(data, dict) else None


def _mtime_ns(path: Path) -> int:
    try:
        return path.stat().st_mtime_ns
    except OSError:
        return 0


class Library:
    def __init__(self, music_dir: str | Path, state_dir: str | Path) -> None:
        self.music_dir = Path(music_dir)
        self.state_dir = Path(state_dir)
        self.playlists: list[Playlist] = []
        self.status: dict = {}
        self._listeners: list[Callable[[], None]] = []
        self._meta_cache: dict[Path, tuple[int, int, Track]] = {}
        self._failed: dict[Path, tuple[int, int]] = {}
        self._signature: tuple | None = None
        self._last_check = time.monotonic()

    def on_change(self, listener: Callable[[], None]) -> None:
        """Enregistre une fonction appelée après chaque nouveau scan déclenché par `poll`."""
        self._listeners.append(listener)

    def get(self, name: str) -> Playlist | None:
        return next((p for p in self.playlists if p.name == name), None)

    def scan(self) -> list[Playlist]:
        """Reconstruit l'index. Les métadonnées déjà lues sont réutilisées."""
        self._signature = self._compute_signature()
        self.status = _read_json(self.state_dir / STATUS_NAME) or {}
        converting = (
            self.status.get("state") == "converting" and bool(self.status.get("playlist"))
        )

        playlists: list[Playlist] = []
        seen: set[Path] = set()
        for folder in self._playlist_dirs():
            tracks = self._scan_playlist(folder, seen)
            playlists.append(
                Playlist(
                    name=folder.name,
                    path=folder,
                    tracks=tracks,
                    converting=converting and self.status["playlist"] == folder.name,
                )
            )
        playlists.sort(key=lambda p: _sort_key(p.name))

        self._meta_cache = {p: v for p, v in self._meta_cache.items() if p in seen}
        self._failed = {p: v for p, v in self._failed.items() if p in seen}
        self.playlists = playlists
        return playlists

    def poll(self, now: float | None = None) -> bool:
        """Contrôle léger toutes les 5 s ; rescanne et notifie en cas de changement."""
        now = time.monotonic() if now is None else now
        if now - self._last_check < CHECK_INTERVAL_S:
            return False
        self._last_check = now
        if self._compute_signature() == self._signature:
            return False
        self.scan()
        for listener in list(self._listeners):
            try:
                listener()
            except Exception:
                log.exception("library: erreur dans un écouteur")
        return True

    def _playlist_dirs(self) -> list[Path]:
        try:
            entries = list(self.music_dir.iterdir())
        except OSError as exc:
            log.warning("library: %s illisible (%s)", self.music_dir, exc)
            return []
        return [e for e in entries if not e.name.startswith(".") and e.is_dir()]

    def _compute_signature(self) -> tuple:
        status = self.state_dir / STATUS_NAME
        try:
            st = status.stat()
            status_sig: tuple = (st.st_mtime_ns, st.st_size)
        except OSError:
            status_sig = ()
        dirs = tuple(
            sorted((d.name, _mtime_ns(d), _mtime_ns(d / MANIFEST_NAME)) for d in self._playlist_dirs())
        )
        return (_mtime_ns(self.music_dir), dirs, status_sig)

    def _scan_playlist(self, folder: Path, seen: set[Path]) -> list[Track]:
        try:
            files = [f for f in folder.iterdir() if _is_track_file(f)]
        except OSError as exc:
            log.warning("library: %s illisible (%s)", folder, exc)
            return []
        tracks: dict[str, Track] = {}
        for file in files:
            track = self._load_track(file)
            if track is not None:
                seen.add(file)
                tracks[file.name] = track
        return self._order(folder, tracks)

    def _load_track(self, path: Path) -> Track | None:
        try:
            st = path.stat()
        except OSError:
            return None
        stamp = (st.st_mtime_ns, st.st_size)
        cached = self._meta_cache.get(path)
        if cached and cached[:2] == stamp:
            return cached[2]
        if self._failed.get(path) == stamp:
            return None
        try:
            track = read_track(path)
        except Exception as exc:
            if self._failed.get(path) != stamp:
                log.warning("library: fichier ignoré %s (%s)", path, exc)
            self._failed[path] = stamp
            self._meta_cache.pop(path, None)
            return None
        self._failed.pop(path, None)
        self._meta_cache[path] = (*stamp, track)
        return track

    @staticmethod
    def _order(folder: Path, tracks: dict[str, Track]) -> list[Track]:
        by_title = sorted(tracks.values(), key=lambda t: (_sort_key(t.title), _sort_key(t.path.name)))
        manifest = _read_json(folder / MANIFEST_NAME)
        entries = manifest.get("tracks") if manifest else None
        if not isinstance(entries, list):
            return by_title
        ordered: list[Track] = []
        used: set[str] = set()
        for entry in entries:
            name = entry.get("file") if isinstance(entry, dict) else None
            if isinstance(name, str) and name in tracks and name not in used:
                ordered.append(tracks[name])
                used.add(name)
        ordered.extend(t for t in by_title if t.path.name not in used)
        return ordered
