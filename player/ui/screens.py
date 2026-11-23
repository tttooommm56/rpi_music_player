"""Écrans et gestionnaire d'écrans en pile (F05)."""

from __future__ import annotations

import time
from typing import TYPE_CHECKING, Callable

from player.input import TOUCH_DOWN, TOUCH_MOVE, TOUCH_UP
from player.library import Playlist, Track
from player.ui import theme
from player.ui.widgets import (
    HEADER_H,
    MINIPLAYER_H,
    PRESSED,
    RADIUS,
    ROW_H,
    Button,
    Header,
    HoldButton,
    ListView,
    MiniPlayer,
    draw_power_icon,
    truncate,
)

if TYPE_CHECKING:
    from player.main import App

ROW_GAP = 2
MAX_VISIBLE_ROWS = 4
BANNER_H = 40
NOTIFICATION_MAX_LINES = 3


def wrap(text: str, font, max_width: int) -> list[str]:
    """Découpe `text` en lignes qui tiennent dans `max_width` pixels."""
    lines: list[str] = []
    current = ""
    for word in text.split():
        candidate = f"{current} {word}".strip()
        if current and font.size(candidate)[0] > max_width:
            lines.append(current)
            current = word
        else:
            current = candidate
    if current:
        lines.append(current)
    return lines


def wrap_ellipsis(text: str, font, max_width: int, max_lines: int) -> list[str]:
    """Comme `wrap`, limité à `max_lines` lignes ; le reste est remplacé par « … »."""
    lines = wrap(text, font, max_width)
    if len(lines) > max_lines:
        lines = lines[: max_lines - 1] + [" ".join(lines[max_lines - 1:])]
    return [truncate(line, font, max_width) for line in lines]


def format_time(seconds: float) -> str:
    """`m:ss`, ou `h:mm:ss` à partir d'une heure."""
    total = max(int(seconds), 0)
    hours, rest = divmod(total, 3600)
    minutes, secs = divmod(rest, 60)
    if hours:
        return f"{hours}:{minutes:02d}:{secs:02d}"
    return f"{minutes}:{secs:02d}"


class Screen:
    """Écran de base. Le gestionnaire dessine l'en-tête et le MiniPlayer autour du corps."""

    title = ""
    header_right = ""
    show_back = True
    show_mini = True
    show_notifications = True
    show_power = False

    def __init__(self, manager: "ScreenManager") -> None:
        self.manager = manager

    def on_enter(self) -> None:
        """Appelé à l'affichage de l'écran (empilement ou retour depuis l'écran du dessus)."""

    def refresh(self) -> None:
        """Appelé quand la bibliothèque change."""

    def update(self) -> bool:
        """Animations. Renvoie True si un nouveau rendu est nécessaire."""
        return False

    def render(self, surface) -> None:
        """Dessine le corps (zone `manager.body_rect()`)."""

    def on_tap(self, x: int, y: int) -> None:
        pass

    def on_drag(self, dy: int) -> None:
        pass

    def on_long_press(self, x: int, y: int) -> None:
        pass

    def on_touch(self, kind: str, x: int, y: int) -> None:
        """Événement tactile brut (TOUCH_DOWN, TOUCH_MOVE, TOUCH_UP), en plus des gestes."""


class ScreenManager:
    """Pile d'écrans (push/pop) avec en-tête et MiniPlayer communs."""

    def __init__(self, app: "App", width: int, height: int,
                 clock: Callable[[], float] = time.monotonic) -> None:
        import pygame

        self.app = app
        self.width = width
        self.height = height
        self.clock = clock
        self.stack: list[Screen] = []
        self.header = Header(width, clock)
        self.mini = MiniPlayer((0, height - MINIPLAYER_H, width, MINIPLAYER_H), clock)
        self._pg = pygame

    @property
    def current(self) -> Screen | None:
        return self.stack[-1] if self.stack else None

    def push(self, screen: Screen) -> None:
        self.stack.append(screen)
        screen.on_enter()
        self.app.invalidate()

    def pop(self) -> None:
        if len(self.stack) > 1:
            self.stack.pop()
            self.stack[-1].on_enter()
            self.app.invalidate()

    def remove(self, screen: Screen) -> None:
        if screen is self.current:
            self.pop()
        elif screen in self.stack:
            self.stack.remove(screen)

    def pop_to_root(self) -> None:
        """Revient à l'écran d'accueil."""
        if len(self.stack) > 1:
            del self.stack[1:]
            self.stack[-1].on_enter()
            self.app.invalidate()

    def list_rect(self):
        """Zone d'une liste : le corps, limité à 4 lignes entières."""
        body = self.body_rect()
        body.height = min(body.height, MAX_VISIBLE_ROWS * ROW_H)
        return body

    def mini_visible(self) -> bool:
        screen = self.current
        return self.app.current_track is not None and (screen is None or screen.show_mini)

    def body_rect(self):
        bottom = self.height - (MINIPLAYER_H if self.mini_visible() else 0)
        return self._pg.Rect(0, HEADER_H, self.width, bottom - HEADER_H)

    def refresh(self) -> None:
        for screen in list(self.stack):
            screen.refresh()
        self.app.invalidate()

    def update(self) -> bool:
        screen = self.current
        changed = self.header.update()
        changed = self.mini.update() or changed
        if screen is not None:
            changed = screen.update() or changed
        return changed

    def render(self, surface) -> None:
        surface.fill(theme.BACKGROUND)
        screen = self.current
        if screen is None:
            return
        screen.render(surface)
        self.header.render(surface, screen.title, show_back=screen.show_back and len(self.stack) > 1,
                           right_text=screen.header_right, show_power=screen.show_power)
        track = self.app.current_track
        if track is not None and self.mini_visible():
            self.mini.render(surface, track.title, playing=self.app.is_playing)
        notification = self.app.conversion.notification
        if notification and screen.show_notifications:
            self._render_notification(surface, notification)

    def _render_notification(self, surface, text: str) -> None:
        """Message de fin de conversion, en bas du corps (au-dessus du MiniPlayer)."""
        pygame = self._pg
        font = theme.font("small")
        margin = theme.MARGIN
        lines = wrap_ellipsis(text, font, self.width - 4 * margin, NOTIFICATION_MAX_LINES)
        height = len(lines) * font.get_linesize() + 2 * margin
        body = self.body_rect()
        box = pygame.Rect(margin, body.bottom - height - margin, self.width - 2 * margin, height)
        pygame.draw.rect(surface, theme.SURFACE, box, border_radius=RADIUS)
        pygame.draw.rect(surface, theme.ACCENT, box, width=2, border_radius=RADIUS)
        for i, line in enumerate(lines):
            label = font.render(line, True, theme.TEXT)
            surface.blit(label, label.get_rect(midtop=(box.centerx, box.top + margin + i * font.get_linesize())))

    def on_tap(self, x: int, y: int) -> None:
        screen = self.current
        if screen is None:
            return
        if screen.show_back and len(self.stack) > 1 and self.header.back.contains(x, y):
            self.header.back.press()
            self.pop()
        elif screen.show_power and self.header.power.contains(x, y):
            self.header.power.press()
            self.app.request_shutdown()
        elif self.mini_visible() and self.mini.hit_toggle(x, y):
            self.mini.toggle.press()
            self.app.toggle_pause()
        elif self.mini_visible() and self.mini.hit_title(x, y):
            self.app.open_now_playing()
        else:
            screen.on_tap(x, y)
        self.app.invalidate()

    def on_drag(self, dy: int) -> None:
        if self.current is not None:
            self.current.on_drag(dy)
            self.app.invalidate()

    def on_long_press(self, x: int, y: int) -> None:
        if self.current is not None:
            self.current.on_long_press(x, y)

    def on_touch(self, kind: str, x: int, y: int) -> None:
        if self.current is not None:
            self.current.on_touch(kind, x, y)


def _draw_row_background(surface, row, highlighted: bool, fill=theme.SURFACE) -> None:
    import pygame

    inner = row.inflate(0, -2 * ROW_GAP)
    pygame.draw.rect(surface, PRESSED if highlighted else fill, inner, border_radius=RADIUS)


def _draw_message(surface, body, lines: list[str], icon: str = "") -> None:
    font = theme.font("text")
    height = font.get_linesize()
    icon_h = theme.font("huge").get_linesize() if icon else 0
    y = body.centery - (len(lines) * height + icon_h) // 2
    if icon:
        glyph = theme.font("huge").render(icon, True, theme.ACCENT)
        surface.blit(glyph, glyph.get_rect(midtop=(body.centerx, y)))
        y += icon_h
    for line in lines:
        text = font.render(line, True, theme.TEXT_DIM)
        surface.blit(text, text.get_rect(midtop=(body.centerx, y)))
        y += height


class PlaylistsScreen(Screen):
    """Accueil « Mes playlists »."""

    title = "Mes playlists"
    show_back = False
    show_power = True
    EMPTY_MESSAGE = "Aucune musique. Envoie une playlist depuis ton téléphone !"

    def __init__(self, manager: ScreenManager) -> None:
        super().__init__(manager)
        self.list = ListView(manager.list_rect(), self._draw_row)

    def on_enter(self) -> None:
        self.refresh()

    def refresh(self) -> None:
        self.list.set_items(self.manager.app.library.playlists)

    @property
    def banner(self):
        return self.manager.app.conversion.banner

    def _fit(self) -> None:
        rect = self.manager.list_rect()
        if self.banner is not None:
            rect.top += BANNER_H
            rect.height = min(self.manager.body_rect().bottom - rect.top, MAX_VISIBLE_ROWS * ROW_H)
        self.list.set_rect(rect)

    def update(self) -> bool:
        return self.list.update()

    def _render_banner(self, surface, banner) -> None:
        import pygame

        body = self.manager.body_rect()
        rect = pygame.Rect(0, body.top, self.manager.width, BANNER_H)
        pygame.draw.rect(surface, theme.SURFACE, rect)
        room = rect.width - 2 * theme.MARGIN
        font = theme.font("text")
        if font.size(banner.text)[0] > room:
            font = theme.font("small")
        lines = wrap_ellipsis(banner.text, font, room, 2)
        line_h = font.get_linesize()
        bar_h = 4 if banner.ratio is not None else 0
        top = rect.top + (rect.height - bar_h - len(lines) * line_h) // 2
        for i, line in enumerate(lines):
            label = font.render(line, True, theme.TEXT)
            surface.blit(label, label.get_rect(midtop=(rect.centerx, top + i * line_h)))
        if banner.ratio is not None:
            track = pygame.Rect(theme.MARGIN, rect.bottom - bar_h - 3, room, bar_h)
            pygame.draw.rect(surface, theme.BACKGROUND, track, border_radius=2)
            done = track.copy()
            done.width = round(track.width * banner.ratio)
            if done.width:
                pygame.draw.rect(surface, theme.ACCENT, done, border_radius=2)

    def render(self, surface) -> None:
        self._fit()
        banner = self.banner
        if banner is not None:
            self._render_banner(surface, banner)
        if not self.list.items:
            body = self.list.rect
            lines = wrap(self.EMPTY_MESSAGE, theme.font("text"), body.width - 2 * theme.MARGIN * 2)
            _draw_message(surface, body, lines, icon="♪")
            return
        self.list.render(surface)

    def _draw_row(self, surface, row, playlist: Playlist, index: int, highlighted: bool) -> None:
        font = theme.font("text")
        if self._preparing(playlist):
            _draw_row_background(surface, row, False)
            text = truncate(f"{playlist.name} – préparation…", font, row.width - 4 * theme.MARGIN)
            label = font.render(text, True, theme.TEXT_DIM)
            surface.blit(label, label.get_rect(midleft=(row.left + theme.MARGIN * 2, row.centery)))
            return
        _draw_row_background(surface, row, highlighted)
        count = font.render(str(len(playlist.tracks)), True, theme.TEXT_DIM)
        right = row.right - theme.MARGIN * 2
        surface.blit(count, count.get_rect(midright=(right, row.centery)))
        right -= count.get_width() + theme.MARGIN
        if playlist.converting:
            spinner = font.render("⟳", True, theme.ACCENT)
            surface.blit(spinner, spinner.get_rect(midright=(right, row.centery)))
            right -= spinner.get_width() + theme.MARGIN
        left = row.left + theme.MARGIN * 2
        note = font.render("♪", True, theme.ACCENT)
        surface.blit(note, note.get_rect(midleft=(left, row.centery)))
        left += note.get_width() + theme.MARGIN
        name = font.render(truncate(playlist.name, font, right - left), True, theme.TEXT)
        surface.blit(name, name.get_rect(midleft=(left, row.centery)))

    @staticmethod
    def _preparing(playlist: Playlist) -> bool:
        """Nouvelle playlist en cours de conversion, sans aucun morceau prêt."""
        return playlist.converting and not playlist.tracks

    def on_tap(self, x: int, y: int) -> None:
        self._fit()
        index = self.list.index_at(x, y)
        if index is None or self._preparing(self.list.items[index]):
            return
        self.list.on_tap(x, y)
        self.manager.push(TracksScreen(self.manager, self.list.items[index].name))

    def on_drag(self, dy: int) -> None:
        self.list.on_drag(dy)


class TracksScreen(Screen):
    """Écran « Morceaux » d'une playlist : « Tout écouter » puis un morceau par ligne."""

    def __init__(self, manager: ScreenManager, playlist_name: str) -> None:
        super().__init__(manager)
        self.playlist_name = playlist_name
        self.title = playlist_name
        self.list = ListView(manager.list_rect(), self._draw_row)

    @property
    def playlist(self) -> Playlist | None:
        return self.manager.app.library.get(self.playlist_name)

    def on_enter(self) -> None:
        self.refresh()

    def refresh(self) -> None:
        playlist = self.playlist
        if playlist is None:
            self.manager.remove(self)
            return
        # Ligne 0 : « Tout écouter » (None) ; les morceaux suivent.
        self.list.set_items([None, *playlist.tracks] if playlist.tracks else [])

    def _fit(self) -> None:
        self.list.set_rect(self.manager.list_rect())

    def update(self) -> bool:
        return self.list.update()

    def render(self, surface) -> None:
        self._fit()
        if not self.list.items:
            playlist = self.playlist
            text = "Conversion en cours…" if playlist and playlist.converting else "Aucun morceau pour l'instant"
            _draw_message(surface, self.list.rect, [text])
            return
        self.list.render(surface)

    def _draw_row(self, surface, row, track: Track | None, index: int, highlighted: bool) -> None:
        font = theme.font("text")
        if track is None:
            _draw_row_background(surface, row, highlighted, fill=theme.ACCENT)
            label = font.render("▶ Tout écouter", True, theme.BACKGROUND)
            surface.blit(label, label.get_rect(center=row.center))
            return
        _draw_row_background(surface, row, highlighted)
        current = self.manager.app.current_track
        playing = current is not None and current.path == track.path
        color = theme.ACCENT if playing else theme.TEXT
        left = row.left + theme.MARGIN * 2
        if playing:
            note = font.render("♪", True, theme.ACCENT)
            surface.blit(note, note.get_rect(midleft=(left, row.centery)))
            left += note.get_width() + theme.MARGIN
        room = row.right - theme.MARGIN * 2 - left
        title = font.render(truncate(track.title, font, room), True, color)
        if track.artist:
            small = theme.font("small")
            artist = small.render(truncate(track.artist, small, room), True, theme.TEXT_DIM)
            surface.blit(title, (left, row.top + ROW_GAP + 5))
            surface.blit(artist, (left, row.top + ROW_GAP + 5 + title.get_height() + 1))
        else:
            surface.blit(title, title.get_rect(midleft=(left, row.centery)))

    def on_tap(self, x: int, y: int) -> None:
        self._fit()
        index = self.list.on_tap(x, y)
        playlist = self.playlist
        if index is None or playlist is None:
            return
        self.manager.app.play(playlist.tracks, max(index - 1, 0), playlist.name)
        self.manager.app.open_now_playing()

    def on_drag(self, dy: int) -> None:
        self.list.on_drag(dy)

    def on_long_press(self, x: int, y: int) -> None:
        """Appui long sur l'en-tête (hors bouton retour) : confirmation de suppression."""
        playlist = self.playlist
        if playlist is None or y >= HEADER_H or x < theme.MIN_TOUCH:
            return
        self.manager.push(ConfirmDeleteScreen(self.manager, playlist.name, len(playlist.tracks)))


class ConfirmDeleteScreen(Screen):
    """Confirmation de suppression : « Oui » doit être maintenu 2 s (F11)."""

    title = "Attention"
    show_mini = False
    show_notifications = False
    HOLD_S = 2.0

    def __init__(self, manager: ScreenManager, playlist_name: str, track_count: int) -> None:
        super().__init__(manager)
        self.playlist_name = playlist_name
        self.track_count = track_count
        gap = 12
        left = (manager.width - 2 * 100 - gap) // 2
        self.no = Button((left, 232, 100, 64), "Non")
        self.yes = HoldButton((left + 100 + gap, 232, 100, 64), "Oui", hold_s=self.HOLD_S)

    def update(self) -> bool:
        if self.yes.take_completed():
            self.yes.cancel()
            self.manager.app.delete_playlist(self.playlist_name)
            return True
        changed = self.no.update()
        return self.yes.update() or changed

    def render(self, surface) -> None:
        width = self.manager.width
        title_font, small = theme.font("title"), theme.font("text")
        room = width - 4 * theme.MARGIN
        lines = [("Supprimer", theme.TEXT)]
        name = wrap_ellipsis(f"« {self.playlist_name} » ?", title_font, room, 2)
        lines += [(line, theme.TEXT) for line in name]
        count = "1 chanson" if self.track_count == 1 else f"{self.track_count} chansons"
        y = 64
        for text, color in lines:
            label = title_font.render(text, True, color)
            surface.blit(label, label.get_rect(midtop=(width // 2, y)))
            y += title_font.get_linesize()
        label = small.render(count, True, theme.TEXT_DIM)
        surface.blit(label, label.get_rect(midtop=(width // 2, y + theme.MARGIN)))
        if self.yes.held:
            hint = theme.font("small").render("Garde le doigt appuyé", True, theme.TEXT)
            surface.blit(hint, hint.get_rect(midbottom=(width // 2, self.yes.rect.top - theme.MARGIN)))
        self.no.render(surface)
        self.yes.render(surface, fill=theme.DANGER)

    def on_tap(self, x: int, y: int) -> None:
        if self.no.contains(x, y):
            self.no.press()
            self.manager.pop()

    def on_touch(self, kind: str, x: int, y: int) -> None:
        if kind == TOUCH_DOWN and self.yes.contains(x, y):
            self.yes.start()
        elif kind == TOUCH_MOVE and self.yes.held and not self.yes.contains(x, y):
            self.yes.cancel()
        elif kind == TOUCH_UP:
            self.yes.cancel()
        else:
            return
        self.manager.app.invalidate()


class ConfirmShutdownScreen(Screen):
    """Confirmation d'extinction (F12) : retour automatique après 10 s sans action."""

    title = "Éteindre"
    show_mini = False
    show_notifications = False
    TIMEOUT_S = 10.0

    def __init__(self, manager: ScreenManager) -> None:
        super().__init__(manager)
        gap = 12
        left = (manager.width - 2 * 100 - gap) // 2
        self.no = Button((left, 232, 100, 64), "Non")
        self.yes = Button((left + 100 + gap, 232, 100, 64), "Oui")
        self._deadline = 0.0

    def on_enter(self) -> None:
        self._rearm()

    def _rearm(self) -> None:
        self._deadline = self.manager.clock() + self.TIMEOUT_S

    def update(self) -> bool:
        if self.manager.clock() >= self._deadline:
            self.manager.pop()
            return True
        changed = self.no.update()
        return self.yes.update() or changed

    def render(self, surface) -> None:
        width = self.manager.width
        draw_power_icon(surface, (width // 2, 100), 26, theme.ACCENT, 5)
        font = theme.font("title")
        for i, text in enumerate(("Éteindre le", "lecteur ?")):
            label = font.render(text, True, theme.TEXT)
            surface.blit(label, label.get_rect(midtop=(width // 2, 142 + i * font.get_linesize())))
        self.no.render(surface)
        self.yes.render(surface, fill=theme.DANGER)

    def on_tap(self, x: int, y: int) -> None:
        if self.no.contains(x, y):
            self.no.press()
            self.manager.pop()
        elif self.yes.contains(x, y):
            self.yes.press()
            self.manager.app.confirm_shutdown()

    def on_touch(self, kind: str, x: int, y: int) -> None:
        self._rearm()


class GoodbyeScreen(Screen):
    """« Au revoir ! » 2 s, puis consigne de débranchement ; la commande est lancée ensuite (F12)."""

    title = ""
    show_back = False
    show_mini = False
    show_notifications = False
    GOODBYE_S = 2.0
    UNPLUG_MESSAGE = "Tu peux débrancher quand l'écran est noir"

    def __init__(self, manager: ScreenManager) -> None:
        super().__init__(manager)
        self.phase = 0
        self._since = 0.0

    def on_enter(self) -> None:
        if self.phase == 0:
            self._since = self.manager.clock()

    def update(self) -> bool:
        if self.phase == 0 and self.manager.clock() - self._since >= self.GOODBYE_S:
            self.phase = 1
            return True
        if self.phase == 1:
            # l'écran du message a été dessiné pendant ce tour de boucle
            self.phase = 2
            self.manager.app.power_off()
        return False

    def render(self, surface) -> None:
        body = self.manager.body_rect()
        if self.phase == 0:
            draw_power_icon(surface, (body.centerx, body.centery - 40), 26, theme.ACCENT, 5)
            font = theme.font("title")
            label = font.render("Au revoir !", True, theme.TEXT)
            surface.blit(label, label.get_rect(midtop=(body.centerx, body.centery + 4)))
        else:
            lines = wrap(self.UNPLUG_MESSAGE, theme.font("text"), body.width - 4 * theme.MARGIN)
            _draw_message(surface, body, lines)


class NowPlayingScreen(Screen):
    """Écran « En cours » : morceau, progression, commandes et volume (F07)."""

    show_mini = False
    show_notifications = False
    TITLE_MAX_LINES = 2
    VOLUME_SEGMENTS = 10

    def __init__(self, manager: ScreenManager) -> None:
        super().__init__(manager)
        import pygame

        width = manager.width
        self.previous = Button((4, 200, 64, 64))
        self.play = Button((88, 200, 64, 64))
        self.next = Button((172, 200, 64, 64))
        self.volume_down = Button((theme.MARGIN, 268, 56, 48), "−", "title")
        self.volume_up = Button((width - theme.MARGIN - 56, 268, 56, 48), "+", "title")
        self.buttons = (self.previous, self.play, self.next, self.volume_down, self.volume_up)
        self._second = -1
        self._pg = pygame

    @property
    def title(self) -> str:
        track = self.manager.app.current_track
        return track.path.parent.name if track else ""

    @property
    def header_right(self) -> str:
        app = self.manager.app
        return f"{app.index + 1}/{len(app.queue)}" if app.current_track else ""

    def on_enter(self) -> None:
        self.refresh()

    def refresh(self) -> None:
        if self.manager.app.current_track is None:
            self.manager.remove(self)

    def update(self) -> bool:
        changed = False
        for button in self.buttons:
            changed = button.update() or changed
        app = self.manager.app
        if app.is_playing and int(app.audio.position_s) != self._second:
            changed = True
        return changed

    def render(self, surface) -> None:
        app = self.manager.app
        track = app.current_track
        if track is None:
            return
        width = self.manager.width
        text_room = width - 2 * theme.MARGIN * 2

        icon = theme.font("huge").render("♪♪", True, theme.ACCENT)
        surface.blit(icon, icon.get_rect(center=(width // 2, 68)))

        font = theme.font("title")
        lines = wrap_ellipsis(track.title, font, text_room, self.TITLE_MAX_LINES)
        line_h = font.get_linesize()
        top = 94 + (self.TITLE_MAX_LINES - len(lines)) * line_h // 2
        for i, line in enumerate(lines):
            label = font.render(line, True, theme.TEXT)
            surface.blit(label, label.get_rect(midtop=(width // 2, top + i * line_h)))

        small = theme.font("artist")
        if app.audio.finished:
            subtitle, color = "Fini !", theme.ACCENT
        else:
            subtitle, color = truncate(track.artist, small, text_room), theme.TEXT_DIM
        if subtitle:
            label = small.render(subtitle, True, color)
            surface.blit(label, label.get_rect(midtop=(width // 2, 148)))

        self._render_progress(surface, track.duration)
        self._render_transport(surface)
        self._render_volume(surface)

    def _render_progress(self, surface, duration: float) -> None:
        pygame = self._pg
        app = self.manager.app
        position = app.audio.position_s
        self._second = int(position)
        margin = theme.MARGIN * 2
        bar = pygame.Rect(margin, 174, self.manager.width - 2 * margin, 6)
        pygame.draw.rect(surface, theme.SURFACE, bar, border_radius=3)
        ratio = min(position / duration, 1.0) if duration > 0 else 0.0
        done = bar.copy()
        done.width = round(bar.width * ratio)
        if done.width:
            pygame.draw.rect(surface, theme.ACCENT, done, border_radius=3)
        pygame.draw.circle(surface, theme.TEXT, (bar.left + done.width, bar.centery), 6)
        font = theme.font("small")
        elapsed = font.render(format_time(position), True, theme.TEXT_DIM)
        total = font.render(format_time(duration), True, theme.TEXT_DIM)
        surface.blit(elapsed, elapsed.get_rect(topleft=(margin, 182)))
        surface.blit(total, total.get_rect(topright=(bar.right, 182)))

    def _render_transport(self, surface) -> None:
        pygame = self._pg
        playing = self.manager.app.is_playing
        for button in (self.previous, self.play, self.next):
            button.render(surface)
        color = theme.TEXT
        cx, cy = self.previous.rect.center
        pygame.draw.rect(surface, color, (cx - 14, cy - 12, 4, 24))
        pygame.draw.polygon(surface, color, [(cx + 14, cy - 12), (cx + 14, cy + 12), (cx - 8, cy)])
        cx, cy = self.next.rect.center
        pygame.draw.rect(surface, color, (cx + 10, cy - 12, 4, 24))
        pygame.draw.polygon(surface, color, [(cx - 14, cy - 12), (cx - 14, cy + 12), (cx + 8, cy)])
        cx, cy = self.play.rect.center
        if playing:
            for dx in (-12, 3):
                pygame.draw.rect(surface, theme.ACCENT, (cx + dx, cy - 14, 9, 28))
        else:
            pygame.draw.polygon(surface, theme.ACCENT, [(cx - 11, cy - 16), (cx - 11, cy + 16), (cx + 15, cy)])

    def _render_volume(self, surface) -> None:
        pygame = self._pg
        self.volume_down.render(surface)
        self.volume_up.render(surface)
        filled = (self.manager.app.audio.volume + 5) // 10
        seg_w, gap, seg_h = 8, 3, 20
        total = self.VOLUME_SEGMENTS * seg_w + (self.VOLUME_SEGMENTS - 1) * gap
        left = (self.manager.width - total) // 2
        top = self.volume_down.rect.centery - seg_h // 2
        for i in range(self.VOLUME_SEGMENTS):
            color = theme.ACCENT if i < filled else theme.SURFACE
            pygame.draw.rect(surface, color, (left + i * (seg_w + gap), top, seg_w, seg_h), border_radius=2)

    def on_tap(self, x: int, y: int) -> None:
        audio = self.manager.app.audio
        actions = (
            (self.previous, audio.previous),
            (self.play, audio.play_pause),
            (self.next, audio.next),
            (self.volume_down, audio.volume_down),
            (self.volume_up, audio.volume_up),
        )
        for button, action in actions:
            if button.contains(x, y):
                button.press()
                action()
                return
