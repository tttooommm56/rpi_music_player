"""Point d'entrée et boucle principale du lecteur."""

from __future__ import annotations

import argparse
import logging
import os
import queue
import signal
import subprocess
import threading
import time
from pathlib import Path
from typing import Callable

from player.audio import PAUSED, PLAYING, AudioPlayer, Backend
from player.config import Config, load_config, setup_logging
from player.input import (
    BUTTON_LONG,
    BUTTON_SHORT,
    DRAG,
    LONG_PRESS,
    QUIT,
    TAP,
    TOUCH_DOWN,
    TOUCH_MOVE,
    TOUCH_UP,
    Event,
)
from player.deletion import delete_playlist, finish_pending_deletions
from player.input.buttons import start_buttons
from player.input.gestures import GestureRecognizer
from player.input.touch import start_touch
from player.library import Library, Track
from player.progress import ConversionMonitor
from player.ui.screens import (
    ConfirmShutdownScreen,
    GoodbyeScreen,
    NowPlayingScreen,
    PlaylistsScreen,
    ScreenManager,
)

log = logging.getLogger(__name__)

DEFAULT_CONFIG = Path(__file__).resolve().parent.parent / "config.toml"
FPS_MAX = 30


def system_poweroff() -> None:
    """Éteint le Pi ; `systemctl poweroff` est autorisé sans mot de passe pour `pi` (F13)."""
    subprocess.run(["systemctl", "poweroff"], check=True, timeout=10)


class App:
    """État de l'application : bibliothèque, écrans et état de lecture."""

    def __init__(
        self,
        config: Config,
        backend: Backend | None = None,
        poweroff: Callable[[], None] = system_poweroff,
        clock: Callable[[], float] = time.monotonic,
    ) -> None:
        self.config = config
        self.poweroff = poweroff
        self.dirty = True
        self.running = True
        self.gestures = GestureRecognizer()
        self.library = Library(config.paths.music, config.paths.state_dir)
        self.library.on_change(self._on_library_change)
        self.conversion = ConversionMonitor(config.paths.state_dir)
        self.audio = AudioPlayer(
            config.paths.state_dir,
            config.audio.default_volume,
            config.audio.volume_step,
            backend,
        )
        self.audio.on_change = self.invalidate
        self.screens = ScreenManager(self, config.display.width, config.display.height, clock)
        self.screens.push(PlaylistsScreen(self.screens))
        self._shutdown_hooks: list[Callable[[], None]] = []

    def on_shutdown(self, hook: Callable[[], None]) -> None:
        """Enregistre une action d'arrêt (audio, GPIO...), exécutée dans l'ordre inverse."""
        self._shutdown_hooks.append(hook)

    def handle(self, event: Event) -> None:
        if event.kind == QUIT:
            self.running = False
        elif event.kind in (TOUCH_DOWN, TOUCH_MOVE, TOUCH_UP):
            self.screens.on_touch(event.kind, event.x, event.y)
            for gesture in self.gestures.feed(event):
                self.on_gesture(gesture)
        elif event.kind in (BUTTON_SHORT, BUTTON_LONG):
            self.on_button(event.button, long=event.kind == BUTTON_LONG)

    def on_button(self, name: str, long: bool = False) -> None:
        """Boutons physiques (F08) : K1 lecture/pause, K2 suivant/précédent, K3 réveil/extinction."""
        log.debug("bouton : %s%s", name, " (long)" if long else "")
        if isinstance(self.screens.current, GoodbyeScreen):
            return
        if name == "k1" and not long:
            self.play_or_resume()
        elif name == "k2":
            if long:
                self.audio.previous()
            else:
                self.audio.next()
        elif name == "k3":
            if long:
                self.request_shutdown()
            else:
                self.invalidate()  # l'écran ne s'éteint pas encore : simple réaffichage

    def request_shutdown(self) -> None:
        """Icône ⏻ ou K3 long (F12) : affiche la confirmation ; un second appui vaut « Oui »."""
        current = self.screens.current
        if isinstance(current, ConfirmShutdownScreen):
            self.confirm_shutdown()
        elif not isinstance(current, GoodbyeScreen):
            self.screens.push(ConfirmShutdownScreen(self.screens))

    def confirm_shutdown(self) -> None:
        """Arrête la lecture, sauvegarde l'état, puis affiche l'au revoir avant la commande."""
        log.info("extinction demandée")
        self.audio.stop()
        self.audio.save()
        self.screens.pop()
        self.screens.push(GoodbyeScreen(self.screens))

    def power_off(self) -> None:
        try:
            self.poweroff()
        except (OSError, subprocess.SubprocessError):
            log.exception("extinction impossible")
            self.screens.pop()
            self.conversion.notify("Impossible d'éteindre")
            self.invalidate()

    def simulate_poweroff(self) -> None:
        """Mode `--dev` : journal puis fermeture de l'application."""
        log.warning("extinction simulée")
        self.running = False

    def play_or_resume(self) -> None:
        """K1 : lecture/pause, ou démarrage de la dernière playlist (sinon la première)."""
        if self.audio.queue:
            self.toggle_pause()
            return
        playlists = [p for p in self.library.playlists if p.tracks]
        chosen = next((p for p in playlists if p.name == self.audio.last_playlist), None)
        if chosen is None and playlists:
            chosen = playlists[0]
        if chosen is not None:
            self.play(chosen.tracks, 0, chosen.name)

    def invalidate(self) -> None:
        self.dirty = True

    def _on_library_change(self) -> None:
        self.audio.sync({t.path for p in self.library.playlists for t in p.tracks})
        self.screens.refresh()

    @property
    def queue(self) -> list[Track]:
        return self.audio.queue

    @property
    def index(self) -> int:
        return self.audio.index

    @property
    def current_track(self) -> Track | None:
        return self.audio.current_track

    @property
    def paused(self) -> bool:
        return self.audio.state == PAUSED

    @property
    def is_playing(self) -> bool:
        return self.audio.state == PLAYING

    def play(self, tracks: list[Track], index: int = 0, playlist: str | None = None) -> None:
        """Charge une file de lecture à partir de `index` ; `playlist` est mémorisée pour K1."""
        self.audio.load_queue(tracks, index)
        self.audio.remember_playlist(playlist)
        self.invalidate()

    def delete_playlist(self, name: str) -> bool:
        """Supprime une playlist (F11) et revient à l'accueil. Renvoie False en cas d'échec."""
        playlist = self.library.get(name)
        current = self.current_track
        if playlist is not None and current is not None and current.path.parent == playlist.path:
            self.audio.stop()
        try:
            delete_playlist(self.config.paths.music, self.config.paths.inbox, name)
        except OSError:
            log.exception("suppression de la playlist %s impossible", name)
            self.screens.pop()
            self.conversion.notify("Impossible de supprimer")
            self.library.scan()
            self._on_library_change()
            return False
        self.screens.pop_to_root()
        self.library.scan()
        self._on_library_change()
        self.conversion.notify(f"{name} supprimée")
        return True

    def toggle_pause(self) -> None:
        self.audio.play_pause()
        self.invalidate()

    def open_now_playing(self) -> None:
        """Ouvre l'écran de lecture (F07) s'il n'est pas déjà affiché."""
        if self.current_track is None or isinstance(self.screens.current, NowPlayingScreen):
            return
        self.screens.push(NowPlayingScreen(self.screens))

    def update(self) -> None:
        """Appelé à chaque tour de boucle (appui long, animations...)."""
        self.library.poll()
        if self.conversion.update():
            self.invalidate()
        self.audio.update()
        if self.screens.update():
            self.invalidate()
        for gesture in self.gestures.poll():
            self.on_gesture(gesture)

    def on_gesture(self, gesture: Event) -> None:
        """Distribue les gestes (TAP, DRAG, LONG_PRESS) à l'écran courant."""
        log.debug("geste : %s", gesture)
        if gesture.kind == TAP:
            self.screens.on_tap(gesture.x, gesture.y)
        elif gesture.kind == DRAG:
            self.screens.on_drag(gesture.dy)
        elif gesture.kind == LONG_PRESS:
            self.screens.on_long_press(gesture.x, gesture.y)

    def render(self, surface) -> None:
        self.screens.render(surface)

    def shutdown(self) -> None:
        for hook in reversed(self._shutdown_hooks):
            try:
                hook()
            except Exception:
                log.exception("erreur pendant l'arrêt")
        self._shutdown_hooks.clear()


def run_loop(
    app: App,
    display,
    canvas,
    events: "queue.Queue[Event]",
    stop: threading.Event,
    tick: Callable[[], None],
) -> None:
    """Boucle principale : entrées, état, rendu si nécessaire, pause."""
    while app.running and not stop.is_set():
        display.poll_events(events)
        while True:
            try:
                event = events.get_nowait()
            except queue.Empty:
                break
            app.handle(event)
        app.update()
        if app.dirty:
            app.render(canvas)
            display.show(canvas)
            app.dirty = False
        tick()


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(prog="player", description="Lecteur de musique")
    parser.add_argument("--dev", action="store_true",
                        help="mode PC : fenêtre pygame, souris et touches 1, 2, 3")
    parser.add_argument("--config", type=Path, default=DEFAULT_CONFIG,
                        help="fichier de configuration (défaut : config.toml du dépôt)")
    return parser.parse_args(argv)


def show_splash(display, canvas) -> None:
    """Affiche « Démarrage… » le plus tôt possible, avant le scan de la bibliothèque (F13)."""
    from player.ui import theme

    canvas.fill(theme.BACKGROUND)
    label = theme.font("title").render("Démarrage…", True, theme.TEXT)
    canvas.blit(label, label.get_rect(center=canvas.get_rect().center))
    display.show(canvas)


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)
    setup_logging("INFO")
    config = load_config(args.config)
    setup_logging(config.log.level)

    import pygame

    from player.display import create_display

    width, height = config.display.width, config.display.height
    try:
        display = create_display(config, args.dev)
    except (OSError, ValueError) as exc:
        log.error("affichage indisponible : %s", exc)
        return 1

    canvas = pygame.Surface((width, height))
    show_splash(display, canvas)

    if not args.dev:
        os.environ.setdefault("SDL_AUDIODRIVER", "alsa")
    app = App(config)
    if args.dev:
        app.poweroff = app.simulate_poweroff
    app.on_shutdown(app.audio.close)
    finish_pending_deletions(config.paths.music, config.paths.inbox)
    app.library.scan()
    app.screens.refresh()
    app.on_shutdown(display.close)
    app.on_shutdown(display.clear)

    events: "queue.Queue[Event]" = queue.Queue()
    if not args.dev:
        reader = start_touch(config, events)
        if reader is not None:
            app.on_shutdown(reader.stop)
        gpio = start_buttons(config, events)
        if gpio is not None:
            app.on_shutdown(gpio.close)

    stop = threading.Event()
    for sig in (signal.SIGTERM, signal.SIGINT):
        signal.signal(sig, lambda *_: stop.set())

    clock = pygame.time.Clock()
    log.info("démarrage (%s)", "dev" if args.dev else config.display.framebuffer)
    try:
        run_loop(app, display, canvas, events, stop, lambda: clock.tick(FPS_MAX))
    finally:
        log.info("arrêt")
        app.shutdown()
    return 0
