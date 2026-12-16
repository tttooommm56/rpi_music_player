# F03 – Saisie tactile

## Objectif

Lire le tactile XPT2046 via evdev et produire des événements simples dans les
coordonnées du canevas portrait 240×320.

## Fonctionnement

- Détection automatique du périphérique : premier `/dev/input/event*` dont le nom
  contient `ADS7846` ou `XPT2046`, ou bien le chemin configuré.
- Lecture dans un thread dédié (`python3-evdev`). Les événements sont poussés dans
  la file de la boucle principale (F01).
- Conversion brute vers écran : calibration min/max, `swap_xy`, `invert_x` et
  `invert_y` (config F01), puis limitation au canevas.
- Gestes reconnus :
  - **Tap** : appui puis relâchement en moins de 0,8 s, avec un déplacement de
    moins de 15 px. Coordonnées du point d'appui.
  - **Glisser vertical** : déplacement de plus de 15 px, pour faire défiler les
    listes (F05). Les événements `drag(dy)` sont émis pendant le geste.
  - **Appui long** : plus de 1,5 s sans déplacement. Il est réservé aux actions
    sensibles (F11, F12).
- Anti-rebond : un tap ne peut pas suivre le précédent à moins de 250 ms, pour
  éviter les doubles déclenchements fréquents sur un écran résistif.
- La pression (`ABS_PRESSURE`), si elle est disponible, filtre les contacts
  trop faibles.
- Retour visuel : la zone touchée s'éclaire brièvement (géré par les widgets,
  F05).

## Outil de calibration

`python3 -m player.input.calibrate` affiche successivement une cible dans 2 coins
opposés. Il calcule `calibration`, `swap_xy` et les inversions, puis affiche le
bloc `[touch]` à copier dans `config.toml`.

## Critères d'acceptation

- Après calibration, un tap sur une cible de 48×48 px placée n'importe où sur
  l'écran est reconnu sur la cible dans 95 % des cas.
- Le défilement d'une liste au doigt est fluide (aucune perte de geste).
- En mode `--dev`, la souris produit les mêmes événements.

## Tests

- Transformation des coordonnées pour chaque combinaison swap/invert.
- Reconnaissance des gestes à partir d'une séquence d'événements simulée (tap,
  drag, appui long, rebond).
