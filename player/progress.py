"""Suivi de la conversion : lecture de `converter.json` et textes d'affichage (F10)."""

from __future__ import annotations

import json
import logging
import time
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import Callable

from player.library import STATUS_NAME

log = logging.getLogger(__name__)

CHECK_INTERVAL_S = 2.0
ERROR_DISPLAY_S = 60.0
NOTIFICATION_S = 5.0

CONVERTING = "converting"
WAITING_NETWORK = "waiting_network"
ERROR = "error"


@dataclass(frozen=True)
class Banner:
    text: str
    ratio: float | None = None  # None : pas de barre de progression


def _int(value, default: int = 0) -> int:
    return value if isinstance(value, int) and not isinstance(value, bool) else default


def banner_for(status: dict, age_s: float = 0.0) -> Banner | None:
    """Bandeau de l'accueil pour un statut JSON ; `age_s` : ancienneté du statut."""
    state = status.get("state")
    playlist = status.get("playlist")
    name = playlist if isinstance(playlist, str) and playlist else "playlist"
    if state == CONVERTING:
        total = max(_int(status.get("total")), 0)
        done = min(max(_int(status.get("done")), 0), total)
        ratio = done / total if total else 0.0
        return Banner(f"⟳ {name} : {done} / {total}", ratio)
    if state == WAITING_NETWORK:
        return Banner("Pas d'Internet, j'attends…")
    if state == ERROR and age_s < ERROR_DISPLAY_S:
        return Banner("Playlist illisible, réessaie l'envoi")
    return None


def _plural(count: int, singular: str, plural: str) -> str:
    return f"{count} {singular if count == 1 else plural}"


def notification_text(result: dict) -> str:
    """Message de fin de conversion pour `last_result`."""
    name = result.get("playlist")
    name = name if isinstance(name, str) and name else "Ta playlist"
    added = max(_int(result.get("added")), 0)
    failed = max(_int(result.get("failed")), 0)
    if added:
        text = f"{name} est prête ! {_plural(added, 'nouvelle chanson', 'nouvelles chansons')}"
    else:
        text = f"{name} est à jour !"
    if failed:
        verb = "n'a pas pu être ajoutée" if failed == 1 else "n'ont pas pu être ajoutées"
        text += f". {_plural(failed, 'chanson', 'chansons')} {verb}"
    return text


def _age_s(status: dict, now: datetime) -> float:
    try:
        return max((now - datetime.fromisoformat(status["updated"])).total_seconds(), 0.0)
    except (KeyError, TypeError, ValueError):
        return 0.0


class ConversionMonitor:
    """Lit `state_dir/converter.json` toutes les 2 s, seulement si son `mtime` (ou sa taille) a changé."""

    def __init__(
        self,
        state_dir: str | Path,
        clock: Callable[[], float] = time.monotonic,
        wall_clock: Callable[[], datetime] = datetime.now,
    ) -> None:
        self.path = Path(state_dir) / STATUS_NAME
        self._clock = clock
        self._wall = wall_clock
        self._last_check = clock() - CHECK_INTERVAL_S
        self._stamp: tuple[int, int] | None = None
        self._seeded = False
        self._finished: str | None = None
        self.status: dict = {}
        self.notification: str | None = None
        self._notification_until = 0.0
        self._shown: tuple = (None, None)

    @property
    def banner(self) -> Banner | None:
        if not self.status:
            return None
        return banner_for(self.status, _age_s(self.status, self._wall()))

    def notify(self, text: str) -> None:
        """Affiche une notification pendant NOTIFICATION_S (hors conversion)."""
        self.notification = text
        self._notification_until = self._clock() + NOTIFICATION_S

    def update(self) -> bool:
        """Renvoie True si l'affichage (bandeau ou notification) doit être redessiné."""
        now = self._clock()
        if self.notification and now >= self._notification_until:
            self.notification = None
        if now - self._last_check >= CHECK_INTERVAL_S:
            self._last_check = now
            self._read(now)
        shown = (self.banner, self.notification)
        changed = shown != self._shown
        self._shown = shown
        return changed

    def _read(self, now: float) -> None:
        notify = self._seeded
        self._seeded = True
        try:
            st = self.path.stat()
        except OSError:
            self.status = {}
            self._stamp = None
            return
        stamp = (st.st_mtime_ns, st.st_size)
        if stamp == self._stamp:
            return
        self._stamp = stamp
        try:
            with self.path.open(encoding="utf-8") as fh:
                data = json.load(fh)
        except (OSError, ValueError) as exc:
            log.warning("progress: lecture de %s impossible (%s)", self.path, exc)
            data = None
        if not isinstance(data, dict):
            if data is not None:
                log.warning("progress: %s ignoré (format inattendu)", self.path)
            self.status = {}
            return
        self.status = data
        self._check_finished(data.get("last_result"), now, notify)

    def _check_finished(self, result, now: float, notify: bool) -> None:
        finished = result.get("finished") if isinstance(result, dict) else None
        if not isinstance(finished, str):
            return
        # `notify` est faux à la première lecture : un résultat antérieur au démarrage
        # du lecteur n'est pas annoncé.
        if notify and finished != self._finished:
            self.notification = notification_text(result)
            self._notification_until = now + NOTIFICATION_S
        self._finished = finished
