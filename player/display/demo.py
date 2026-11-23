"""Mire de démonstration : `python3 -m player.display.demo [--dev]`.

Quatre coins colorés (rouge haut-gauche, vert haut-droite, bleu bas-gauche,
blanc bas-droite) et le texte « Haut » en haut de l'écran tenu en portrait.
"""

from __future__ import annotations

import argparse
import logging
import queue
import signal
import threading
import time
from pathlib import Path

from player.config import load_config, setup_logging
from player.display import create_display
from player.input import QUIT
from player.main import DEFAULT_CONFIG

log = logging.getLogger(__name__)


def draw_test_pattern(width: int, height: int):
    import pygame

    from player.ui import theme

    surface = pygame.Surface((width, height))
    surface.fill(theme.BACKGROUND)
    size = 40
    for color, pos in (
        ((255, 0, 0), (0, 0)),
        ((0, 255, 0), (width - size, 0)),
        ((0, 0, 255), (0, height - size)),
        ((255, 255, 255), (width - size, height - size)),
    ):
        pygame.draw.rect(surface, color, (*pos, size, size))
    label = theme.font("title").render("Haut", True, theme.ACCENT)
    surface.blit(label, label.get_rect(midtop=(width // 2, theme.MARGIN)))
    return surface


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="player.display.demo", description=__doc__.splitlines()[0])
    parser.add_argument("--dev", action="store_true", help="fenêtre pygame sur PC")
    parser.add_argument("--config", type=Path, default=DEFAULT_CONFIG)
    parser.add_argument("--seconds", type=float, default=0,
                        help="durée d'affichage (0 : jusqu'à Ctrl+C)")
    args = parser.parse_args(argv)

    config = load_config(args.config)
    setup_logging(config.log.level)
    try:
        display = create_display(config, args.dev)
    except (OSError, ValueError) as exc:
        log.error("affichage indisponible : %s", exc)
        return 1

    stop = threading.Event()
    for sig in (signal.SIGTERM, signal.SIGINT):
        signal.signal(sig, lambda *_: stop.set())

    deadline = time.monotonic() + args.seconds if args.seconds else None
    events: "queue.Queue" = queue.Queue()
    try:
        display.show(draw_test_pattern(config.display.width, config.display.height))
        while not stop.is_set() and (deadline is None or time.monotonic() < deadline):
            display.poll_events(events)
            while not events.empty():
                if events.get_nowait().kind == QUIT:
                    stop.set()
            time.sleep(0.05)
    finally:
        display.clear()
        display.close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
