# F11 – Suppression d'une playlist depuis l'écran

## Objectif

Permettre de supprimer une playlist, avec une protection contre les
suppressions accidentelles.

## Parcours

1. Écran « Morceaux » d'une playlist : un **appui long (1,5 s)** sur l'en-tête
   (le nom de la playlist) ouvre l'écran de confirmation. L'action n'est pas
   visible en permanence, pour éviter les fausses manipulations.
2. Écran de confirmation :

   ```text
   ┌────────────────────┐
   │                    │
   │   Supprimer        │
   │   « toto » ?       │
   │   3 chansons       │
   │                    │
   │ [  Non  ] [ Oui  ] │  boutons 100×64 px, « Non » à gauche en couleur
   └────────────────────┘    neutre, « Oui » en rouge
   ```

3. « Oui » doit être **maintenu 2 s**. Une jauge se remplit dans le bouton, et le
   texte « Garde le doigt appuyé » s'affiche. Un relâchement anticipé annule.
4. Après suppression : retour à l'accueil avec la notification « toto
   supprimée ».

## Règles

- Si la playlist est en cours de lecture, la lecture s'arrête et le MiniPlayer
  disparaît.
- Suppression :
  1. création du marqueur `music/<nom>/.deleting` (le convertisseur arrête alors
     de traiter cette playlist, F09) ;
  2. suppression récursive du dossier (`shutil.rmtree`) ;
  3. suppression du CSV correspondant dans `inbox/processed/`.
- Si une conversion de cette playlist est en cours, elle est abandonnée par le
  convertisseur, qui détecte le marqueur.
- Si un CSV de cette playlist est encore en attente dans l'inbox, il n'est pas
  supprimé : un nouvel envoi recrée la playlist, ce qui est le comportement voulu.
- En cas d'erreur (permissions, etc.), le message « Impossible de supprimer » est
  affiché et l'erreur est journalisée.
- Au démarrage, tout dossier contenant encore `.deleting` est supprimé (reprise
  après coupure).

## Critères d'acceptation

- Un tap simple ne peut jamais supprimer une playlist.
- Après suppression, la playlist n'apparaît plus et ne revient pas toute seule.
- Une suppression pendant une conversion se termine proprement des deux côtés.

## Tests

- Séquence de suppression sur dossier temporaire (marqueur, dossier, CSV
  archivé).
- Bouton « maintenir pour confirmer » : seuil de 2 s, annulation au relâchement.
