# Lecteur de musique Raspberry Pi – Spécifications

Lecteur MP3 autonome pour un enfant de 8 ans, sur Raspberry Pi 3A+
(Raspberry Pi OS Lite Trixie 32 bits), avec un écran tactile SPI ILI9341 de 2,4"
(240×320, portrait), un tactile résistif XPT2046 et trois boutons physiques
K1, K2 et K3.

## Parcours utilisateur

1. Sur son téléphone Android, l'enfant exporte une playlist depuis RiPlay (CSV).
2. Il copie le CSV par SFTP (Material Files) dans `/home/pi/inbox`.
3. Le Pi détecte le fichier, télécharge et convertit les morceaux en MP3 dans
   `/home/pi/music/<playlist>/`. L'écran affiche la progression.
4. Sur l'écran tactile, l'enfant choisit une playlist, puis un morceau, et écoute
   avec les commandes de base sur l'écran ou les boutons K1 à K3.

## Contraintes transverses

| Sujet | Décision |
|---|---|
| Langue | Interface entièrement en français, textes courts |
| Ergonomie | Sobre, compréhensible par un enfant de 8 ans, zones tactiles ≥ 48×48 px, 3 à 5 éléments visibles par écran au maximum |
| Affichage | Pygame sur une surface mémoire, copiée dans `/dev/fb1`. Pas de X11, Wayland ni bureau |
| Entrées | Tactile via `/dev/input/eventX` (evdev), boutons via GPIO |
| Audio | Prise jack 3,5 mm (ALSA) |
| Utilisateur Linux | `pi` |
| Dossiers | Dépôt : `/home/pi/inbox`, musique : `/home/pi/music` |
| Ressources | Pi 3A+ : 512 Mo de RAM, 4 cœurs. Le rendu n'a lieu que lors d'un changement d'état ; la conversion tourne en priorité basse |
| Langage | Python 3 (version de Trixie), paquets Debian de préférence |

## Architecture cible

```text
rpi_music_player/
├── player/                   # application lecteur (service musicplayer)
│   ├── main.py
│   ├── config.py
│   ├── display/              # framebuffer
│   ├── input/                # tactile + boutons
│   ├── library.py
│   ├── audio.py
│   └── ui/                   # écrans et widgets
├── converter/                # service de conversion (service musicconverter)
│   └── playlist_to_mp3.py    # script existant (adapté en F09)
├── deploy/                   # unités systemd, script d'installation
├── config.toml               # configuration par défaut
└── tests/
```

Deux processus indépendants :

- **musicplayer** : affichage, entrées et lecture audio.
- **musicconverter** : surveillance de l'inbox et conversion.

Ils communiquent uniquement par fichiers : le dossier musique et un fichier
d'état JSON (voir F09/F10).

## Features (ordre d'implémentation)

| # | Feature | Dépend de |
|---|---|---|
| F01 | [Socle projet et configuration](F01-socle-projet.md) | – |
| F02 | [Rendu sur le framebuffer SPI](F02-rendu-framebuffer.md) | F01 |
| F03 | [Saisie tactile](F03-saisie-tactile.md) | F01, F02 |
| F04 | [Bibliothèque musicale](F04-bibliotheque-musicale.md) | F01 |
| F05 | [Interface : navigation playlists et morceaux](F05-navigation.md) | F02, F03, F04 |
| F06 | [Moteur de lecture audio](F06-moteur-audio.md) | F01, F04 |
| F07 | [Écran de lecture et commandes](F07-ecran-lecture.md) | F05, F06 |
| F08 | [Boutons physiques K1, K2, K3](F08-boutons-physiques.md) | F06, F07 |
| F09 | [Surveillance de l'inbox, conversion et synchronisation](F09-conversion-inbox.md) | F01 |
| F10 | [Affichage de la progression de conversion](F10-progression-conversion.md) | F05, F09 |
| F11 | [Suppression d'une playlist depuis l'écran](F11-suppression-playlist.md) | F05, F09 |
| F12 | [Extinction propre](F12-extinction.md) | F05, F08 |
| F13 | [Déploiement et démarrage automatique](F13-deploiement.md) | toutes |

Chaque feature doit être testable seule. Les tests unitaires tournent sur PC sans
matériel grâce aux abstractions définies en F01 à F03.

## Points à confirmer

- Géométrie réelle de `/dev/fb1` (240×320 ou 320×240) et profondeur (16 bits
  attendus). La valeur est détectée automatiquement (F02).
- Calibration du tactile (axes inversés ou permutés). Un outil de calibration est
  prévu (F03).
