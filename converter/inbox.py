"""Détection des CSV déposés dans l'inbox (F09) : nom de playlist, stabilité, tri."""

from __future__ import annotations

import csv
import re
from dataclasses import dataclass
from pathlib import Path

_FILENAME_RE = re.compile(r"RMPlaylist_(.+)_(\d{14})")
_FORBIDDEN_CHARS = re.compile(r'[<>:"/\\|?*\x00-\x1f]')
MAX_NAME_LENGTH = 100
STABLE_SCANS = 2
PLAYLIST_SUFFIXES = frozenset({".csv", ".m3u"})


@dataclass(frozen=True)
class InboxFile:
    path: Path
    size: int
    mtime_ns: int


def sanitize_name(name: str) -> str:
    """Rend `name` utilisable comme nom de dossier."""
    cleaned = _FORBIDDEN_CHARS.sub("_", name).strip(" .")[:MAX_NAME_LENGTH].strip(" .")
    return cleaned or "playlist"


def parse_filename(stem: str) -> tuple[str, str] | None:
    """`RMPlaylist_<nom>_<AAAAMMJJhhmmss>` -> (nom, horodatage), sinon None."""
    match = _FILENAME_RE.fullmatch(stem)
    return (match.group(1), match.group(2)) if match else None


def _csv_playlist_name(path: Path) -> str:
    try:
        with path.open(encoding="utf-8-sig", newline="") as stream:
            for row in csv.DictReader(stream):
                value = (row.get("PlaylistName") or "").strip()
                if value:
                    return value
    except (OSError, UnicodeError, csv.Error):
        pass
    return ""


def playlist_name(path: Path) -> str:
    """Nom de playlist : nom de fichier, sinon colonne PlaylistName, sinon nom du fichier."""
    parsed = parse_filename(path.stem)
    raw = parsed[0] if parsed else _csv_playlist_name(path) or path.stem
    return sanitize_name(raw)


def sort_key(item: InboxFile) -> tuple[str, int, str]:
    """Clé de « fraîcheur » : horodatage du nom, puis mtime."""
    parsed = parse_filename(item.path.stem)
    return (parsed[1] if parsed else "", item.mtime_ns, item.path.name)


def split_latest(
    items: list[InboxFile], name_of=playlist_name
) -> tuple[list[InboxFile], list[InboxFile]]:
    """Garde le CSV le plus récent de chaque playlist.

    Retourne (à traiter, triés par mtime ; obsolètes à archiver).
    """
    latest: dict[str, InboxFile] = {}
    superseded: list[InboxFile] = []
    for item in sorted(items, key=sort_key):
        name = name_of(item.path)
        previous = latest.get(name)
        if previous is not None:
            superseded.append(previous)
        latest[name] = item
    keep = sorted(latest.values(), key=lambda i: (i.mtime_ns, i.path.name))
    return keep, superseded


def list_playlists(inbox: Path) -> list[InboxFile]:
    """Playlists CSV et M3U directement présentes dans `inbox`."""
    items = []
    try:
        entries = list(inbox.iterdir())
    except OSError:
        return []
    for entry in entries:
        if entry.name.startswith(".") or entry.suffix.lower() not in PLAYLIST_SUFFIXES:
            continue
        try:
            if not entry.is_file():
                continue
            st = entry.stat()
        except OSError:
            continue
        items.append(InboxFile(entry, st.st_size, st.st_mtime_ns))
    return items


class StabilityTracker:
    """Un fichier est stable quand taille et mtime sont inchangés sur STABLE_SCANS scrutations."""

    def __init__(self, required: int = STABLE_SCANS) -> None:
        self.required = required
        self._seen: dict[Path, tuple[tuple[int, int], int]] = {}

    def update(self, items: list[InboxFile]) -> list[InboxFile]:
        seen: dict[Path, tuple[tuple[int, int], int]] = {}
        stable = []
        for item in items:
            signature = (item.size, item.mtime_ns)
            previous = self._seen.get(item.path)
            count = previous[1] + 1 if previous and previous[0] == signature else 1
            seen[item.path] = (signature, count)
            if count >= self.required:
                stable.append(item)
        self._seen = seen
        return stable
