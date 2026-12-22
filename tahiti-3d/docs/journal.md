# Journal

## 2026-12-22 : phase 0, première session

**Contexte réel.** La session tourne dans un conteneur Linux dans le cloud, sans accès au PC Windows
ni à Unreal, et sur le dépôt `jobboard`. Le brief prévoyait l'inverse. Conséquences :
- le projet vit dans `tahiti-3d/`, isolé du jobboard, à extraire vers son propre dépôt ;
- l'état du PC ne peut pas être constaté d'ici : `scripts/verifier-pc.ps1` le relève ;
- les sites de données étaient bloqués par la politique réseau au démarrage.

**Fait.**
- Brief enregistré tel quel, `CLAUDE.md`, scripts de téléchargement et d'audit.
- Scripts d'audit testés sur un jeu synthétique à vérité connue : décalage imposé (+4 E, -3 N) retrouvé
  à (+3,9 ; -3,0), hauteurs retrouvées à 0,23 m près au pire.

**Essais ratés.**
- Le recalage horizontal sortait avec le signe inversé (déplacement subi au lieu de la correction).
  Vu grâce au jeu synthétique, corrigé.
