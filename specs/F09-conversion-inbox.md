# F09 – Surveillance de l'inbox, conversion et synchronisation

## Objectif

Détecter automatiquement les CSV RiPlay déposés par SFTP dans
`/home/pi/inbox`, les convertir en MP3 dans `/home/pi/music/<playlist>/` et
synchroniser une playlist déjà présente.

## Service `musicconverter`

Processus séparé du lecteur (unité systemd, F13), lancé avec `nice -n 10` et
`ionice -c3` pour ne pas perturber la lecture.

### Détection

- Scrutation de `inbox/` toutes les 5 s pour les fichiers `*.csv`. Cette méthode
  ne demande aucune dépendance et reste fiable avec SFTP.
- Un fichier n'est traité que lorsque sa taille et son `mtime` sont stables
  pendant 2 scrutations consécutives, ce qui garantit que la copie SFTP est
  terminée.
- Les fichiers sont traités un par un, par ordre d'arrivée (`mtime`).
- Nom de playlist : extrait du nom de fichier
  `RMPlaylist_<nom>_<AAAAMMJJhhmmss>.csv` (regex existante
  `default_output_dir`). Sinon, la colonne `PlaylistName`, puis le nom du fichier
  sans extension. Le nom est assaini pour servir de nom de dossier.
- Si plusieurs CSV de la même playlist sont en attente, seul le plus récent
  (horodatage du nom) est traité ; les autres sont archivés sans traitement.

### Traitement d'un CSV

1. Validation via `read_tracks()` du script existant. En cas d'erreur, le fichier
   est déplacé dans `inbox/errors/` avec un fichier `.log` qui contient le
   message, et le statut est mis à jour (F10).
2. Dossier cible : `music/<nom>/` (créé si nécessaire).
3. **Synchronisation** avec le manifeste `music/<nom>/.tracks.json` :
   - morceaux nouveaux (MediaId absent du manifeste) : téléchargés ;
   - morceaux retirés (présents dans le manifeste, absents du CSV) : MP3 supprimé
     et entrée retirée du manifeste et de `.downloaded.txt` ;
   - morceaux inchangés : conservés sans retéléchargement ;
   - l'ordre du CSV est enregistré dans le manifeste (utilisé par F04).
4. Téléchargements effectués morceau par morceau. Après chaque morceau, le
   manifeste et le statut sont mis à jour : une interruption (coupure de courant)
   permet de reprendre au prochain démarrage.
5. Le CSV traité est déplacé dans `inbox/processed/` (on garde le dernier CSV par
   playlist). Il est déplacé même si certains morceaux ont échoué ; les échecs sont
   comptés dans le statut.
6. Si le réseau est absent, les CSV restent dans l'inbox avec une nouvelle
   tentative toutes les 60 s, et le statut « En attente de connexion ».

### Manifeste `.tracks.json`

```json
{
  "playlist": "toto",
  "source_csv": "RMPlaylist_toto_20261112135413.csv",
  "updated": "2026-11-12T13:59:00",
  "tracks": [
    {"media_id": "WlTlUseVt7E", "file": "Beat It [Michael Jackson].mp3",
     "title": "Beat It", "artist": "Michael Jackson"}
  ]
}
```

Écriture atomique : écriture dans un fichier temporaire, puis `os.replace`.

### Fichier de statut `state_dir/converter.json`

Lu par le lecteur (F04 et F10). Écriture atomique.

```json
{
  "state": "idle | waiting_network | converting | error",
  "playlist": "toto",
  "done": 2, "total": 5, "failed": 0,
  "current_title": "Iris",
  "last_result": {"playlist": "toto", "added": 3, "removed": 1, "failed": 0,
                  "finished": "2026-11-12T14:02:00"},
  "updated": "2026-11-12T14:01:30"
}
```

## Adaptation de `converter/playlist_to_mp3.py`

- Extraire une fonction réutilisable `download_track(track, output_dir, bitrate)
  -> Path | None`, qui retourne le chemin du MP3 créé via
  `yt-dlp --print after_move:filepath`. Le service peut ainsi construire le
  manifeste (MediaId → fichier).
- Conserver l'interface en ligne de commande actuelle et ses tests.
- Garder le rappel de licence du README : uniquement les contenus pour lesquels
  on dispose des droits.

## Coordination avec le lecteur

- Le service ne touche jamais aux fichiers d'une playlist marquée pour
  suppression (F11) : il vérifie la présence de `music/<nom>/.deleting` avant
  chaque écriture.
- Le lecteur ne modifie pas les dossiers en cours de conversion, sauf pour la
  suppression (F11).

## Critères d'acceptation

- Déposer `RMPlaylist_toto_*.csv` par SFTP crée `music/toto/` avec les MP3, sans
  intervention.
- Redéposer une version avec un morceau ajouté et un morceau retiré produit
  exactement +1 MP3 et −1 MP3.
- Un CSV en cours de copie n'est jamais lu partiellement.
- Une coupure pendant la conversion reprend proprement au redémarrage.
- Un CSV invalide finit dans `inbox/errors/`, et le service continue.

## Tests

- Calcul du diff de synchronisation (ajouts, suppressions, ordre).
- Détection de stabilité des fichiers avec un horodatage simulé.
- Extraction du nom de playlist.
- Traitement complet avec un `download_track` factice (aucun réseau).
