"""Lecture du tactile XPT2046/ADS7846 via evdev.

Un thread dédié lit le périphérique et dépose des événements TOUCH_DOWN,
TOUCH_MOVE et TOUCH_UP dans la file de la boucle principale.
"""

from __future__ import annotations

import logging
import queue
import select
import threading
from dataclasses import dataclass
from pathlib import Path

from player.config import Config, Touch
from player.input import TOUCH_DOWN, TOUCH_MOVE, TOUCH_UP, Event

log = logging.getLogger(__name__)

DEVICE_NAMES = ("ADS7846", "XPT2046")

# Codes evdev (linux/input-event-codes.h), pour ne pas importer evdev dans la logique pure.
EV_SYN, EV_KEY, EV_ABS = 0, 1, 3
SYN_REPORT = 0
BTN_TOUCH = 0x14A
ABS_X, ABS_Y, ABS_PRESSURE = 0x00, 0x01, 0x18


class TouchTransform:
    """Coordonnées brutes -> pixels du canevas.

    Ordre : `swap_xy` sur les valeurs brutes, normalisation avec `calibration`
    (x_min, x_max, y_min, y_max exprimés après l'échange), inversions, mise à
    l'échelle puis limitation au canevas.
    """

    def __init__(self, touch: Touch, width: int, height: int) -> None:
        self.swap_xy = touch.swap_xy
        self.invert_x = touch.invert_x
        self.invert_y = touch.invert_y
        self.x_min, self.x_max, self.y_min, self.y_max = touch.calibration
        self.width = width
        self.height = height

    def apply(self, raw_x: int, raw_y: int) -> tuple[int, int]:
        if self.swap_xy:
            raw_x, raw_y = raw_y, raw_x
        fx = (raw_x - self.x_min) / (self.x_max - self.x_min)
        fy = (raw_y - self.y_min) / (self.y_max - self.y_min)
        fx = min(max(fx, 0.0), 1.0)
        fy = min(max(fy, 0.0), 1.0)
        if self.invert_x:
            fx = 1.0 - fx
        if self.invert_y:
            fy = 1.0 - fy
        return round(fx * (self.width - 1)), round(fy * (self.height - 1))


def find_device(configured: str = "auto") -> str | None:
    """Chemin du périphérique tactile, ou None s'il est introuvable."""
    if configured != "auto":
        return configured if Path(configured).exists() else None
    from evdev import InputDevice, list_devices

    for path in sorted(list_devices()):
        try:
            dev = InputDevice(path)
        except OSError:
            continue
        name = dev.name
        dev.close()
        if any(tag in name for tag in DEVICE_NAMES):
            return path
    return None


@dataclass
class _State:
    x: int | None = None
    y: int | None = None
    pressure: int | None = None
    btn_touch: bool | None = None
    down: bool = False
    last_pos: tuple[int, int] | None = None


class TouchState:
    """Traduit le flux evdev (type, code, valeur) en événements tactiles.

    Séparé du thread de lecture pour pouvoir être testé sans matériel. Avec
    `transform=None`, les coordonnées brutes sont émises telles quelles
    (outil de calibration).
    """

    def __init__(self, transform: TouchTransform | None, min_pressure: int = 0) -> None:
        self._transform = transform
        self._min_pressure = min_pressure
        self._s = _State()

    def feed(self, ev_type: int, code: int, value: int) -> list[Event]:
        s = self._s
        if ev_type == EV_ABS:
            if code == ABS_X:
                s.x = value
            elif code == ABS_Y:
                s.y = value
            elif code == ABS_PRESSURE:
                s.pressure = value
        elif ev_type == EV_KEY and code == BTN_TOUCH:
            s.btn_touch = bool(value)
        elif ev_type == EV_SYN and code == SYN_REPORT:
            return self._sync()
        return []

    def _contact(self) -> bool:
        s = self._s
        if s.btn_touch is not None:
            down = s.btn_touch
        elif s.pressure is not None:
            down = s.pressure > 0
        else:
            down = False
        if down and s.pressure is not None and s.pressure < self._min_pressure:
            return False
        return down

    def _position(self) -> tuple[int, int] | None:
        s = self._s
        if s.x is None or s.y is None:
            return None
        if self._transform is None:
            return s.x, s.y
        return self._transform.apply(s.x, s.y)

    def _sync(self) -> list[Event]:
        s = self._s
        contact = self._contact()
        if contact and not s.down:
            pos = self._position()
            if pos is None:
                return []
            s.down, s.last_pos = True, pos
            return [Event(TOUCH_DOWN, *pos)]
        if contact and s.down:
            pos = self._position()
            if pos is None or pos == s.last_pos:
                return []
            s.last_pos = pos
            return [Event(TOUCH_MOVE, *pos)]
        if not contact and s.down:
            s.down = False
            pos = s.last_pos or (0, 0)
            return [Event(TOUCH_UP, *pos)]
        return []


class TouchReader(threading.Thread):
    """Thread de lecture du périphérique tactile."""

    def __init__(
        self,
        path: str,
        state: TouchState,
        events: "queue.Queue[Event]",
    ) -> None:
        super().__init__(name="touch-reader", daemon=True)
        self._path = path
        self._state = state
        self._events = events
        self._stop_flag = threading.Event()

    def run(self) -> None:
        from evdev import InputDevice

        try:
            dev = InputDevice(self._path)
        except OSError as exc:
            log.error("tactile : ouverture de %s impossible : %s", self._path, exc)
            return
        log.info("tactile : %s (%s)", self._path, dev.name)
        try:
            while not self._stop_flag.is_set():
                ready, _, _ = select.select([dev.fd], [], [], 0.2)
                if not ready:
                    continue
                for ev in dev.read():
                    for out in self._state.feed(ev.type, ev.code, ev.value):
                        self._events.put(out)
        except OSError as exc:
            log.error("tactile : lecture interrompue : %s", exc)
        finally:
            dev.close()

    def stop(self) -> None:
        self._stop_flag.set()
        if self.is_alive():
            self.join(timeout=1.0)


def start_touch(config: Config, events: "queue.Queue[Event]", raw: bool = False) -> TouchReader | None:
    """Démarre la lecture du tactile ; renvoie None si le périphérique manque."""
    try:
        path = find_device(config.touch.device)
    except ImportError:
        log.warning("tactile : python3-evdev n'est pas installé, tactile désactivé")
        return None
    if path is None:
        log.warning("tactile : périphérique introuvable (%s)", config.touch.device)
        return None
    transform = None if raw else TouchTransform(config.touch, config.display.width, config.display.height)
    reader = TouchReader(path, TouchState(transform, config.touch.min_pressure), events)
    reader.start()
    return reader
