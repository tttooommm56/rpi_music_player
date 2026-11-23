# F07 – Écran de lecture et commandes

## Objectif

Écran « En cours » avec les commandes de base, utilisable facilement par un
enfant.

## Maquette (240×320)

```text
┌────────────────────┐
│ ←     toto    3/12 │  Header : retour, playlist, position dans la file
├────────────────────┤
│                    │
│        ♪♪          │  grande icône note (pas de pochette)
│                    │
│      Beat It       │  titre 22 px, 2 lignes max
│  Michael Jackson   │  artiste 16 px gris
│ ━━━━━━●─────────── │  barre de progression (non interactive)
│ 1:12          4:18 │
├────────────────────┤
│  ⏮     ⏯     ⏭   │  3 boutons 64×64 px
├────────────────────┤
│   🔉   ▮▮▮▮▯▯   🔊 │  volume − / jauge / +, boutons 56×48 px
└────────────────────┘
```

## Comportement

- Ouvert automatiquement au lancement d'un morceau depuis F05, ou via le
  MiniPlayer.
- Le bouton central affiche ▶ si le lecteur est en pause ou arrêté, et ❚❚ s'il
  est en lecture.
- Barre de progression et temps mis à jour 1 fois par seconde seulement.
- Titre trop long : passage sur 2 lignes, puis « … ». Il n'y a pas d'animation de
  défilement, pour économiser le CPU et la lisibilité.
- Jauge de volume en 10 segments.
- Retour (←) : revient à l'écran précédent ; la lecture continue.
- Fin de playlist : le bouton central repasse à ▶ et le message « Fini ! » est
  affiché sous le titre.
- L'écran se met à jour si le changement de morceau vient d'un bouton physique
  (F08) ou de la fin d'un morceau.

## Hors périmètre (volontairement)

- Pas d'avance rapide ni de déplacement dans la barre (risque de fausses
  manipulations).
- Pas d'aléatoire ni de répétition (non demandés).
- Pas de pochettes (non demandées).

## Critères d'acceptation

- Toutes les commandes fonctionnent au doigt du premier coup (cibles ≥ 56 px).
- L'affichage reste synchronisé avec l'état audio réel dans tous les cas
  (bouton physique, fin de morceau, morceau supprimé).

## Tests

- Rendu sur surface mémoire pour chaque état (lecture, pause, fin) et vérification
  de l'icône du bouton central.
- Formatage du temps (`m:ss`, `h:mm:ss` au-delà d'une heure).
