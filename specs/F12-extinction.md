# F12 – Extinction propre

## Objectif

Éteindre le Raspberry Pi proprement, sans risque de corrompre la carte SD.
L'enfant ne doit pas avoir à débrancher l'alimentation en pleine écriture.

## Déclencheurs

- Icône ⏻ dans l'en-tête de l'accueil (F05).
- Appui long sur K3 (F08).

## Écran de confirmation

```text
┌────────────────────┐
│                    │
│        ⏻           │
│   Éteindre le      │
│   lecteur ?        │
│                    │
│ [  Non  ] [ Oui  ] │
└────────────────────┘
```

- « Oui » : tap simple. L'action est moins destructive qu'une suppression et
  reste réversible en rallumant le Pi. Un deuxième appui long sur K3 vaut aussi
  « Oui ».
- « Non », ou une absence d'action pendant 10 s : retour à l'écran précédent.

## Séquence d'extinction

1. Arrêt de la lecture et sauvegarde de `player.json` (volume, dernière
   playlist).
2. Affichage de « Au revoir ! » pendant 2 s, puis du message « Tu peux
   débrancher quand l'écran est noir ».
3. Appel à `systemctl poweroff`, autorisé sans mot de passe pour l'utilisateur
   `pi` via une règle polkit ou sudoers limitée à cette commande (F13).
4. Le convertisseur reçoit SIGTERM de systemd : il termine ou abandonne proprement
   le morceau en cours. La reprise est garantie par F09.
5. À l'arrêt du service lecteur, l'écran est effacé en noir (F02).

## Critères d'acceptation

- Depuis l'écran ou K3, le Pi s'éteint en moins de 20 s, et la LED verte
  s'arrête.
- Après redémarrage, aucune playlist n'est corrompue et la conversion
  interrompue reprend.
- En mode `--dev`, l'extinction est simulée (journal + fermeture de
  l'application).

## Tests

- Commande d'extinction injectable (factice dans les tests), puis vérification
  de la séquence : sauvegarde, puis commande.
- Délai d'inactivité de 10 s sur l'écran de confirmation.
