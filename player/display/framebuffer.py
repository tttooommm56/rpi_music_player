"""Affichage sur le framebuffer SPI (ILI9341) sans serveur graphique."""

from __future__ import annotations

import logging
import os
import queue
import time
from pathlib import Path

from player.display.convert import convert, rotate, total_rotation

log = logging.getLogger(__name__)

SYSFS = Path("/sys/class/graphics")
LOG_EVERY = 100


def init_headless_pygame() -> None:
    """Initialise pygame sans fenêtre (pilote vidéo « dummy »)."""
    os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
    import pygame

    pygame.display.init()
    pygame.font.init()


def read_geometry(fb_path: str, sysfs: Path = SYSFS) -> tuple[int, int, int, int]:
    """Retourne (largeur, hauteur, bits par pixel, octets par ligne) du framebuffer."""
    info = sysfs / Path(fb_path).name
    width, height = (int(v) for v in (info / "virtual_size").read_text().strip().split(","))
    bpp = int((info / "bits_per_pixel").read_text().strip())
    stride = width * bpp // 8
    try:
        stride = max(stride, int((info / "stride").read_text().strip()))
    except (OSError, ValueError):
        pass
    return width, height, bpp, stride


class FramebufferDisplay:
    def __init__(
        self,
        fb_path: str,
        canvas_size: tuple[int, int],
        rotation: int = 0,
        sysfs: Path = SYSFS,
    ) -> None:
        init_headless_pygame()
        self._fb_path = fb_path
        self.width, self.height, self.bpp, self.stride = read_geometry(fb_path, sysfs)
        if self.bpp not in (16, 32):
            raise ValueError(f"profondeur de framebuffer non prise en charge : {self.bpp} bits")
        self._angle = total_rotation(canvas_size, (self.width, self.height), rotation)
        self._fb = open(fb_path, "r+b", buffering=0)
        self._shows = 0
        self._total_s = 0.0
        log.info(
            "framebuffer %s : %dx%d, %d bits, rotation %d°",
            fb_path, self.width, self.height, self.bpp, self._angle,
        )

    @property
    def average_show_ms(self) -> float:
        return 1000 * self._total_s / self._shows if self._shows else 0.0

    def _to_bytes(self, surface) -> bytes:
        import pygame

        out = rotate(surface, self._angle)
        if out.get_size() != (self.width, self.height):
            log.warning(
                "taille %s incompatible avec le framebuffer %dx%d : recadrage",
                out.get_size(), self.width, self.height,
            )
            fitted = pygame.Surface((self.width, self.height))
            fitted.blit(out, (0, 0))
            out = fitted
        data = convert(out, self.bpp)
        row = self.width * self.bpp // 8
        if self.stride > row:
            pad = bytes(self.stride - row)
            data = b"".join(data[y * row : (y + 1) * row] + pad for y in range(self.height))
        return data

    def show(self, surface) -> None:
        start = time.perf_counter()
        data = self._to_bytes(surface)
        self._fb.seek(0)
        self._fb.write(data)
        self._shows += 1
        self._total_s += time.perf_counter() - start
        if self._shows % LOG_EVERY == 0:
            log.debug("show() : %.1f ms en moyenne sur %d images", self.average_show_ms, self._shows)

    def clear(self) -> None:
        self._fb.seek(0)
        self._fb.write(bytes(self.stride * self.height))

    def poll_events(self, events: "queue.Queue") -> None:
        pass  # le tactile et les boutons arrivent par F03 et F08

    def close(self) -> None:
        if self._shows:
            log.info("show() : %.1f ms en moyenne sur %d images", self.average_show_ms, self._shows)
        self._fb.close()
