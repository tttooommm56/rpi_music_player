# F06 – Moteur de lecture audio

## Objectif

Lire des MP3 sur la prise jack avec gestion d'une file de lecture, sans
interface.

## Choix technique

- `pygame.mixer.music`, avec MP3 pris en charge par le SDL2_mixer de Trixie, sur
  la sortie ALSA (`SDL_AUDIODRIVER=alsa`). Il n'y a pas de dépendance
  supplémentaire.
- Paramètres du mixer : 44 100 Hz, stéréo, tampon de 4096 échantillons. Un tampon
  plus grand évite les coupures pendant une conversion en tâche de fond.
- Sortie jack : `dtparam=audio=on` dans `/boot/firmware/config.txt` (vérifié en
  F13). Carte ALSA par défaut : `Headphones`.

## API `AudioPlayer`

| Méthode / propriété | Comportement |
|---|---|
| `load_queue(tracks, start_index)` | Remplace la file et lance la lecture du morceau `start_index` |
| `play_pause()` | Bascule lecture/pause. En mode arrêté, relance le morceau courant |
| `next()` / `previous()` | Morceau suivant ou précédent. `previous()` revient au début du morceau si plus de 3 s ont été écoutées |
| `volume_up()` / `volume_down()` | Volume par pas de `volume_step` %, borné de 0 à 100 |
| `state` | `stopped`, `playing` ou `paused` |
| `current_track`, `index`, `position_s`, `duration_s` | Pour l'interface |
| `on_change` | Callback appelé à chaque changement d'état ou de morceau |

- Fin de morceau détectée via `pygame.mixer.music.set_endevent`, ou via
  `get_busy()` interrogé par la boucle principale. L'appel passe ensuite au
  suivant.
- Après le dernier morceau de la file, la lecture s'arrête (pas de répétition) et
  le morceau courant revient au premier.
- Position : `get_pos()` + décalage. Elle est remise à zéro à chaque chargement.
- Morceau illisible : il est journalisé et ignoré (passage au suivant). Si toute
  la file échoue, l'état passe à `stopped`.
- Si le morceau en cours est supprimé (synchronisation F09 ou suppression F11),
  la lecture passe au suivant disponible ou s'arrête.
- Le volume courant est conservé dans `state_dir/player.json` et restauré au
  démarrage (`default_volume` sinon).

## Critères d'acceptation

- Lecture d'une playlist complète sans coupure audible sur le jack du Pi, y
  compris pendant une conversion.
- Les commandes répondent en moins de 200 ms.
- Consommation CPU du lecteur inférieure à 25 % d'un cœur pendant la lecture.

## Tests

- Logique de file (suivant, précédent, fin de file, règle des 3 s, morceau
  supprimé) testée avec un backend audio factice qui remplace
  `pygame.mixer.music`.
