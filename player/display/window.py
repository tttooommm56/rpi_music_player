"""Affichage dans une fenêtre pygame (mode PC `--dev`).

Souris pour le tactile, touches 1, 2, 3 pour K1, K2, K3 (Maj+touche : appui long).
"""

from __future__ import annotations

import queue

from player.input import (
    BUTTON_LONG,
    BUTTON_SHORT,
    QUIT,
    TOUCH_DOWN,
    TOUCH_MOVE,
    TOUCH_UP,
    Event,
)


class WindowDisplay:
    KEYS = {"1": "k1", "2": "k2", "3": "k3"}

    def __init__(self, width: int, height: int) -> None:
        import pygame

        self._pg = pygame
        pygame.display.init()
        pygame.font.init()
        pygame.display.set_caption("Lecteur de musique (dev)")
        self._window = pygame.display.set_mode((width, height))
        self.clear()

    def show(self, surface) -> None:
        self._window.blit(surface, (0, 0))
        self._pg.display.flip()

    def clear(self) -> None:
        self._window.fill((0, 0, 0))
        self._pg.display.flip()

    def poll_events(self, events: "queue.Queue[Event]") -> None:
        pg = self._pg
        for ev in pg.event.get():
            if ev.type == pg.QUIT:
                events.put(Event(QUIT))
            elif ev.type == pg.MOUSEBUTTONDOWN and ev.button == 1:
                events.put(Event(TOUCH_DOWN, *ev.pos))
            elif ev.type == pg.MOUSEMOTION and ev.buttons[0]:
                events.put(Event(TOUCH_MOVE, *ev.pos))
            elif ev.type == pg.MOUSEBUTTONUP and ev.button == 1:
                events.put(Event(TOUCH_UP, *ev.pos))
            elif ev.type == pg.KEYDOWN:
                name = self.KEYS.get(pg.key.name(ev.key))
                if name:
                    kind = BUTTON_LONG if ev.mod & pg.KMOD_SHIFT else BUTTON_SHORT
                    events.put(Event(kind, button=name))

    def close(self) -> None:
        self._pg.display.quit()
