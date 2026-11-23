"""Affichage : interface commune, implémentations et fabrique."""

from __future__ import annotations

import queue
from typing import Protocol

from player.config import Config
from player.input import Event


class Display(Protocol):
    def show(self, surface) -> None: ...
    def clear(self) -> None: ...
    def poll_events(self, events: "queue.Queue[Event]") -> None: ...
    def close(self) -> None: ...


def create_display(config: Config, dev: bool) -> Display:
    """`WindowDisplay` en mode `--dev`, sinon `FramebufferDisplay`."""
    size = (config.display.width, config.display.height)
    if dev:
        from player.display.window import WindowDisplay

        return WindowDisplay(*size)
    from player.display.framebuffer import FramebufferDisplay

    return FramebufferDisplay(config.display.framebuffer, size, config.display.rotation)
