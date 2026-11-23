"""Thème : couleurs, polices et marges (charte graphique de base)."""

from __future__ import annotations

import logging

BACKGROUND = (24, 26, 32)
TEXT = (255, 255, 255)
TEXT_DIM = (160, 165, 175)
ACCENT = (255, 140, 0)
SURFACE = (44, 48, 58)
DANGER = (200, 50, 50)
DANGER_FILL = (255, 110, 100)

MARGIN = 8
MIN_TOUCH = 48

FONT_SIZES = {"title": 22, "text": 18, "artist": 16, "small": 14, "huge": 48}
FONT_PATHS = (
    "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
    "/usr/share/fonts/dejavu/DejaVuSans.ttf",
)

log = logging.getLogger(__name__)
_cache: dict[str, object] = {}


def font(name: str = "text"):
    """Police DejaVu Sans ("title", "text" ou "small"), police pygame par défaut sinon."""
    import pygame

    if name not in _cache:
        if not pygame.font.get_init():
            pygame.font.init()
        size = FONT_SIZES[name]
        for path in FONT_PATHS:
            try:
                _cache[name] = pygame.font.Font(path, size)
                break
            except (FileNotFoundError, OSError):
                continue
        else:
            log.warning("DejaVu Sans introuvable (fonts-dejavu-core), police par défaut")
            _cache[name] = pygame.font.Font(None, size + 6)
    return _cache[name]
