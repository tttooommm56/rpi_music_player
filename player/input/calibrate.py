"""Outil de calibration du tactile : `python3 -m player.input.calibrate`.

Trois cibles successives (haut gauche, haut droite, bas droite) permettent de
déduire `swap_xy`, `invert_x`, `invert_y` et `calibration`. Deux coins opposés
seuls ne suffiraient pas à distinguer un échange des axes.
Le bloc `[touch]` obtenu est affiché sur la sortie standard.
"""

from __future__ import annotations

import argparse
import logging
import queue
import sys
import time
from pathlib import Path

from player.config import load_config, setup_logging
from player.input import TOUCH_DOWN, TOUCH_MOVE, TOUCH_UP, Event
from player.input.touch import start_touch

log = logging.getLogger(__name__)

MARGIN = 24
DEFAULT_CONFIG = Path(__file__).resolve().parents[2] / "config.toml"


class CalibrationError(ValueError):
    pass


def target_positions(width: int, height: int, margin: int = MARGIN) -> list[tuple[int, int]]:
    return [(margin, margin), (width - margin, margin), (width - margin, height - margin)]


def compute(
    raw: list[tuple[float, float]], width: int, height: int, margin: int = MARGIN
) -> dict:
    """Calcule les réglages `[touch]` à partir des trois points bruts mesurés."""
    if len(raw) != 3:
        raise CalibrationError("trois points sont nécessaires")
    (x1, y1), (x2, y2), (x3, y3) = raw
    swap = abs(y2 - y1) > abs(x2 - x1)
    if swap:
        x1, y1, x2, y2, x3, y3 = y1, x1, y2, x2, y3, x3
    kx = (x2 - x1) / (width - 2 * margin)
    ky = (y3 - y2) / (height - 2 * margin)
    if kx == 0 or ky == 0 or abs(x3 - x2) > abs(y3 - y2):
        raise CalibrationError("mesures incohérentes, recommencez en touchant précisément les cibles")
    x_a, x_b = x1 - kx * margin, x1 + kx * (width - 1 - margin)
    y_a, y_b = y2 - ky * margin, y2 + ky * (height - 1 - margin)
    return {
        "swap_xy": swap,
        "invert_x": kx < 0,
        "invert_y": ky < 0,
        "calibration": [round(min(x_a, x_b)), round(max(x_a, x_b)),
                        round(min(y_a, y_b)), round(max(y_a, y_b))],
    }


def format_block(result: dict) -> str:
    def b(v: bool) -> str:
        return "true" if v else "false"

    cal = ", ".join(str(v) for v in result["calibration"])
    return (
        "[touch]\n"
        'device = "auto"\n'
        f"swap_xy = {b(result['swap_xy'])}\n"
        f"invert_x = {b(result['invert_x'])}\n"
        f"invert_y = {b(result['invert_y'])}\n"
        f"calibration = [{cal}]   # x_min, x_max, y_min, y_max (brut)\n"
    )


class PressCollector:
    """Moyenne les positions brutes de chaque appui complet (down -> up)."""

    def __init__(self) -> None:
        self._samples: list[tuple[int, int]] = []
        self._pressing = False

    def feed(self, ev: Event) -> tuple[float, float] | None:
        if ev.kind == TOUCH_DOWN:
            self._samples, self._pressing = [(ev.x, ev.y)], True
        elif self._pressing and ev.kind in (TOUCH_MOVE, TOUCH_UP):
            self._samples.append((ev.x, ev.y))
            if ev.kind == TOUCH_UP:
                self._pressing = False
                n = len(self._samples)
                return sum(s[0] for s in self._samples) / n, sum(s[1] for s in self._samples) / n
        return None


def _draw(pygame, canvas, target: tuple[int, int] | None, message: str) -> None:
    canvas.fill((0, 0, 0))
    if target is not None:
        tx, ty = target
        pygame.draw.circle(canvas, (255, 255, 255), target, 14, 2)
        pygame.draw.line(canvas, (255, 255, 255), (tx - 20, ty), (tx + 20, ty), 1)
        pygame.draw.line(canvas, (255, 255, 255), (tx, ty - 20), (tx, ty + 20), 1)
    font = pygame.font.Font(None, 22)
    canvas.blit(font.render(message, True, (200, 200, 200)), (10, canvas.get_height() // 2))


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="player.input.calibrate", description="Calibration du tactile")
    parser.add_argument("--config", type=Path, default=DEFAULT_CONFIG)
    args = parser.parse_args(argv)
    setup_logging("INFO")
    config = load_config(args.config)

    import pygame

    from player.display import create_display

    width, height = config.display.width, config.display.height
    try:
        display = create_display(config, dev=False)
    except (OSError, ValueError) as exc:
        log.error("affichage indisponible : %s", exc)
        return 1
    pygame.font.init()
    events: "queue.Queue[Event]" = queue.Queue()
    reader = start_touch(config, events, raw=True)
    if reader is None:
        display.close()
        return 1

    targets = target_positions(width, height)
    canvas = pygame.Surface((width, height))
    collector = PressCollector()
    points: list[tuple[float, float]] = []
    try:
        for i, target in enumerate(targets):
            _draw(pygame, canvas, target, f"Touchez la cible ({i + 1}/{len(targets)})")
            display.show(canvas)
            point = None
            while point is None:
                try:
                    point = collector.feed(events.get(timeout=0.1))
                except queue.Empty:
                    pass
            points.append(point)
        try:
            result = compute(points, width, height)
        except CalibrationError as exc:
            print(f"Erreur : {exc}", file=sys.stderr)
            return 1
        print(format_block(result))
        _draw(pygame, canvas, None, "Calibration terminée")
        display.show(canvas)
        time.sleep(1.5)
    except KeyboardInterrupt:
        return 130
    finally:
        reader.stop()
        display.clear()
        display.close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
