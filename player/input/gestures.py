"""Reconnaissance des gestes (tap, glisser vertical, appui long)."""

from __future__ import annotations

import math
import time
from typing import Callable

from player.input import (
    DRAG,
    LONG_PRESS,
    TAP,
    TOUCH_DOWN,
    TOUCH_MOVE,
    TOUCH_UP,
    Event,
)

TAP_MAX_S = 0.8
LONG_PRESS_S = 1.5
MOVE_THRESHOLD_PX = 15
TAP_DEBOUNCE_S = 0.25


class GestureRecognizer:
    """Transforme les événements tactiles bruts en gestes.

    `feed()` traite un événement brut, `poll()` détecte l'appui long (qui ne
    dépend pas d'un nouvel événement). Les deux renvoient la liste des gestes
    produits. `clock` est injectable pour les tests.
    """

    def __init__(self, clock: Callable[[], float] = time.monotonic) -> None:
        self._clock = clock
        self._down_at = 0.0
        self._start = (0, 0)
        self._last_y = 0
        self._touching = False
        self._dragging = False
        self._long_sent = False
        self._last_tap_at: float | None = None

    def feed(self, event: Event) -> list[Event]:
        if event.kind == TOUCH_DOWN:
            self._touching = True
            self._dragging = False
            self._long_sent = False
            self._down_at = self._clock()
            self._start = (event.x, event.y)
            self._last_y = event.y
            return []
        if not self._touching:
            return []
        if event.kind == TOUCH_MOVE:
            return self._on_move(event)
        if event.kind == TOUCH_UP:
            return self._on_up(event)
        return []

    def poll(self) -> list[Event]:
        if not self._touching or self._dragging or self._long_sent:
            return []
        if self._clock() - self._down_at >= LONG_PRESS_S:
            self._long_sent = True
            return [Event(LONG_PRESS, *self._start)]
        return []

    def _moved_far(self, x: int, y: int) -> bool:
        return math.hypot(x - self._start[0], y - self._start[1]) > MOVE_THRESHOLD_PX

    def _on_move(self, event: Event) -> list[Event]:
        if not self._dragging:
            if self._long_sent or not self._moved_far(event.x, event.y):
                return []
            self._dragging = True
        # Le premier DRAG part du point d'appui : aucun déplacement n'est perdu.
        dy = event.y - self._last_y
        self._last_y = event.y
        if dy == 0:
            return []
        return [Event(DRAG, event.x, event.y, dy=dy)]

    def _on_up(self, event: Event) -> list[Event]:
        self._touching = False
        if self._dragging or self._long_sent:
            return []
        now = self._clock()
        if now - self._down_at >= TAP_MAX_S or self._moved_far(event.x, event.y):
            return []
        if self._last_tap_at is not None and now - self._last_tap_at < TAP_DEBOUNCE_S:
            return []
        self._last_tap_at = now
        return [Event(TAP, *self._start)]
