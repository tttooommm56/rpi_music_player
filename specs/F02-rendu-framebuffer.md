# F02 – Rendu sur le framebuffer SPI

## Objectif

Afficher sur l'écran ILI9341 les surfaces pygame dessinées en mémoire, sans
serveur graphique.

## Fonctionnement

- Pygame est initialisé sans fenêtre : `SDL_VIDEODRIVER=dummy`, avec seulement
  `pygame.font` et `pygame.display` en mode dummy, si nécessaire pour les
  conversions.
- L'application dessine sur une `pygame.Surface((240, 320))`, qui est le canevas
  logique en portrait.
- Un composant `FramebufferDisplay` :
  1. Au démarrage, il lit `/sys/class/graphics/fb1/virtual_size` et
     `bits_per_pixel` pour connaître la géométrie réelle.
  2. Il applique la rotation configurée, et une rotation automatique de 90° si le
     framebuffer est en 320×240 alors que le canevas est en 240×320.
  3. Il convertit la surface en RGB565 little-endian. Le format 32 bits est aussi
     pris en charge.
  4. Il écrit les octets dans `/dev/fb1`, avec un `seek(0)` puis un `write`, ou
     via un `mmap`.
- Interface commune `Display` avec `show(surface)`, `clear()` et `close()`. Deux
  implémentations : `FramebufferDisplay` (Pi) et `WindowDisplay` (PC, `--dev`).
- La conversion RGB565 est vectorisée (`pygame.surfarray` + numpy si
  disponible). Sinon, une solution de repli utilise `Surface.get_buffer()` et
  `pygame.image.tobytes`. Objectif : moins de 30 ms par image complète sur
  Pi 3A+.
- Pas de rafraîchissement continu : l'écran n'est envoyé que s'il a changé. Sur
  l'écran de lecture, la barre de progression déclenche au plus 1 rafraîchissement
  par seconde.

## Charte graphique de base (utilisée par les features suivantes)

- Fond sombre uni, texte blanc, une couleur d'accent vive (par exemple orange)
  pour l'élément actif.
- Police : DejaVu Sans (`fonts-dejavu-core`), 3 tailles : titre 22 px, texte
  18 px, petit 14 px.
- Icônes dessinées en primitives pygame (triangle lecture, barres pause, etc.).
  Il n'y a pas de dépendance à des fichiers images.
- Le module `ui/theme.py` centralise couleurs, polices et marges.

## Critères d'acceptation

- Un script de démonstration `python3 -m player.display.demo` affiche une mire
  (4 coins colorés et texte « Haut ») sur le Pi. Le texte doit apparaître en haut
  de l'écran tenu en portrait.
- Mesure et journalisation du temps moyen d'un `show()`.
- À l'arrêt de l'application, l'écran est effacé en noir.

## Tests

- Conversion RGB565 d'une surface connue (pixels rouge, vert, bleu et blanc) en
  octets attendus.
- Rotation : un pixel en (0,0) se retrouve à l'emplacement attendu pour chaque
  rotation.
