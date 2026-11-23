"""Événements d'entrée communs (tactile, boutons, arrêt).

Les sources d'entrée les déposent dans une `queue.Queue` thread-safe que la
boucle principale vide à chaque tour.

Les boutons physiques produisent directement BUTTON_SHORT ou BUTTON_LONG
(champ `button` : "k1", "k2" ou "k3").

Les sources produisent des événements tactiles bruts (TOUCH_DOWN/MOVE/UP, en
pixels du canevas) ; `GestureRecognizer` en déduit TAP, DRAG et LONG_PRESS.
"""

from __future__ import annotations

from dataclasses import dataclass

TOUCH_DOWN = "touch_down"
TOUCH_MOVE = "touch_move"
TOUCH_UP = "touch_up"
TAP = "tap"
DRAG = "drag"
LONG_PRESS = "long_press"
BUTTON_SHORT = "button_short"
BUTTON_LONG = "button_long"
QUIT = "quit"


@dataclass(frozen=True)
class Event:
    kind: str
    x: int = 0          # coordonnées écran (pixels) pour les événements tactiles
    y: int = 0
    dy: int = 0         # déplacement vertical incrémental pour DRAG
    button: str = ""    # "k1", "k2" ou "k3" pour les événements bouton
