"""Moteur de lecture audio : file de lecture et commandes, sans interface (F06)."""

from __future__ import annotations

import json
import logging
import os
from pathlib import Path
from typing import Callable, Iterable, Protocol

from player.library import Track

log = logging.getLogger(__name__)

STOPPED = "stopped"
PLAYING = "playing"
PAUSED = "paused"

RESTART_THRESHOLD_S = 3.0
STATE_NAME = "player.json"

SAMPLE_RATE = 44100
BUFFER_SAMPLES = 4096


class Backend(Protocol):
    """Opérations nécessaires au moteur ; `PygameBackend` les fournit via pygame.mixer.music."""

    def load(self, path: Path) -> None: ...
    def play(self) -> None: ...
    def pause(self) -> None: ...
    def unpause(self) -> None: ...
    def stop(self) -> None: ...
    def set_volume(self, volume: float) -> None: ...
    def get_pos_ms(self) -> int: ...
    def get_busy(self) -> bool: ...
    def close(self) -> None: ...


class PygameBackend:
    """Initialise le mixer à la première utilisation (aucun accès audio à la création)."""

    def __init__(self) -> None:
        self._music = None
        self._initialized = False

    def _ensure(self):
        if self._music is None:
            import pygame

            if not pygame.mixer.get_init():
                pygame.mixer.pre_init(SAMPLE_RATE, -16, 2, BUFFER_SAMPLES)
                pygame.mixer.init()
            self._music = pygame.mixer.music
            self._initialized = True
        return self._music

    def load(self, path: Path) -> None:
        self._ensure().load(str(path))

    def play(self) -> None:
        self._ensure().play()

    def pause(self) -> None:
        self._ensure().pause()

    def unpause(self) -> None:
        self._ensure().unpause()

    def stop(self) -> None:
        if self._initialized:
            self._music.stop()

    def set_volume(self, volume: float) -> None:
        self._ensure().set_volume(volume)

    def get_pos_ms(self) -> int:
        return max(self._music.get_pos(), 0) if self._initialized else 0

    def get_busy(self) -> bool:
        return bool(self._music.get_busy()) if self._initialized else False

    def close(self) -> None:
        if self._initialized:
            import pygame

            try:
                self._music.stop()
                self._music.unload()
            except Exception:
                log.exception("audio: arrêt du mixer")
            pygame.mixer.quit()
            self._music = None
            self._initialized = False


class AudioPlayer:
    def __init__(
        self,
        state_dir: str | Path,
        default_volume: int = 60,
        volume_step: int = 10,
        backend: Backend | None = None,
    ) -> None:
        self.backend: Backend = backend if backend is not None else PygameBackend()
        self.state_path = Path(state_dir) / STATE_NAME
        self.volume_step = volume_step
        self.on_change: Callable[[], None] | None = None
        self.queue: list[Track] = []
        self.index = 0
        self.state = STOPPED
        self.finished = False  # True quand la file s'est terminée d'elle-même
        self._paused_pos = 0.0
        state = self._read_state()
        self.volume = self._valid_volume(state.get("volume"), default_volume)
        last = state.get("last_playlist")
        self.last_playlist: str | None = last if isinstance(last, str) and last else None

    # --- lecture seule pour l'interface ---

    @property
    def current_track(self) -> Track | None:
        return self.queue[self.index] if 0 <= self.index < len(self.queue) else None

    @property
    def duration_s(self) -> float:
        track = self.current_track
        return track.duration if track else 0.0

    @property
    def position_s(self) -> float:
        if self.state == PAUSED:
            return self._paused_pos
        if self.state != PLAYING:
            return 0.0
        return self._clamp_position(self.backend.get_pos_ms() / 1000)

    # --- commandes ---

    def load_queue(self, tracks: Iterable[Track], start_index: int = 0) -> None:
        self.queue = list(tracks)
        self.index = start_index if 0 <= start_index < len(self.queue) else 0
        self._start(1)

    def stop(self) -> None:
        """Arrête la lecture et vide la file."""
        self.queue = []
        self._stop_at_start()

    def remember_playlist(self, name: str | None) -> None:
        """Mémorise la dernière playlist lancée (utilisée par K1, F08)."""
        if name and name != self.last_playlist:
            self.last_playlist = name
            self._save_state()

    def save(self) -> None:
        """Écrit `player.json` (volume, dernière playlist), par ex. avant l'extinction."""
        self._save_state()

    def play_pause(self) -> None:
        if self.state == PLAYING:
            self._paused_pos = self.position_s
            self._safe(self.backend.pause)
            self.state = PAUSED
            self._notify()
        elif self.state == PAUSED:
            self._safe(self.backend.unpause)
            self.state = PLAYING
            self._notify()
        elif self.queue:
            self._start(1)

    def next(self) -> None:
        if not self.queue:
            return
        self.index += 1
        if self.index >= len(self.queue):
            self._stop_at_start(finished=True)
            return
        self._start(1)

    def previous(self) -> None:
        if not self.queue:
            return
        if self.position_s <= RESTART_THRESHOLD_S and self.index > 0:
            self.index -= 1
        self._start(-1)

    def volume_up(self) -> None:
        self._set_volume(self.volume + self.volume_step)

    def volume_down(self) -> None:
        self._set_volume(self.volume - self.volume_step)

    def update(self) -> None:
        """À appeler à chaque tour de boucle : détecte la fin du morceau."""
        if self.state == PLAYING and not self.backend.get_busy():
            self.next()

    def sync(self, available: set[Path]) -> None:
        """Retire de la file les morceaux qui n'existent plus (synchronisation, suppression)."""
        if all(t.path in available for t in self.queue):
            return
        current_removed = self.current_track is not None and self.current_track.path not in available
        before = sum(1 for t in self.queue[: self.index] if t.path not in available)
        self.queue = [t for t in self.queue if t.path in available]
        self.index -= before
        if not current_removed:
            self._notify()
        elif self.state == STOPPED:
            if self.index >= len(self.queue):
                self.index = 0
            self._notify()
        else:
            self._start(1)

    def close(self) -> None:
        self.state = STOPPED
        try:
            self.backend.close()
        except Exception:
            log.exception("audio: erreur à la fermeture")

    # --- interne ---

    def _start(self, step: int) -> None:
        """Lance `self.index` ; un morceau illisible est ignoré en avançant dans le sens `step`."""
        tried = 0
        while 0 <= self.index < len(self.queue) and tried < len(self.queue):
            track = self.queue[self.index]
            try:
                self.backend.load(track.path)
                self.backend.set_volume(self.volume / 100)
                self.backend.play()
            except Exception as exc:
                log.warning("audio: morceau ignoré %s (%s)", track.path, exc)
                tried += 1
                self.index += step
                continue
            self._paused_pos = 0.0
            self.state = PLAYING
            self.finished = False
            self._notify()
            return
        self._stop_at_start()

    def _stop_at_start(self, finished: bool = False) -> None:
        self._safe(self.backend.stop)
        self.state = STOPPED
        self.finished = finished
        self.index = 0
        self._paused_pos = 0.0
        self._notify()

    def _set_volume(self, value: int) -> None:
        value = max(0, min(100, value))
        if value == self.volume:
            return
        self.volume = value
        self._safe(lambda: self.backend.set_volume(value / 100))
        self._save_state()
        self._notify()

    def _clamp_position(self, seconds: float) -> float:
        duration = self.duration_s
        return min(seconds, duration) if duration > 0 else seconds

    def _safe(self, action: Callable[[], None]) -> None:
        try:
            action()
        except Exception as exc:
            log.warning("audio: commande impossible (%s)", exc)

    def _notify(self) -> None:
        if self.on_change is not None:
            try:
                self.on_change()
            except Exception:
                log.exception("audio: erreur dans on_change")

    def _read_state(self) -> dict:
        try:
            with self.state_path.open(encoding="utf-8") as fh:
                data = json.load(fh)
        except (OSError, ValueError):
            return {}
        return data if isinstance(data, dict) else {}

    @staticmethod
    def _valid_volume(value, default: int) -> int:
        if isinstance(value, int) and not isinstance(value, bool) and 0 <= value <= 100:
            return value
        return default

    def _save_state(self) -> None:
        tmp = self.state_path.with_name(self.state_path.name + ".tmp")
        data = {"volume": self.volume}
        if self.last_playlist:
            data["last_playlist"] = self.last_playlist
        try:
            self.state_path.parent.mkdir(parents=True, exist_ok=True)
            tmp.write_text(json.dumps(data), encoding="utf-8")
            os.replace(tmp, self.state_path)
        except OSError as exc:
            log.warning("audio: état non enregistré (%s)", exc)
