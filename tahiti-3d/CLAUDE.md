# Tahiti 3D

Jumeau numérique de Tahiti sous Unreal Engine 5 (application Windows).

- Le cap : `docs/brief.md` (brief d'origine, ne pas modifier). À relire en début de session.
- L'état d'avancement et la prochaine étape : `docs/journal.md`. À tenir à jour.
- **Phase en cours : 0 terminée, en attente du feu vert.** Ne pas entamer la phase 1 sans accord explicite.

Règles qui priment sur tout :
1. Ne jamais inventer un relief, un bâtiment, une position ou une hauteur ; toute estimation est marquée (`source_hauteur`).
2. Aucune précision annoncée sans mesure. Une donnée manquante se dit.
3. Noter la licence de chaque source. L'utilisateur s'occupe des autorisations ; rien de non autorisé n'entre dans le .exe.
4. Google : affichage direct par l'interface officielle seulement. Ni copie, ni texture, ni géométrie tirée de ses images.
5. Pas de téléchargement en masse du WMTS Te Fenua tant que sa licence n'est pas clarifiée.
6. OpenStreetMap (ODbL) reste dans une base séparée de la BD carto.
7. Données brutes hors Git, assets Unreal en Git LFS. **Sur le PC, tout ce qui est lourd va sur `G:`.**

CRS de travail : EPSG:3297 (RGPF / UTM 6S), altitudes NGPF, échelle 1:1.

Pièges déjà rencontrés (détails dans `docs/audit.md`) :
- MNT 2013 à décaler de −1,52 m E, +1,49 m N ; valeurs en mètres entiers.
- MNT 2015 : trou à la place de chaque bâtiment ; contient le fond du lagon.
- MNT côtier SHOM (NM) : retirer 1,02 m sous l'eau pour le raccorder au LiDAR.
- Médiane du Z d'un contour = gouttière, pas faîtage.
- Points cotés « LIDAR » de la BD carto : tirés du MNT 2015, inutilisables comme contrôle.
- Météo-France, département 987 : heures locales, pas UTC.
- Conversion vers NGPF avec PROJ : fournir la grille `fr_ign_ggpf10-Tahiti.tif`, sinon aucune correction n'est faite.
