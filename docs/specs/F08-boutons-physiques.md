# F08 – Boutons physiques K1, K2, K3

## Objectif

Utiliser les 3 boutons situés à côté de l'écran comme raccourcis, en plus du
tactile.

## Câblage

| Bouton | Broche physique | GPIO BCM |
|---|---|---|
| K1 | 12 | 18 |
| K2 | 16 | 23 |
| K3 | 18 | 24 |

## Affectation

| Bouton | Appui court | Appui long (≥ `long_press_s`, 2 s) |
|---|---|---|
| K1 | Lecture / pause | – |
| K2 | Morceau suivant | Morceau précédent |
| K3 | Réveille l'écran (aucune autre action) | Demande d'extinction (F12) |

- K1 sans file de lecture : lance la dernière playlist écoutée, sinon la première
  playlist de la bibliothèque. S'il n'y a aucune musique, rien ne se passe.
- K3 long : ouvre l'écran de confirmation d'extinction (F12). Un second appui long
  sur K3, ou le bouton « Oui » à l'écran, confirme l'extinction.

## Technique

- `gpiozero.Button(pin, pull_up=active_low, bounce_time=0.05,
  hold_time=long_press_s)`, avec le backend `lgpio` (Trixie).
- Les callbacks gpiozero s'exécutent dans un thread : ils poussent seulement un
  événement (`button_k1_short`, etc.) dans la file de la boucle principale. Ils
  n'appellent jamais directement l'audio ou l'interface.
- Distinction court/long : l'action courte est déclenchée au relâchement si
  `held` n'a pas été émis.
- Numéros BCM et niveau actif configurables (F01). Valeurs par défaut : 18, 23
  et 24 (voir Câblage). Les boutons sont actifs bas : la ligne passe à `inactive`
  (niveau bas) quand on appuie (vérifié sur le matériel). Donc `active_low = true`,
  avec pull-up interne.
- Si le GPIO n'est pas disponible (PC, `--dev`), l'application continue et les
  touches 1, 2 et 3 du clavier simulent K1, K2 et K3 (Maj+touche pour l'appui
  long).

## Critères d'acceptation

- Chaque bouton déclenche une seule fois son action par appui (pas de rebond).
- Un appui long sur K2 ne déclenche pas aussi « suivant ».
- L'action est reflétée à l'écran (F07 ou MiniPlayer) en moins de 200 ms.

## Tests

- Machine à états court/long testée avec des horodatages simulés, sans GPIO.
