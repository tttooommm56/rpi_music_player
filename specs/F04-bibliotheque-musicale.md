# F04 – Bibliothèque musicale

## Objectif

Indexer les playlists et les morceaux présents dans `/home/pi/music`.

## Modèle

- **Playlist** = un sous-dossier direct de `music/` (par exemple `toto/`). Les
  dossiers cachés (`.xxx`) sont ignorés.
- **Morceau** = un fichier `*.mp3` du dossier. Les fichiers temporaires
  (`*.part`, `*.ytdl`, `*.temp.*`) sont ignorés.
- Informations d'un morceau :
  - `title` : tag ID3 `TIT2`, sinon nom de fichier sans l'extension ni le
    suffixe ` [Artiste]` ;
  - `artist` : tag `TPE1`, sinon le texte entre crochets du nom de fichier ;
  - `duration` : en secondes, via `mutagen` ;
  - `path`.
- Ordre des morceaux : ordre de la playlist d'origine s'il est connu (manifeste
  `.tracks.json` produit par F09), sinon ordre alphabétique du titre, sans tenir
  compte de la casse ni des accents.
- Ordre des playlists : alphabétique.

## Fonctionnement

- `Library.scan()` construit l'index. Les métadonnées sont mises en cache en
  mémoire et ne sont relues que si le `mtime` d'un fichier change.
- Détection des changements : un contrôle léger toutes les 5 s compare le `mtime`
  de `music/` et de ses sous-dossiers, ainsi que le statut de conversion (F09). Un
  changement déclenche un nouveau scan et notifie l'interface.
- Un fichier MP3 illisible ou corrompu est ignoré et journalisé. Il ne bloque
  jamais l'affichage.
- Une playlist en cours de conversion est signalée par `converting = True` (statut
  F09). Elle reste consultable avec les morceaux déjà prêts.

## Critères d'acceptation

- Les dossiers `toto` et `bribri` générés par le script apparaissent avec leurs
  morceaux, leurs titres et leurs artistes.
- L'ajout ou la suppression d'un MP3 est reflété en moins de 10 s sans
  redémarrage.
- Le scan de 20 playlists de 50 morceaux prend moins de 3 s au premier lancement
  sur le Pi.

## Tests

- Dossier temporaire avec MP3 factices (tags générés via mutagen ou absents) :
  extraction titre/artiste, fichiers ignorés, ordre via manifeste et ordre
  alphabétique.
