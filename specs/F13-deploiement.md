# F13 – Déploiement et démarrage automatique

## Objectif

Installer et lancer automatiquement le lecteur et le convertisseur au démarrage
du Pi, sans intervention.

## Script `deploy/install.sh`

Script idempotent, exécuté une fois en tant que `pi` avec `sudo` :

1. `apt install` : `python3-pygame python3-evdev python3-gpiozero python3-lgpio
   python3-mutagen python3-numpy ffmpeg fonts-dejavu-core pipx`.
2. `pipx install yt-dlp` pour l'utilisateur `pi`, si `yt-dlp` est absent.
3. Création de `/home/pi/inbox`, `/home/pi/music` et du dossier d'état.
   Propriétaire : `pi`.
4. Ajout de `pi` aux groupes `video` (framebuffer), `input` (tactile), `gpio` et
   `audio`.
5. Vérification de `/boot/firmware/config.txt` : `dtparam=audio=on` et overlay de
   l'écran présent. Le script avertit sans modifier l'overlay existant.
6. Installation des unités systemd et `systemctl enable --now`.
7. Autorisation de `systemctl poweroff` pour `pi` sans mot de passe (règle polkit
   `org.freedesktop.login1.power-off`), nécessaire pour F12.
8. Mode SFTP : `openssh-server` est déjà présent sur OS Lite. Le script vérifie
   que le service `ssh` est actif.

## Unités systemd

- `musicplayer.service`
  - `User=pi`, `ExecStart=/usr/bin/python3 -m player`,
    `WorkingDirectory=<dossier projet>` ;
  - `Environment=SDL_VIDEODRIVER=dummy SDL_AUDIODRIVER=alsa` ;
  - `Restart=on-failure`, `RestartSec=3` ;
  - `After=sound.target`.
- `musicconverter.service`
  - `User=pi`, `Nice=10`, `IOSchedulingClass=idle` ;
  - `ExecStart=/usr/bin/python3 -m converter` ;
  - `Environment=PATH=/home/pi/.local/bin:/usr/bin:/bin` (pour `yt-dlp` via
    pipx) ;
  - `Restart=on-failure`, `After=network-online.target`.

## Robustesse

- Si le lecteur plante, systemd le relance. Au démarrage, l'écran affiche
  « Démarrage… » en moins de 15 s après la mise sous tension (objectif).
- Les journaux sont consultables avec `journalctl -u musicplayer -u
  musicconverter`.
- Mise à jour de `yt-dlp` : timer systemd hebdomadaire optionnel (`pipx upgrade
  yt-dlp`), car YouTube change souvent.

## Documentation

Mettre à jour le `README.md` racine avec ces sections :

- installation sur le Pi ;
- calibration du tactile (F03) ;
- configuration des boutons (F08) ;
- envoi d'une playlist depuis Material Files : hôte, utilisateur `pi`, dossier
  `/home/pi/inbox` ;
- dépannage (pas de son, écran noir, tactile décalé).

## Critères d'acceptation

- Sur une installation fraîche d'OS Lite Trixie 32 bits avec l'écran déjà
  configuré, `install.sh` puis un redémarrage donnent un lecteur fonctionnel.
- Une deuxième exécution de `install.sh` ne casse rien.
- L'envoi d'un CSV par Material Files déclenche la conversion, et la playlist
  apparaît à l'écran.
