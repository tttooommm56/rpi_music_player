"""Suppression d'une playlist (F11)."""

from __future__ import annotations

import logging
import shutil
from pathlib import Path

from converter.inbox import PLAYLIST_SUFFIXES, playlist_name

log = logging.getLogger(__name__)

DELETING_NAME = ".deleting"  # même valeur que converter.sync.DELETING_NAME


def delete_playlist(music_dir: str | Path, inbox_dir: str | Path, name: str) -> None:
    """Supprime `music/<name>` puis sa playlist archivée. Lève OSError en cas d'échec.

    Le marqueur `.deleting` est posé en premier : le convertisseur cesse alors de traiter
    la playlist. Le CSV encore en attente dans l'inbox n'est pas touché.
    """
    folder = Path(music_dir) / name
    if folder.is_dir():
        (folder / DELETING_NAME).touch()
        shutil.rmtree(folder)
    processed = Path(inbox_dir) / "processed"
    try:
        archived = [
            path for suffix in PLAYLIST_SUFFIXES
            for path in processed.glob(f"*{suffix}")
        ]
    except OSError:
        archived = []
    for playlist_file in archived:
        if playlist_name(playlist_file) == name:
            playlist_file.unlink(missing_ok=True)


def finish_pending_deletions(music_dir: str | Path, inbox_dir: str | Path) -> list[str]:
    """Reprend les suppressions interrompues (dossiers encore marqués `.deleting`)."""
    try:
        folders = [f for f in Path(music_dir).iterdir() if (f / DELETING_NAME).exists()]
    except OSError:
        return []
    done = []
    for folder in folders:
        try:
            delete_playlist(music_dir, inbox_dir, folder.name)
        except OSError:
            log.exception("deletion: reprise de la suppression de %s impossible", folder.name)
        else:
            done.append(folder.name)
            log.info("deletion: suppression de %s terminée", folder.name)
    return done
