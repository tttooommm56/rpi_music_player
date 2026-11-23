"""Boutons physiques K1, K2, K3 via GPIO (gpiozero + lgpio).

Les callbacks gpiozero s'exécutent dans un thread : ils déposent seulement un
événement BUTTON_SHORT ou BUTTON_LONG dans la file de la boucle principale.
"""

from __future__ import annotations

import logging
import queue
import threading

from player.config import Config
from player.input import BUTTON_LONG, BUTTON_SHORT, Event

log = logging.getLogger(__name__)


class PressClassifier:
    """Distingue appui court et appui long ; indépendant du matériel.

    `held` (appui maintenu au-delà du seuil) émet l'appui long tout de suite ;
    le relâchement qui suit n'émet rien. Sans `held`, le relâchement émet
    l'appui court. Un rebond (second `pressed` sans relâchement) est ignoré.
    """

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._down: dict[str, bool] = {}   # nom -> True si l'appui long a déjà été émis

    def pressed(self, name: str) -> list[Event]:
        with self._lock:
            self._down.setdefault(name, False)
        return []

    def held(self, name: str) -> list[Event]:
        with self._lock:
            if name not in self._down or self._down[name]:
                return []
            self._down[name] = True
        return [Event(BUTTON_LONG, button=name)]

    def released(self, name: str) -> list[Event]:
        with self._lock:
            was_long = self._down.pop(name, None)
        if was_long is False:
            return [Event(BUTTON_SHORT, button=name)]
        return []


class GpioButtons:
    """Détient les `gpiozero.Button` ; `close()` libère les lignes GPIO."""

    def __init__(self, buttons: list) -> None:
        self._buttons = buttons

    def close(self) -> None:
        for button in self._buttons:
            try:
                button.close()
            except Exception:
                log.exception("boutons : fermeture")
        self._buttons = []


def start_buttons(config: Config, events: "queue.Queue[Event]") -> GpioButtons | None:
    """Démarre l'écoute des boutons ; renvoie None si le GPIO est indisponible."""
    try:
        from gpiozero import Button, Device

        try:
            from gpiozero.pins.lgpio import LGPIOFactory

            Device.pin_factory = LGPIOFactory()
        except ImportError:
            log.info("boutons : lgpio absent, fabrique gpiozero par défaut")
    except ImportError:
        log.warning("boutons : python3-gpiozero n'est pas installé, boutons désactivés")
        return None
    except Exception as exc:
        log.warning("boutons : GPIO indisponible (%s)", exc)
        return None

    cfg = config.buttons
    classifier = PressClassifier()
    created: list = []
    try:
        for name, pin in (("k1", cfg.k1), ("k2", cfg.k2), ("k3", cfg.k3)):
            button = Button(
                pin,
                pull_up=cfg.active_low,
                bounce_time=0.05,
                hold_time=cfg.long_press_s,
            )
            button.when_pressed = lambda n=name: _put(events, classifier.pressed(n))
            button.when_held = lambda n=name: _put(events, classifier.held(n))
            button.when_released = lambda n=name: _put(events, classifier.released(n))
            created.append(button)
    except Exception as exc:
        log.warning("boutons : GPIO indisponible (%s)", exc)
        GpioButtons(created).close()
        return None
    log.info("boutons : K1=%d K2=%d K3=%d", cfg.k1, cfg.k2, cfg.k3)
    return GpioButtons(created)


def _put(events: "queue.Queue[Event]", produced: list[Event]) -> None:
    for event in produced:
        events.put(event)
