"""Widgets réutilisables : Button, ListView, Header, MiniPlayer (F05)."""

from __future__ import annotations

import math
import time
from typing import Callable

from player.ui import theme

HEADER_H = 40
MINIPLAYER_H = 48
ROW_H = 56
HIGHLIGHT_S = 0.15
SCROLLBAR_W = 3
RADIUS = 8

# Couleur d'une zone touchée pendant HIGHLIGHT_S.
PRESSED = (84, 90, 104)

_INERTIA_MIN_SPEED = 20.0   # px/s : en dessous, le défilement s'arrête
_INERTIA_TAU_S = 0.25       # constante de temps de décroissance
_DRAG_IDLE_S = 0.06         # sans glissement depuis ce délai : le doigt est levé


def truncate(text: str, font, max_width: int) -> str:
    """Tronque `text` avec « … » pour qu'il tienne dans `max_width` pixels."""
    if font.size(text)[0] <= max_width:
        return text
    low, high = 0, len(text)
    while low < high:
        mid = (low + high + 1) // 2
        if font.size(text[:mid].rstrip() + "…")[0] <= max_width:
            low = mid
        else:
            high = mid - 1
    return text[:low].rstrip() + "…"


class Button:
    """Rectangle arrondi avec texte court (`label`) ; la zone tactile fait au moins 48×48 px."""

    def __init__(
        self,
        rect,
        label: str = "",
        font: str = "text",
        clock: Callable[[], float] = time.monotonic,
    ) -> None:
        import pygame

        self.rect = pygame.Rect(rect)
        self.label = label
        self.font = font
        self._clock = clock
        self._pressed_until = 0.0
        self._was_pressed = False

    def hit_rect(self):
        rect = self.rect.copy()
        rect.inflate_ip(max(0, theme.MIN_TOUCH - rect.width), max(0, theme.MIN_TOUCH - rect.height))
        return rect

    def contains(self, x: int, y: int) -> bool:
        return self.hit_rect().collidepoint(x, y)

    def press(self) -> None:
        self._pressed_until = self._clock() + HIGHLIGHT_S
        self._was_pressed = True

    def highlighted(self) -> bool:
        return self._clock() < self._pressed_until

    def update(self) -> bool:
        """Renvoie True quand la surbrillance vient de s'éteindre (un nouveau rendu est utile)."""
        if self._was_pressed and not self.highlighted():
            self._was_pressed = False
            return True
        return False

    def render(self, surface, fill=theme.SURFACE, color=theme.TEXT) -> None:
        import pygame

        background = PRESSED if self.highlighted() else fill
        pygame.draw.rect(surface, background, self.rect, border_radius=RADIUS)
        if self.label:
            text = theme.font(self.font).render(self.label, True, color)
            surface.blit(text, text.get_rect(center=self.rect.center))


class HoldButton(Button):
    """Bouton à maintenir `hold_s` secondes ; une jauge se remplit, le relâchement annule."""

    def __init__(
        self,
        rect,
        label: str = "",
        font: str = "text",
        clock: Callable[[], float] = time.monotonic,
        hold_s: float = 2.0,
    ) -> None:
        super().__init__(rect, label, font, clock)
        self.hold_s = hold_s
        self._since: float | None = None
        self._done = False

    @property
    def held(self) -> bool:
        return self._since is not None

    @property
    def progress(self) -> float:
        if self._since is None:
            return 0.0
        return min((self._clock() - self._since) / self.hold_s, 1.0)

    def start(self) -> None:
        self._since = self._clock()
        self._done = False

    def cancel(self) -> bool:
        """Relâchement ou doigt sorti du bouton. Renvoie True si un maintien était en cours."""
        was_held = self._since is not None
        self._since = None
        return was_held

    def update(self) -> bool:
        """Renvoie True tant que la jauge évolue (un rendu est nécessaire)."""
        if self._since is None:
            return super().update()
        return True

    def take_completed(self) -> bool:
        """True une seule fois, quand le maintien a atteint `hold_s`."""
        if self._since is not None and not self._done and self.progress >= 1.0:
            self._done = True
            return True
        return False

    def render(self, surface, fill=theme.SURFACE, color=theme.TEXT) -> None:
        import pygame

        super().render(surface, fill, color)
        progress = self.progress
        if progress <= 0:
            return
        gauge = self.rect.copy()
        gauge.width = round(self.rect.width * progress)
        previous_clip = surface.get_clip()
        surface.set_clip(gauge.clip(previous_clip))
        pygame.draw.rect(surface, theme.DANGER_FILL, self.rect, border_radius=RADIUS)
        surface.set_clip(previous_clip)
        if self.label:
            text = theme.font(self.font).render(self.label, True, color)
            surface.blit(text, text.get_rect(center=self.rect.center))


class ListView:
    """Liste verticale à lignes de 56 px, défilement au doigt avec inertie légère."""

    def __init__(
        self,
        rect,
        draw_row: Callable,
        row_height: int = ROW_H,
        clock: Callable[[], float] = time.monotonic,
    ) -> None:
        import pygame

        self.rect = pygame.Rect(rect)
        self.draw_row = draw_row
        self.row_height = row_height
        self.items: list = []
        self.offset = 0.0
        self._clock = clock
        self._velocity = 0.0
        self._last_drag = 0.0
        self._last_update = clock()
        self._pressed: tuple[int, float] | None = None

    @property
    def max_offset(self) -> float:
        return max(0.0, len(self.items) * self.row_height - self.rect.height)

    def set_rect(self, rect) -> None:
        import pygame

        self.rect = pygame.Rect(rect)
        self._clamp()

    def set_items(self, items: list) -> None:
        """Remplace le contenu en conservant la position de défilement."""
        self.items = list(items)
        self._clamp()

    def scroll_to(self, index: int) -> None:
        self.offset = index * self.row_height
        self._clamp()

    def index_at(self, x: int, y: int) -> int | None:
        """Indice de l'élément à l'écran en (x, y), selon le décalage de défilement."""
        if not self.rect.collidepoint(x, y):
            return None
        index = int((y - self.rect.top + self.offset) // self.row_height)
        return index if 0 <= index < len(self.items) else None

    def on_tap(self, x: int, y: int) -> int | None:
        self._velocity = 0.0
        index = self.index_at(x, y)
        if index is not None:
            self._pressed = (index, self._clock() + HIGHLIGHT_S)
        return index

    def on_drag(self, dy: int) -> None:
        now = self._clock()
        dt = max(now - self._last_drag, 0.005)
        instant = -dy / dt if dt < 0.2 else 0.0
        self._velocity = 0.5 * self._velocity + 0.5 * instant
        self._last_drag = now
        self.offset -= dy
        self._clamp()

    def update(self) -> bool:
        """Anime l'inertie et la surbrillance. Renvoie True si un nouveau rendu est utile."""
        now = self._clock()
        dt = min(now - self._last_update, 0.1)
        self._last_update = now
        changed = False
        if self._pressed and now >= self._pressed[1]:
            self._pressed = None
            changed = True
        if self._velocity and now - self._last_drag > _DRAG_IDLE_S:
            before = self.offset
            self.offset += self._velocity * dt
            self._clamp()
            self._velocity *= math.exp(-dt / _INERTIA_TAU_S)
            if abs(self._velocity) < _INERTIA_MIN_SPEED or self.offset == before:
                self._velocity = 0.0
            changed = changed or self.offset != before
        return changed

    def render(self, surface) -> None:
        import pygame

        if not self.items:
            return
        previous_clip = surface.get_clip()
        surface.set_clip(self.rect)
        first = int(self.offset // self.row_height)
        width = self.rect.width - SCROLLBAR_W - 2
        pressed = self._pressed[0] if self._pressed and self._clock() < self._pressed[1] else None
        for index in range(first, len(self.items)):
            top = self.rect.top + index * self.row_height - round(self.offset)
            if top >= self.rect.bottom:
                break
            row = pygame.Rect(self.rect.left, top, width, self.row_height)
            self.draw_row(surface, row, self.items[index], index, index == pressed)
        self._render_scrollbar(surface)
        surface.set_clip(previous_clip)

    def _render_scrollbar(self, surface) -> None:
        import pygame

        if self.max_offset <= 0:
            return
        total = len(self.items) * self.row_height
        bar_h = max(16, round(self.rect.height * self.rect.height / total))
        travel = self.rect.height - bar_h
        top = self.rect.top + round(travel * self.offset / self.max_offset)
        bar = pygame.Rect(self.rect.right - SCROLLBAR_W - 1, top, SCROLLBAR_W, bar_h)
        pygame.draw.rect(surface, theme.TEXT_DIM, bar, border_radius=SCROLLBAR_W // 2)

    def _clamp(self) -> None:
        self.offset = min(max(self.offset, 0.0), self.max_offset)


def draw_power_icon(surface, center, radius: int, color, width: int = 3) -> None:
    """Symbole ⏻ : cercle ouvert en haut et trait vertical (dessiné, DejaVu ne l'a pas toujours)."""
    import pygame

    cx, cy = center
    box = pygame.Rect(0, 0, 2 * radius, 2 * radius)
    box.center = center
    gap = 0.7
    pygame.draw.arc(surface, color, box, math.pi / 2 + gap, math.pi / 2 + 2 * math.pi - gap, width)
    pygame.draw.line(surface, color, (cx, cy - radius - 1), (cx, cy - 1), width)


class Header:
    """Bandeau de 40 px : titre centré, bouton « Retour » (←) et bouton d'extinction (⏻) optionnels."""

    def __init__(self, width: int, clock: Callable[[], float] = time.monotonic) -> None:
        import pygame

        self.rect = pygame.Rect(0, 0, width, HEADER_H)
        self.back = Button((0, 0, theme.MIN_TOUCH, HEADER_H), "←", "title", clock)
        self.power = Button((width - theme.MIN_TOUCH, 0, theme.MIN_TOUCH, HEADER_H), "", "title", clock)

    def update(self) -> bool:
        changed = self.back.update()
        return self.power.update() or changed

    def render(self, surface, title: str, show_back: bool, right_text: str = "",
               show_power: bool = False) -> None:
        import pygame

        pygame.draw.rect(surface, theme.SURFACE, self.rect)
        if right_text:
            small = theme.font("small").render(right_text, True, theme.TEXT_DIM)
            surface.blit(small, small.get_rect(midright=(self.rect.right - theme.MARGIN, self.rect.centery)))
        font = theme.font("title")
        room = self.rect.width - 2 * theme.MIN_TOUCH
        text = font.render(truncate(title, font, room), True, theme.TEXT)
        surface.blit(text, text.get_rect(center=self.rect.center))
        if show_back:
            self.back.render(surface, fill=theme.SURFACE)
        if show_power:
            self.power.render(surface, fill=theme.SURFACE)
            draw_power_icon(surface, self.power.rect.center, 9, theme.TEXT)


class MiniPlayer:
    """Bandeau de 48 px : titre tronqué (tap = écran de lecture) et bouton lecture/pause."""

    def __init__(self, rect, clock: Callable[[], float] = time.monotonic) -> None:
        import pygame

        self.rect = pygame.Rect(rect)
        self._clock = clock
        self.toggle = Button((0, 0, 0, 0), "", "title", clock)
        self.set_rect(rect)

    def set_rect(self, rect) -> None:
        import pygame

        self.rect = pygame.Rect(rect)
        self.toggle.rect = pygame.Rect(
            self.rect.right - theme.MIN_TOUCH, self.rect.top, theme.MIN_TOUCH, self.rect.height
        )

    def update(self) -> bool:
        return self.toggle.update()

    def hit_toggle(self, x: int, y: int) -> bool:
        return self.toggle.contains(x, y)

    def hit_title(self, x: int, y: int) -> bool:
        return self.rect.collidepoint(x, y) and not self.toggle.contains(x, y)

    def render(self, surface, title: str, playing: bool) -> None:
        import pygame

        pygame.draw.rect(surface, theme.SURFACE, self.rect)
        pygame.draw.line(surface, theme.ACCENT, self.rect.topleft, self.rect.topright)
        font = theme.font("text")
        room = self.rect.width - theme.MIN_TOUCH - 2 * theme.MARGIN
        text = font.render(truncate(title, font, room), True, theme.TEXT)
        surface.blit(text, text.get_rect(midleft=(self.rect.left + theme.MARGIN, self.rect.centery)))
        self.toggle.render(surface)
        self._draw_icon(surface, playing)

    def _draw_icon(self, surface, playing: bool) -> None:
        import pygame

        cx, cy = self.toggle.rect.center
        if playing:
            for dx in (-7, 2):
                pygame.draw.rect(surface, theme.ACCENT, (cx + dx, cy - 9, 5, 18))
        else:
            pygame.draw.polygon(surface, theme.ACCENT, [(cx - 7, cy - 10), (cx - 7, cy + 10), (cx + 9, cy)])
