# F05 – Interface : navigation playlists et morceaux

## Objectif

Permettre à l'enfant de choisir une playlist, puis un morceau, avec de gros
boutons simples.

## Composants d'interface (réutilisables)

- `Screen` : écran avec `render(surface)`, `on_tap(x, y)`, `on_drag(dy)`,
  `on_long_press(x, y)` et `on_enter()`. Gestionnaire d'écrans en pile
  (push/pop).
- `Button` : rectangle à coins arrondis, icône et/ou texte court. Zone tactile
  d'au moins 48×48 px. Surbrillance pendant 150 ms au tap.
- `ListView` : liste verticale, une ligne de 56 px par élément. Défilement au
  doigt avec inertie légère. Indicateur de défilement fin sur la droite. Les
  textes trop longs sont tronqués avec « … ». Il n'y a pas de texte défilant
  dans les listes.
- `Header` : bandeau de 40 px en haut avec titre centré et, si utile, bouton
  « Retour » (flèche ←) à gauche.
- `MiniPlayer` : bandeau de 48 px en bas, visible dès qu'un morceau est chargé.
  Il affiche le titre tronqué et un bouton lecture/pause. Un tap sur le titre
  ouvre l'écran de lecture (F07).

## Écrans

### Écran « Mes playlists » (accueil)

```text
┌────────────────────┐
│   Mes playlists  ⏻ │  Header (⏻ = extinction, F12)
├────────────────────┤
│ ♪ bribri       12  │  une ligne par playlist :
│ ♪ toto          3  │  nom + nombre de morceaux
│ ♪ …                │  ⟳ si conversion en cours (F10)
├────────────────────┤
│ ▶ Beat It          │  MiniPlayer (si lecture)
└────────────────────┘
```

- Un tap sur une playlist ouvre l'écran « Morceaux ».
- Bibliothèque vide : message centré « Aucune musique. Envoie une playlist depuis
  ton téléphone ! », avec une icône.

### Écran « Morceaux »

```text
┌────────────────────┐
│ ←      toto        │
├────────────────────┤
│ [ ▶ Tout écouter ] │  gros bouton, 1re ligne
│ Beat It            │
│  Michael Jackson   │  titre 18 px + artiste 14 px gris
│ Iris               │
│  Goo Goo Dolls     │
├────────────────────┤
│ ▶ Beat It          │  MiniPlayer
└────────────────────┘
```

- « Tout écouter » lance la playlist depuis le premier morceau.
- Un tap sur un morceau lance la playlist à partir de ce morceau et ouvre l'écran
  de lecture.
- Le morceau en cours de lecture est mis en évidence avec la couleur d'accent et
  une icône ♪.
- L'appui long sur l'en-tête ouvre le menu de suppression (F11).

## Règles d'ergonomie

- Libellés en français, phrases courtes, pas de jargon (pas de « MP3 » ni de
  « fichier »).
- Au plus 4 lignes de liste visibles, pour garder des cibles larges.
- Contraste élevé et taille minimale de 14 px.
- Toute action donne un retour visuel immédiat (moins de 100 ms).

## Critères d'acceptation

- Navigation complète Accueil → Morceaux → Retour, au doigt, sur le Pi.
- Le défilement d'une liste de 50 morceaux est fluide.
- La liste se met à jour automatiquement à l'arrivée d'une nouvelle playlist
  (F04), sans perdre la position de défilement.

## Tests

- Tests des écrans sur surface mémoire : tap simulé → écran attendu dans la pile.
- `ListView` : calcul de l'élément touché selon le décalage de défilement.
