# Tahiti 3D

Jumeau numérique de Tahiti sous Unreal Engine 5 (application Windows).

- Le cap : `docs/brief.md` (brief d'origine, ne pas modifier). À relire en début de session.
- L'état d'avancement et la prochaine étape : `docs/journal.md`. À tenir à jour.
- **Phase en cours : 0 (recherche et audit).** Ne pas entamer la phase 1 sans feu vert explicite.

Règles qui priment sur tout :
1. Ne jamais inventer un relief, un bâtiment, une position ou une hauteur ; toute estimation est marquée (`source_hauteur`).
2. Aucune précision annoncée sans mesure. Une donnée manquante se dit.
3. Uniquement des données dont la licence l'autorise ; rien depuis Google Earth, Maps ou Street View.
4. Pas de téléchargement en masse du WMTS Te Fenua tant que sa licence n'est pas clarifiée.
5. Données brutes dans `data/` (hors Git), assets Unreal en Git LFS.

CRS de travail : EPSG:3297 (RGPF / UTM 6S), altitudes NGPF, échelle 1:1.
