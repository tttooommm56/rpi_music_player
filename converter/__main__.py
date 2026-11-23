"""Point d'entrée du service musicconverter : `python -m converter`."""

from __future__ import annotations

import argparse
import logging
import signal
from pathlib import Path

from converter.service import Converter
from player.config import load_config, setup_logging

DEFAULT_CONFIG = Path(__file__).resolve().parent.parent / "config.toml"


def _interrupt(*_) -> None:
    # KeyboardInterrupt fait aussi arrêter yt-dlp en cours de téléchargement.
    raise KeyboardInterrupt


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(prog="converter", description="Service de conversion de playlists")
    parser.add_argument("--config", type=Path, default=DEFAULT_CONFIG,
                        help="fichier de configuration (défaut : config.toml du dépôt)")
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)
    setup_logging("INFO")
    config = load_config(args.config)
    setup_logging(config.log.level)

    for sig in (signal.SIGTERM, signal.SIGINT):
        signal.signal(sig, _interrupt)
    paths = config.paths
    Path(paths.inbox).mkdir(parents=True, exist_ok=True)
    Path(paths.music).mkdir(parents=True, exist_ok=True)
    Converter(paths.inbox, paths.music, paths.state_dir).run()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
