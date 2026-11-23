# F01 – Socle projet et configuration

## Objectif

Mettre en place la structure du code, la configuration, la journalisation et la
boucle principale de l'application. Les autres features s'appuient dessus.

## Périmètre

- Arborescence `player/`, `converter/`, `deploy/` et `tests/` (voir
  [README](README.md)).
- Fichier `config.toml`, lu avec `tomllib` (bibliothèque standard).
- Journalisation avec `logging` vers stderr, donc vers journald sous systemd.
  Niveau configurable.
- Boucle principale de `player/main.py` :
  - lecture des événements d'entrée (file thread-safe) ;
  - mise à jour de l'état ;
  - rendu seulement si l'écran est marqué « sale » ;
  - pause de 30 ms (`clock.tick(30)` au maximum).
- Arrêt propre sur `SIGTERM` et `SIGINT` : arrêt audio, écran noir, libération
  du GPIO.
- Mode développement sur PC (`--dev`) : affichage dans une fenêtre pygame à la
  place du framebuffer, souris à la place du tactile, touches 1, 2 et 3 à la
  place de K1, K2 et K3.

## Configuration (`config.toml`)

```toml
[paths]
inbox = "/home/pi/inbox"
music = "/home/pi/music"
state_dir = "/home/pi/.local/state/musicplayer"   # état de lecture, statut de conversion

[display]
framebuffer = "/dev/fb1"
width = 240
height = 320
rotation = 0          # 0, 90, 180, 270

[touch]
device = "auto"       # ou /dev/input/eventX
swap_xy = false
invert_x = false
invert_y = false
calibration = [0, 4095, 0, 4095]   # x_min, x_max, y_min, y_max (brut)

[buttons]
k1 = 18               # numéros BCM (broches physiques 12, 16, 18)
k2 = 23
k3 = 24
active_low = true     # appui = ligne au niveau bas (vérifié)
long_press_s = 2.0

[audio]
default_volume = 60   # %
volume_step = 10

[log]
level = "INFO"
```

Chaque valeur a une valeur par défaut dans le code. Une clé inconnue ou invalide
écrit un avertissement dans le journal, et la valeur par défaut s'applique. Un
fichier absent n'est pas une erreur.

## Dépendances (paquets Debian Trixie)

`python3-pygame`, `python3-evdev`, `python3-gpiozero`, `python3-lgpio`,
`python3-mutagen`, `ffmpeg`. `yt-dlp` est installé via pipx (voir le README
racine).

## Critères d'acceptation

- `python3 -m player --dev` ouvre une fenêtre 240×320 noire sur PC et se ferme
  proprement avec Ctrl+C.
- Une configuration absente ou partielle ne fait pas planter l'application.
- `python3 -B -m unittest -v` lance les tests existants et les nouveaux.

## Tests

- Chargement de la configuration : valeurs par défaut, surcharge partielle et
  valeur invalide.
