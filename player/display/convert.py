"""Conversion d'une surface pygame vers les octets d'un framebuffer."""

from __future__ import annotations

import logging

import pygame

try:
    import numpy as np
except ImportError:  # repli sans numpy
    np = None

log = logging.getLogger(__name__)

RGB565_MASKS = (0xF800, 0x07E0, 0x001F, 0)


def total_rotation(canvas_size: tuple[int, int], fb_size: tuple[int, int], rotation: int) -> int:
    """Angle horaire total (degrés) : rotation configurée + 90° si le framebuffer
    est en paysage alors que le canevas est en portrait."""
    auto = 90 if canvas_size[0] < canvas_size[1] and fb_size[0] > fb_size[1] else 0
    return (rotation + auto) % 360


def rotate(surface: pygame.Surface, clockwise_degrees: int) -> pygame.Surface:
    """Rotation horaire (pygame tourne dans le sens antihoraire)."""
    angle = clockwise_degrees % 360
    if angle == 0:
        return surface
    return pygame.transform.rotate(surface, -angle)


def to_rgb565(surface: pygame.Surface, *, use_numpy: bool = False) -> bytes:
    """Octets RGB565 little-endian, lignes jointives (sans padding).

    Par défaut, la conversion native de pygame (blit sur une surface 16 bits) :
    environ 10 fois plus rapide que la version numpy mesurée sur PC.
    """
    if use_numpy and np is None:
        raise RuntimeError("numpy n'est pas installé")
    width, height = surface.get_size()
    if use_numpy:
        rgb = pygame.surfarray.array3d(surface).astype(np.uint16)  # (largeur, hauteur, 3)
        packed = ((rgb[:, :, 0] & 0xF8) << 8) | ((rgb[:, :, 1] & 0xFC) << 3) | (rgb[:, :, 2] >> 3)
        return np.ascontiguousarray(packed.T).astype("<u2").tobytes()

    target = pygame.Surface((width, height), 0, 16, RGB565_MASKS)
    target.blit(surface, (0, 0))
    raw = bytes(target.get_buffer().raw)
    row = width * 2
    pitch = target.get_pitch()
    if pitch == row:
        return raw[: row * height]
    return b"".join(raw[y * pitch : y * pitch + row] for y in range(height))


def to_bgra(surface: pygame.Surface) -> bytes:
    """Octets 32 bits (B, G, R, X), l'ordre habituel des framebuffers little-endian."""
    return pygame.image.tobytes(surface, "BGRA")


def convert(surface: pygame.Surface, bits_per_pixel: int) -> bytes:
    if bits_per_pixel == 16:
        return to_rgb565(surface)
    if bits_per_pixel == 32:
        return to_bgra(surface)
    raise ValueError(f"profondeur de framebuffer non prise en charge : {bits_per_pixel} bits")
