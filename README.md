# Lecteur de musique Raspberry Pi

> [!NOTE]
> Ce projet a été généré avec l'aide de l'IA, notamment GitHub Copilot.

Lecteur MP3 autonome pour Raspberry Pi 3A+ (Raspberry Pi OS Lite Trixie 32 bits),
avec un écran tactile SPI ILI9341 de 2,4" (240×320), un tactile XPT2046 et trois
boutons physiques K1, K2 et K3. L'interface est entièrement en français et conçue
pour un enfant.

## Aperçu

![Écran d'accueil du lecteur avec des playlists de démonstration](docs/screenshots/playlists.png)

![Écran de lecture d'un morceau avec progression et commandes](docs/screenshots/player.png)

## Fonctionnement

1. Une playlist est exportée au format CSV ou M3U.
2. Le fichier est copié par SFTP dans le dossier `inbox` du Pi.
3. Le service `musicconverter` détecte le fichier, télécharge les morceaux
   (`yt-dlp`) et les convertit en MP3 dans `music/<playlist>/`. L'écran affiche
   la progression.
4. Sur l'écran tactile, on choisit une playlist, puis un morceau ; la lecture se
   commande à l'écran ou avec les boutons K1 à K3.

Utilisez uniquement des contenus dont vous détenez les droits ou pour lesquels
vous disposez d'une autorisation de téléchargement. Le projet ne contourne pas
les restrictions d'accès.

## Architecture

```text
rpi_music_player/
├── player/       # application lecteur (service musicplayer) : affichage, tactile, boutons, audio
├── converter/    # service de conversion (service musicconverter)
│   └── playlist_to_mp3.py   # lecture des playlists et conversion des morceaux
├── deploy/       # unités systemd, règle polkit, script d'installation
├── specs/        # spécifications des fonctionnalités (F01 à F13)
├── tests/        # tests unitaires (sans matériel)
└── config.toml   # configuration par défaut
```

Deux processus indépendants, qui communiquent uniquement par fichiers (dossier
de musique et état JSON) :

- **musicplayer** (`python3 -m player`) : affichage, entrées et lecture audio.
- **musicconverter** (`python3 -m converter`) : surveillance de l'inbox et conversion.

Toute la configuration (chemins, écran, tactile, boutons, audio, journaux) est
dans `config.toml`.

## Prérequis

- Python 3.10 ou supérieur.
- Sur le Pi : écran SPI déjà configuré (`/dev/fb1`), utilisateur `pi`, accès réseau.
- Paquets installés par `deploy/install.sh` : `python3-pygame`, `python3-evdev`,
  `python3-gpiozero`, `python3-lgpio`, `python3-mutagen`, `python3-numpy`,
  `ffmpeg`, `fonts-dejavu-core`, `pipx`, `polkitd`, ainsi que `yt-dlp` (via pipx).

## Installation sur le Raspberry Pi

Copier le dépôt sur le Pi, puis :

```bash
sudo ./deploy/install.sh                      # ajouter --with-ytdlp-timer pour la mise à jour hebdomadaire de yt-dlp
sudo reboot
```

Le script est idempotent : il installe les paquets et `yt-dlp` (pipx), crée
`inbox`, `music` et le dossier d'état, ajoute `pi` aux groupes `video`, `input`,
`gpio` et `audio`, vérifie `/boot/firmware/config.txt` (`dtparam=audio=on`,
overlay de l'écran ; avertissement seulement), installe et active les services
`musicplayer` et `musicconverter`, ainsi qu'une règle polkit autorisant `pi` à
éteindre le Pi sans mot de passe. Les journaux se lisent avec :

```bash
journalctl -u musicplayer -u musicconverter -f
```

## Envoyer une playlist depuis Material Files

Ajouter un serveur SFTP : hôte = adresse du Pi, utilisateur `pi`, dossier
`/home/pi/inbox`. Copier le fichier CSV ou M3U dans ce dossier : la conversion
démarre seule et la playlist apparaît sur l'écran une fois les morceaux prêts.

## Service de conversion (`musicconverter`)

`python3 -m converter [--config config.toml]` surveille `paths.inbox`, convertit
chaque playlist CSV ou M3U stable en MP3 dans `paths.music/<playlist>/` et
synchronise la playlist (ajouts, suppressions, manifeste `.tracks.json`). Le
statut est écrit dans `state_dir/converter.json`. Les fichiers invalides sont
déplacés dans `inbox/errors/`, les fichiers traités dans `inbox/processed/`. Les
fonctions `read_tracks()` et
`download_track()` de `converter/playlist_to_mp3.py` sont réutilisées par le service.

## Calibration du tactile

```bash
sudo systemctl stop musicplayer
python3 -m player.input.calibrate
sudo systemctl start musicplayer
```

Reporter le bloc `[touch]` affiché dans `config.toml`, puis redémarrer le service.

## Boutons physiques

Les broches BCM de K1, K2 et K3 (`[buttons]`), le niveau actif (`active_low`) et la
durée d'appui long (`long_press_s`) se règlent dans `config.toml`.
Après modification : `sudo systemctl restart musicplayer`.

## Conversion manuelle d'une playlist (`playlist_to_mp3`)

Le module de conversion peut aussi s'utiliser seul, sur un poste de
développement, sans le service. Il nécessite `python3`, `yt-dlp`, `ffmpeg` et
`ffprobe` dans le `PATH` (Debian/Ubuntu : `sudo apt install python3 ffmpeg pipx`,
`pipx install yt-dlp`, `pipx ensurepath`). Il traite les exports CSV avec les
colonnes `MediaId` ou `YouTube Video ID`, ou les playlists M3U avec des URL
YouTube. Les titres et artistes servent à afficher la progression.

Depuis la racine du dépôt, vérifier la playlist sans accès réseau :

```bash
python3 -m converter.playlist_to_mp3 RMPlaylist_toto_20261112135413.csv --dry-run
```

Télécharger et convertir en MP3 à 192 kbit/s :

```bash
python3 -m converter.playlist_to_mp3 RMPlaylist_toto_20261112135413.csv
```

Choisir un dossier et un débit :

```bash
python3 -m converter.playlist_to_mp3 RMPlaylist_toto_20261112135413.csv -o musique --bitrate 320
```

Les fichiers sont placés par défaut dans un dossier portant le nom du fichier
sans extension (pour un CSV `RMPlaylist_MaPlayliste_99999999999999.csv`, le
dossier créé est `MaPlayliste`), avec le titre YouTube et l'artiste entre
crochets. Si l'artiste est absent, seul le titre est utilisé.
L'option `-o` permet de choisir un autre dossier. Les métadonnées disponibles
sont intégrées.
Un débit supérieur n'améliore pas la qualité de la source.

Le CSV doit être encodé en UTF-8 (avec ou sans BOM), séparé par des virgules.
Les titres contenant des virgules doivent être entre guillemets. Dans les M3U,
les URL YouTube suivent les lignes `#EXTINF` (titre au format `Artiste - Titre`).
Les identifiants invalides sont signalés avant tout téléchargement ; les doublons
sont traités une seule fois.

Relancer la même commande reprend les téléchargements : l'historique
`.downloaded.txt` dans le dossier cible évite de retraiter les morceaux terminés.
Conservez-le avec les MP3 ; si vous supprimez un MP3, son entrée d'historique
doit également être retirée pour le télécharger de nouveau. Changer le débit
ne reconvertit pas les morceaux déjà archivés.

Un échec sur un morceau est signalé, puis le script passe au suivant.
Le code de sortie est `1` en cas d'erreur, `0` sinon.
La simulation et les tests n'effectuent aucun téléchargement.

## Dépannage

- **Pas de son** : vérifier `dtparam=audio=on` dans `/boot/firmware/config.txt`,
  la sortie jack (`raspi-config` > Audio) et le volume (`alsamixer`).
- **Écran noir** : vérifier que `/dev/fb1` existe, que l'overlay de l'écran est
  actif et que `pi` est dans le groupe `video` (redémarrer après l'installation).
  Voir `journalctl -u musicplayer`.
- **Tactile décalé ou inversé** : refaire la calibration ci-dessus.
- **Une playlist n'apparaît pas** : consulter `inbox/errors/` et
  `journalctl -u musicconverter`. Mettre à jour `yt-dlp` avec
  `pipx upgrade yt-dlp` si YouTube a changé. Selon la version de `yt-dlp`, des
  composants supplémentaires peuvent être nécessaires : suivre ses messages de
  diagnostic.

## Tests

Les tests tournent sur PC, sans matériel ni accès réseau :

```bash
python3 -B -m unittest -v
```

## Spécifications

Le détail de chaque fonctionnalité (F01 à F13) est dans [docs/specs/](docs/specs/README.md).
