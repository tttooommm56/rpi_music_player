#!/usr/bin/env python3
"""Télécharge en MP3 les entrées YouTube d'une playlist CSV."""

import argparse
import csv
from dataclasses import dataclass
from pathlib import Path
import re
import shutil
import subprocess
import sys


@dataclass(frozen=True)
class Track:
    media_id: str
    title: str
    artists: str

    @property
    def url(self) -> str:
        return f"https://www.youtube.com/watch?v={self.media_id}"


def read_tracks(path: Path) -> list[Track]:
    tracks = []
    seen = set()
    with path.open(encoding="utf-8-sig", newline="") as stream:
        reader = csv.DictReader(stream, strict=True)
        if not reader.fieldnames or "MediaId" not in reader.fieldnames:
            raise ValueError("Le CSV doit contenir une colonne MediaId.")
        for row in reader:
            media_id = (row.get("MediaId") or "").strip()
            if not re.fullmatch(r"[A-Za-z0-9_-]{11}", media_id):
                raise ValueError(
                    f"Ligne {reader.line_num} : MediaId YouTube invalide "
                    f"({media_id!r})."
                )
            if media_id not in seen:
                tracks.append(
                    Track(
                        media_id,
                        (row.get("Title") or "").strip() or media_id,
                        (row.get("Artists") or "").strip(),
                    )
                )
                seen.add(media_id)
    if not tracks:
        raise ValueError("Le CSV ne contient aucun morceau.")
    return tracks


def filename_template_value(value: str) -> str:
    value = re.sub(r'[<>:"/\\|?*\x00-\x1f]', "_", value).strip(" .")
    return value.replace("%", "%%")


def default_output_dir(csv_file: Path) -> Path:
    match = re.fullmatch(r"RMPlaylist_(.+)_\d{14}", csv_file.stem)
    return Path(match.group(1) if match else csv_file.stem)


def run_ytdlp(
    track: Track,
    output_dir: Path,
    bitrate: str = "192",
    overwrite: bool = False,
    capture: bool = True,
) -> tuple[bool, Path | None]:
    """Lance yt-dlp pour un morceau. Retourne (succès, chemin du MP3 créé).

    Un succès sans chemin signifie que le morceau figurait déjà dans l'archive.
    Lève OSError si yt-dlp ne peut pas être lancé.
    """
    artist_suffix = (
        f" [{filename_template_value(track.artists)}]" if track.artists else ""
    )
    command = [
        "yt-dlp",
        "--ignore-config",
        "--no-playlist",
        "--format", "bestaudio/best",
        "--extract-audio",
        "--audio-format", "mp3",
        "--audio-quality", f"{bitrate}K",
        "--embed-metadata",
        "--force-overwrites" if overwrite else "--no-overwrites",
        "--download-archive", str(output_dir / ".downloaded.txt"),
        "--output", str(output_dir / f"%(title)s{artist_suffix}.%(ext)s"),
    ]
    if capture:
        command += ["--print", "after_move:filepath", "--no-simulate"]
    command += ["--", track.url]
    result = subprocess.run(
        command, check=False, text=True, stdout=subprocess.PIPE if capture else None
    )
    path = None
    if capture and result.returncode == 0:
        lines = [line.strip() for line in (result.stdout or "").splitlines() if line.strip()]
        if lines and Path(lines[-1]).is_file():
            path = Path(lines[-1])
    return result.returncode == 0, path


def download_track(
    track: Track, output_dir: Path, bitrate: str = "192", overwrite: bool = False
) -> Path | None:
    """Télécharge un morceau en MP3 et retourne son chemin, ou None en cas d'échec."""
    try:
        succeeded, path = run_ytdlp(track, output_dir, bitrate, overwrite)
    except OSError:
        return None
    return path if succeeded else None


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("csv_file", type=Path, help="Playlist CSV avec colonne MediaId")
    parser.add_argument(
        "-o", "--output", type=Path,
        help="Dossier cible (par défaut : nom du CSV sans extension)",
    )
    parser.add_argument(
        "--bitrate", choices=("128", "192", "256", "320"), default="192",
        help="Débit MP3 en kbit/s (192 par défaut)",
    )
    parser.add_argument(
        "--dry-run", action="store_true",
        help="Afficher les morceaux sans téléchargement ni création de fichiers",
    )
    args = parser.parse_args(argv)
    if args.output is None:
        args.output = default_output_dir(args.csv_file)
    try:
        tracks = read_tracks(args.csv_file)
    except (OSError, UnicodeError, csv.Error, ValueError) as error:
        print(f"Erreur de lecture : {error}", file=sys.stderr)
        return 1

    if not args.dry_run:
        for tool in ("yt-dlp", "ffmpeg", "ffprobe"):
            if shutil.which(tool) is None:
                print(f"Outil manquant : {tool}. Voir le README.", file=sys.stderr)
                return 1
        try:
            args.output.mkdir(parents=True, exist_ok=True)
        except OSError as error:
            print(f"Impossible de créer le dossier cible : {error}", file=sys.stderr)
            return 1

    failures = 0
    for index, track in enumerate(tracks, start=1):
        label = f"{track.artists} - {track.title}" if track.artists else track.title
        print(f"[{index}/{len(tracks)}] {label}\n{track.url}", flush=True)
        if args.dry_run:
            continue
        try:
            succeeded, _ = run_ytdlp(track, args.output, args.bitrate, capture=False)
        except OSError as error:
            print(f"Impossible de lancer yt-dlp : {error}", file=sys.stderr)
            return 1
        if not succeeded:
            failures += 1
            print(f"Échec : {label}", file=sys.stderr)

    if args.dry_run:
        print(f"Simulation : {len(tracks)} morceau(x), aucun fichier téléchargé.")
    else:
        print(f"Traitement terminé : {len(tracks)} morceau(x), {failures} échec(s).")
    return 1 if failures else 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except KeyboardInterrupt:
        print("\nInterrompu. Relancez la commande pour reprendre.", file=sys.stderr)
        sys.exit(130)
