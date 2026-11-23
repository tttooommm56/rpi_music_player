"""Chargement de la configuration (config.toml) avec valeurs par défaut."""

from __future__ import annotations

import logging
import tomllib
from dataclasses import dataclass, field, fields
from pathlib import Path
from typing import Any

log = logging.getLogger(__name__)

LOG_LEVELS = ("DEBUG", "INFO", "WARNING", "ERROR", "CRITICAL")


@dataclass
class Paths:
    inbox: str = "/home/pi/inbox"
    music: str = "/home/pi/music"
    state_dir: str = "/home/pi/.local/state/musicplayer"


@dataclass
class Display:
    framebuffer: str = "/dev/fb1"
    width: int = 240
    height: int = 320
    rotation: int = 0


@dataclass
class Touch:
    device: str = "auto"
    swap_xy: bool = False
    invert_x: bool = False
    invert_y: bool = False
    calibration: list[int] = field(default_factory=lambda: [0, 4095, 0, 4095])
    min_pressure: int = 0     # 0 = pas de filtrage ; ignore les contacts plus faibles


@dataclass
class Buttons:
    k1: int = 18
    k2: int = 23
    k3: int = 24
    active_low: bool = True
    long_press_s: float = 2.0


@dataclass
class Audio:
    default_volume: int = 60
    volume_step: int = 10


@dataclass
class Log:
    level: str = "INFO"


@dataclass
class Config:
    paths: Paths = field(default_factory=Paths)
    display: Display = field(default_factory=Display)
    touch: Touch = field(default_factory=Touch)
    buttons: Buttons = field(default_factory=Buttons)
    audio: Audio = field(default_factory=Audio)
    log: Log = field(default_factory=Log)


def _is_int(value: Any) -> bool:
    return isinstance(value, int) and not isinstance(value, bool)


def _valid(section: str, key: str, value: Any, default: Any) -> bool:
    """Indique si `value` est acceptable pour la clé `section.key`."""
    if isinstance(default, bool):
        return isinstance(value, bool)
    if isinstance(default, int):
        if not _is_int(value):
            return False
        if key == "rotation":
            return value in (0, 90, 180, 270)
        if key in ("width", "height", "volume_step"):
            return value > 0
        if key == "default_volume":
            return 0 <= value <= 100
        if section == "buttons" or key == "min_pressure":
            return value >= 0
        return True
    if isinstance(default, float):
        return isinstance(value, (int, float)) and not isinstance(value, bool) and value > 0
    if isinstance(default, list):
        return (
            isinstance(value, list)
            and len(value) == 4
            and all(_is_int(v) for v in value)
            and value[0] < value[1]
            and value[2] < value[3]
        )
    if key == "level":
        return isinstance(value, str) and value.upper() in LOG_LEVELS
    return isinstance(value, str) and value != ""


def _apply_section(section_obj: Any, name: str, data: Any) -> None:
    if not isinstance(data, dict):
        log.warning("config: la section [%s] est invalide, valeurs par défaut", name)
        return
    known = {f.name for f in fields(section_obj)}
    for key, value in data.items():
        if key not in known:
            log.warning("config: clé inconnue ignorée : %s.%s", name, key)
            continue
        default = getattr(section_obj, key)
        if not _valid(name, key, value, default):
            log.warning(
                "config: valeur invalide pour %s.%s (%r), défaut conservé : %r",
                name, key, value, default,
            )
            continue
        if key == "level":
            value = value.upper()
        elif isinstance(default, float):
            value = float(value)
        setattr(section_obj, key, value)


def from_dict(data: dict[str, Any]) -> Config:
    """Construit une configuration à partir d'un dictionnaire (TOML déjà lu)."""
    cfg = Config()
    known = {f.name for f in fields(cfg)}
    for name, section in data.items():
        if name not in known:
            log.warning("config: section inconnue ignorée : [%s]", name)
            continue
        _apply_section(getattr(cfg, name), name, section)
    return cfg


def load_config(path: str | Path | None) -> Config:
    """Lit `path`. Un fichier absent donne la configuration par défaut."""
    if path is None:
        return Config()
    path = Path(path)
    try:
        with path.open("rb") as fh:
            data = tomllib.load(fh)
    except FileNotFoundError:
        log.info("config: %s absent, valeurs par défaut", path)
        return Config()
    except (tomllib.TOMLDecodeError, OSError) as exc:
        log.warning("config: lecture de %s impossible (%s), valeurs par défaut", path, exc)
        return Config()
    return from_dict(data)


def setup_logging(level: str = "INFO") -> None:
    """Journalisation vers stderr (donc journald sous systemd)."""
    logging.basicConfig(
        level=getattr(logging, level.upper(), logging.INFO),
        format="%(levelname)s %(name)s: %(message)s",
        force=True,
    )
