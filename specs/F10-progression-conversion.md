# F10 – Affichage de la progression de conversion

## Objectif

Montrer à l'enfant que sa playlist est bien arrivée et quand elle sera prête.

## Comportement

Le lecteur lit `state_dir/converter.json` (F09) toutes les 2 s. La lecture se fait
seulement si le `mtime` du fichier a changé.

### Sur l'accueil « Mes playlists »

- Pendant une conversion, un bandeau de 40 px apparaît sous le Header :
  `⟳ toto : 2 / 5` avec une fine barre de progression.
- La playlist concernée apparaît dans la liste avec l'icône ⟳ dès le premier
  morceau prêt. Elle reste jouable avec les morceaux déjà disponibles.
- Nouvelle playlist sans aucun morceau prêt : une ligne grisée « toto –
  préparation… » est affichée, et un tap dessus ne fait rien.
- `waiting_network` : bandeau « Pas d'Internet, j'attends… ».
- `error` (CSV invalide) : bandeau « Playlist illisible, réessaie l'envoi »
  pendant 1 minute.

### Fin de conversion

- Notification de 5 s en bas de l'écran (au-dessus du MiniPlayer) :
  « toto est prête ! 3 nouvelles chansons ». S'il y a eu des échecs, la mention
  « 1 chanson n'a pas pu être ajoutée » est ajoutée.
- La notification est affichée une seule fois par `last_result.finished`.

### Écran de lecture

Rien n'est affiché, pour garder l'écran simple.

## Critères d'acceptation

- Le compteur avance pendant la conversion avec un décalage inférieur à 5 s.
- Si le service de conversion est arrêté ou si son fichier de statut est absent,
  aucun bandeau n'est affiché et l'application ne plante pas.
- Un fichier de statut corrompu est ignoré (journalisé).

## Tests

- Mapping statut JSON → texte du bandeau pour chaque état.
- Déduplication de la notification de fin.
