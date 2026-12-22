# Tahiti 3D : recherche technique Unreal Engine

Date de la recherche : 22 décembre 2026.

**Preuve de chaque fait**
- **L** : lu sur la page citée.
- **E** : vu seulement dans un extrait ou un résumé de recherche. À relire avant une décision coûteuse.
- **C** : calculé ici avec Python (annexe A).
- **D** : déduction ou recommandation de ma part.
- **M** : connaissance générale, non revérifiée pendant cette recherche. À tester sur le PC.

**Limite importante.** Le réseau de cette session bloque `forums.unrealengine.com` et `en.wikipedia.org`. Après ces deux refus, je n'ai pas essayé les autres sites d'Epic. Seul GitHub a été lu directement. Tout ce qui vient d'Epic, NVIDIA, AMD ou Cesium.com est donc au mieux **E**.

---

## 1. L'essentiel

1. **Moteur : commencer en UE 5.8, dernier correctif, pas en 5.9.** La 5.9 est sortie le 10 décembre 2026, il y a 12 jours. DLSS n'y est qu'en bêta pour une préversion, FSR et Cesium s'arrêtent à la 5.8.
2. **Terrain : tuiles de mesh Nanite générées par script**, terre et lagon dans la même surface. Landscape reste le plan B, départagé par un test sur 1 km² au début de la phase 1.
3. **Repère : plan, EPSG:3297, plugin GeoReferencing.** Le globe rond n'apporte presque rien ici. Deux corrections à prévoir : le nord de la grille (0,77°) et l'horizon marin vu de haut.
4. **Bâtiments : un mesh par tuile, pas un par bâtiment.** Les attributs vivent dans une table à part, lue au clic.
5. **Automatisation : scripts Python rejouables d'abord**, serveur MCP officiel d'Epic pour le travail interactif avec Claude Code.
6. **Gaussian splatting : non** pour les bâtiments repères.
7. **Git LFS gratuit : 10 Gio.** Ne jamais y mettre ce que les scripts savent régénérer.

---

## 2. Versions et plugins

### 2.1 Moteur

| Version | État | Preuve |
|---|---|---|
| **5.9** | Stable depuis le 10/12/2026. Annonce : « Unreal Engine 5.9 is here! ». Seul correctif 5.9.1 aperçu : un bug du web sur iPhone, encore à venir | E : [annonce](https://www.unrealengine.com/news/unreal-engine-5-9-is-now-available), [notes](https://dev.epicgames.com/documentation/unreal-engine/unreal-engine-5-9-release-notes), [forum](https://forums.unrealengine.com/t/unreal-engine-5-9-released/2880274) |
| **5.8** | Sortie en juin 2026. Correctifs jusqu'à 5.8.4 dans le fil officiel | E : [forum](https://forums.unrealengine.com/t/unreal-engine-5-8-released/2729274) |
| **UE 6** | Annoncé le 24/05/2026. Accès anticipé « Late 2027-ish », version complète 12 à 18 mois après | E, via un résumé de recherche |

Apports de la 5.9 utiles ici (E, mêmes sources) :
- tri Nanite plus rapide sans modifier les contenus ;
- API Python plus large ;
- Unreal MCP étendu, et Unreal Assistant qui travaille avec Claude Code dans l'éditeur ;
- Gaussian Splats natifs, expérimentaux.

**UE 6 et Blueprints.** Un seul média affirme qu'UE 6 retirera les Blueprints et le Gameplay Framework. Epic a publié [une mise au point](https://www.unrealengine.com/news/an-update-on-blueprints-and-the-path-to-ue6), que je n'ai pas pu lire. Par prudence : logique en C++, Blueprints réduits au minimum (D).

### 2.2 Compatibilité des plugins

| Plugin | 5.8 | 5.9 | Preuve et remarque |
|---|---|---|---|
| **GeoReferencing, PCG, Sun Position, Landmass, Water** | Livrés avec le moteur | Livrés avec le moteur | M. Pas de souci de version, mais un statut à vérifier |
| dont **Water** | Expérimental | Statut 5.9 non trouvé | E : [fiche Epic](https://dev.epicgames.com/documentation/unreal-engine/API/PluginIndex/Water?lang=en-US), prudence avant livraison |
| dont **Sun Position, Landmass, GeoReferencing** | Statut non trouvé | Statut non trouvé | À lire dans Edit > Plugins |
| **Cesium for Unreal 2.32.0** (01/12/2026) | Oui (5.6, 5.7, 5.8) | **Pas officiellement** | L : [versions](https://github.com/CesiumGS/cesium-unreal/releases). Correctif de compilation 5.9 fusionné le 07/12, sans annonce de support : [PR 1924](https://github.com/CesiumGS/cesium-unreal/pull/1924) |
| **DLSS 4.5** | Oui | **Bêta pour « 5.9 Preview 2 »**, déconseillée pour livrer | E : [NVIDIA](https://developer.nvidia.com/rtx/dlss) |
| **FSR 4.1.2** | Oui (5.3 à 5.8) | Non trouvé | E : [AMD](https://gpuopen.com/learn/amd-fsr-ue-plugin-412/). Sur RTX, repli sur FSR 3 : aucun intérêt face à DLSS |
| **TSR** (upscaler d'Epic) | Intégré | Intégré | M. Solution de repli permanente |
| **Splats XGRIDS LCC** | Oui (5.4 à 5.8) | Non trouvé | E : [GitHub](https://github.com/xgrids/LCC-3DGS-Unreal-Plugin) |
| **Splats GaussFX** | Oui, 5.8 seulement | Non | E : [GitHub](https://github.com/cyberhirsch/GaussFX-Renderer), code MIT, ré-éclairage et ombres |
| **Splats Volinga 0.11.0** | 5.4 à 5.8, dit par un concurrent | Non trouvé | E |
| **Splats XScene, PlayCanvas** | Rien trouvé de récent | Rien trouvé | Inconnu |
| **Splats natifs Epic** | Non | Expérimentaux | E |

### 2.3 Recommandation de version (D)

**Partir en 5.8.x, puis réévaluer la 5.9 à la fin de la phase 1**, si ces conditions sont réunies :
- plugin DLSS stable publié pour la 5.9 ;
- au moins un correctif 5.9.x sorti ;
- test d'ouverture et de construction du .exe réussi sur une **copie** du projet.

Un projet converti vers une version supérieure ne revient pas en arrière (M). Comme les données restent en GeoTIFF, GeoPackage et glTF, le changement de version coûte peu.

**Le contre-argument :** la 5.9 facilite le travail avec Claude Code. Si l'automatisation compte plus que DLSS pendant le pilote, commencer en 5.9 avec TSR se défend.

### 2.4 Visual Studio et SDK Windows

Relevé pour la **5.9** (E, [guide Epic](https://dev.epicgames.com/documentation/unreal-engine/setting-up-visual-studio-development-environment-for-cplusplus-projects-in-unreal-engine?lang=en-US) et notes de version) :

| Élément | Minimum | Recommandé |
|---|---|---|
| Visual Studio | 2022 17.14 | 2026 (18.0 ou plus) |
| MSVC | 14.44.35211 (guide) ; les notes de version disent 14.38 | 14.50.35723 |
| SDK Windows | 10.0.22621.0 | 10.0.26100 ou plus |

- Charges de travail : « Desktop development with C++ » et « Game development with C++ » (E).
- **Pour la 5.8 : Visual Studio 2022 17.14, MSVC 14.44, SDK 10.0.22621 ou plus** (D). Je n'ai pas vu le tableau propre à la 5.8. Un fil signale que l'outil de construction refusait un PC équipé seulement de VS 2026, avec « Visual Studio 2022 x64 must be installed » (E, [forum](https://forums.unrealengine.com/t/is-visual-studio-2026-planned-to-be-supported-by-uat/2704866)).

### 2.5 Matériel et disque

- Epic recommande 32 Go de RAM, 8 Go de mémoire vidéo ou plus, Windows 11 (E, [spécifications](https://dev.epicgames.com/documentation/unreal-engine/hardware-and-software-specifications-for-unreal-engine?lang=en-US)). Le PC est donc **juste au niveau recommandé en RAM** : fermer le reste pendant les grosses constructions.
- Taille du moteur : pas de chiffre officiel trouvé. Des utilisateurs rapportent environ 90 Go (5.4) et plus de 110 Go (5.6) par défaut (E, [fil 5.4](https://forums.unrealengine.com/t/ue-5-4-and-5-4-1-does-not-have-the-option-before-and-after-installation-for-unselecting-unwanted-porting-or-debugging-symbols/1843544), [fil 5.6](https://forums.unrealengine.com/t/options-to-select-what-to-download-while-downloading-unreal-engine-5-6/2560580)).

| Poste | Estimation (D, à mesurer) |
|---|---|
| Moteur | 60 à 115 Go |
| Visual Studio et SDK | 15 à 30 Go |
| Cache de données dérivées (DDC) | 20 à 60 Go |
| Données brutes et intermédiaires | 20 à 50 Go |
| Projet, caches et .exe successifs | 50 à 100 Go |
| **Total** | **165 à 355 Go : prévoir 300 Go libres au minimum, 500 Go de confort, sur SSD NVMe** |

---

## 3. Installation pas à pas (débutant)

### 3.1 État du PC

Dans PowerShell (syntaxe M) :

```powershell
Get-ComputerInfo OsName, OsVersion, CsTotalPhysicalMemory
Get-PSDrive -PSProvider FileSystem | Select Name, @{n='LibreGo';e={[int]($_.Free/1GB)}}
nvidia-smi
& "${env:ProgramFiles(x86)}\Microsoft Visual Studio\Installer\vswhere.exe" -all -format json
Get-Content "C:\ProgramData\Epic\UnrealEngineLauncher\LauncherInstalled.dat"
git --version; git lfs version
```

### 3.2 Installation

1. **Libérer 300 Go** sur un SSD NVMe.
2. **Créer un compte Epic et installer l'Epic Games Launcher.** Le mettre à jour d'abord : avec un lanceur antérieur à 0.132.0, une 5.8 ou 5.9 n'installerait que les « Core Components » (E, [forum](https://forums.unrealengine.com/t/unreal-engine-5-9-released/2880274)).
3. **Installer le moteur** : Unreal Engine > Bibliothèque > « + » > 5.8, dernier correctif. Dans Options, décocher Android, iOS, Linux et les symboles de débogage s'ils sont proposés.
4. **Installer Visual Studio 2022 Community** avec les deux charges de travail du § 2.4, puis vérifier MSVC 14.44 et le SDK dans « Composants individuels ». Si le 2022 n'est plus proposé au téléchargement, me le dire avant d'installer le 2026.
5. **Mettre à jour le pilote NVIDIA**, puis installer **Git** et **Git LFS** (`git lfs install`).
6. **Garder GDAL et PDAL hors d'Unreal** (WSL2 ou conda). Ne pas les installer dans le Python embarqué du moteur (D).
7. **Créer le projet** : Games > Blank > **C++**, Desktop, Maximum, sans Starter Content. Chemin court, sans espace ni accent, hors OneDrive : `D:\Tahiti3D`.
   - Pourquoi C++ : un utilisateur rapporte qu'un projet vierge en Blueprints ne se construisait plus en 5.8.1 (E, [fil](https://forums.unrealengine.com/t/unreal-engine-5-8-1-blueprints-only-project-cook-package-failure/2743056)).
8. **Activer les plugins** (Edit > Plugins, puis redémarrer) : Georeferencing, Sun Position Calculator, Python Editor Script Plugin, Editor Scripting Utilities, PCG, Unreal MCP, All Toolsets.
9. **Installer DLSS** : télécharger le paquet 5.8 chez NVIDIA et le copier dans `D:\Tahiti3D\Plugins`.
10. **Construire tout de suite un .exe du projet vide** (§ 7.4). Si cela échoue, le corriger avant d'ajouter la moindre donnée.

### 3.3 Brancher Claude Code

Procédure d'Epic (L, [setup.md](https://github.com/EpicGames/unreal-engine-skills-for-claude-code-plugin/blob/main/skills/unreal-mcp/references/setup.md)) :

1. Activer `ModelContextProtocol` **et** `AllToolsets` dans le `.uproject`. Sans le second, le serveur démarre mais n'expose aucun outil.
2. Démarrage automatique, dans `Saved/Config/WindowsEditor/EditorPerProjectUserSettings.ini` :
   ```ini
   [/Script/ModelContextProtocolEngine.ModelContextProtocolSettings]
   bAutoStartServer=True
   ```
3. Dans la console de l'éditeur : `ModelContextProtocol.GenerateClientConfig ClaudeCode`. Cela écrit `.mcp.json` à côté du `.uproject`.
4. Lancer Claude Code **sous Windows**, depuis ce dossier, approuver `unreal-mcp`, puis vérifier avec `/mcp`. Adresse par défaut : `http://127.0.0.1:8000/mcp`.
5. En option, le plugin compagnon : `/plugin install unreal-engine-skills-for-claude-code@claude-plugins-official` (E).

---

## 4. Terrain

### 4.1 Précision verticale (C)

Le Landscape stocke l'altitude sur 16 bits, de -256 à 255,992 à l'échelle 1 (E, [guide technique](https://dev.epicgames.com/documentation/unreal-engine/landscape-technical-guide-in-unreal-engine)).

| Plage | Pas vertical | Échelle Z minimale |
|---|---|---|
| Terre seule, 0 à 2 241 m | **34,2 mm** | 437,7 |
| Lagon seul, -60 à 0 m | 0,9 mm | 11,7 |
| **Terre et lagon, -60 à 2 241 m** | **35,1 mm** | 449,4 |
| Avec marge, -100 à 2 300 m | 36,6 mm | 468,75 |
| Pilote seul, -60 à 500 m (plage supposée) | 8,5 mm | 109,4 |

- **Exactitude : ce n'est pas un problème.** Le LiDAR Shom annonce une erreur verticale sous 40 cm à 95 % (E, voir `lagon.md`), plus de dix fois ce pas.
- **Rendu : c'en est un sur le plat.** À 35 mm de pas sur une grille de 1 m, une rue à 1 % forme une marche tous les 3,5 m, et l'inclinaison locale peut être fausse de 2,0°. Cela se verra sur un quai ou une chaussée mouillée. À 8,5 mm, l'écart tombe à 0,5°.
- Un mesh en tuiles locales de 500 m n'a pas cette limite : la position en flottants 32 bits y est exacte à mieux que 0,1 mm. Nanite requantifie ensuite les positions, avec un réglage de précision à fixer par script (M).

### 4.2 Taille des données (C)

| Grille | Échantillons, 1 045 km² | Triangles, grille pleine |
|---|---|---|
| 1 m | 1 045 millions | 2,1 milliards |
| 2 m | 261 millions | 522 millions |
| 5 m | 42 millions | 84 millions |

Pilote de 12,3 km² à 1 m : environ 25 millions de triangles, en 56 tuiles de 500 m. Avec 14,4 octets par triangle Nanite (chiffre d'Epic, M), cela ferait 0,3 Gio pour le pilote, mais 28 Gio pour toute l'île à 1 m. **Il faut une triangulation adaptative**, dense seulement là où la source l'est.

### 4.3 Limites du Landscape

- Jusqu'à 8129 × 8129 selon les tailles recommandées ; 32 × 32 composants au plus dans l'outil de création (E, [doc](https://dev.epicgames.com/documentation/unreal-engine/creating-landscapes-in-unreal-engine) et forum). Cela couvre 8,1 km à 1 m.
- Au-delà, avec World Partition : 16321 au plus avec Edit Layers et environ 32k sans, d'après des utilisateurs de la 5.1 et 5.2 (E, [fil](https://forums.unrealengine.com/t/ue5-world-partition-massive-map-sizes/510107)). À revérifier en 5.8.
- L'automatisation est récente : les notes 5.9 mentionnent un sous-système de script pour Landscape, classé expérimental (E).

### 4.4 Le nouveau venu : Mesh Terrain

- Apparu en 5.8, **expérimental** : vrai terrain 3D, avec surplombs et grottes, fondé sur Mesh Partition et World Partition (E, [annonce](https://x.com/UnrealEngine/status/2067249231887225179)).
- Réponse d'Epic sur son forum, d'après l'extrait : Mesh Terrain est vu comme la suite des outils de type paysage. Landscape continue surtout en mode support, et il reste beaucoup de travail avant la parité (E, [fil](https://forums.unrealengine.com/t/clarification-on-the-direction-of-landscape-vs-mesh-terrain/2737463)).
- Aucune sortie d'expérimental trouvée dans la 5.9.
- **Conséquence (D)** : trop tôt pour un débutant. Mais la direction d'Epic va vers le mesh, ce qui conforte des tuiles de mesh. À réévaluer en phase 3.

**Nanite Tessellation** : option de matériau depuis la 5.5, corrections de trous en 5.9, statut exact non trouvé (E). À réserver au détail décoratif : le déplacement ne doit jamais changer l'altitude annoncée au clic (D).

### 4.5 Comparatif

| Critère | Landscape | **Tuiles de mesh Nanite** | Cesium for Unreal |
|---|---|---|---|
| Exactitude verticale | Pas de 35 mm, ou 8,5 mm pour le pilote isolé | Meilleure ; précision Nanite à régler | Bonne, dépend du tuilage |
| Quais, murs, falaises | Un seul Z par point : quai étalé sur 1 m | **Arêtes exactes, surplombs possibles** | Possibles en 3D Tiles |
| Couture terre/lagon | Aucune si la grille est fusionnée avant | **Aucune : même surface** | Aucune si fusionné avant |
| Raccord LiDAR fin et relief 2013 grossier | Délicat entre deux Landscapes de résolutions différentes | **Résolu par le script, sommets partagés** | Géré par les niveaux de détail |
| Performances | Bonnes et éprouvées ; option Nanite | Bonnes ; streaming par World Partition | Pas de Nanite au journal des versions (L) |
| Lumen et ombres | Bien pris en charge | Bien ; prévoir le lancer de rayons matériel (M) | Plus limité (M) |
| Végétation PCG | Le plus simple | Possible sur mesh ; positions calculées hors moteur | Peu intégré (M) |
| Travail manuel | Import guidé, peu scriptable | **Presque nul, tout est scripté** | Faible |
| Difficulté pour un débutant | **La plus faible, nombreux tutoriels** | Moyenne, portée par les scripts | Moyenne |
| .exe hors ligne | Oui | Oui | À prouver, voir ci-dessous |
| Réutilisation web | Non | **Oui, glTF** | Oui, 3D Tiles |
| Dépendance à un tiers | Aucune | Aucune | Forte, retard sur les versions d'Unreal |
| Licence | EULA Unreal | EULA Unreal | Plugin libre ; Cesium ion soumis à conditions |

**Cesium hors ligne.**
- Le plugin accepte les adresses `file:///` depuis la 2.0.0 (L, [journal](https://raw.githubusercontent.com/CesiumGS/cesium-unreal/HEAD/CHANGES.md)).
- Pour le relief quantized-mesh, les sources se contredisent : l'équipe Cesium disait qu'il faut un serveur, même local ; un utilisateur montre un `file:///…/layer.json` (E, [fil 1](https://community.cesium.com/t/how-to-load-maps-offline/12832), [fil 2](https://community.cesium.com/t/how-to-use-terrain-files-in-cesium-for-unreal/40579)).
- Les 3D Tiles locales sont donc la piste la plus sûre.

### 4.6 Recommandation (D)

**Tuiles de mesh Nanite de 500 m, générées en Python à partir d'un seul modèle terre et lagon fusionné.**

Pourquoi :
1. La priorité 1 est l'exactitude, et le port de Papeete est fait d'arêtes verticales qu'une grille ne sait pas représenter.
2. La règle « sans couture » est tenue par construction, y compris entre les reliefs 2013 et 2015.
3. Tout est rejouable et indépendant du moteur, comme le brief le demande.

Risques, tous à tester :
- fissures entre tuiles à distance : sommets de bord identiques, plus une petite jupe ;
- pas d'herbe automatique comme sur Landscape : la remplacer par PCG ;
- collisions lourdes : mesh de collision simplifié et mesuré.

**Test de départage, au début de la phase 1, sur 1 km² (port et front de mer) :**

| Mesure | Seuil pour garder le mesh |
|---|---|
| Écart entre altitude au clic et GeoTIFF, 1 000 points | Écart moyen quadratique sous 2 cm, maximum sous 10 cm hors arêtes |
| Coût GPU face au Landscape | Pas plus de 1 ms de plus |
| Fissures visibles, du ciel à la rue | Aucune |
| Mode piéton | Pas de chute ni de blocage |

En cas d'échec : Landscape pour le pilote, avec sa propre plage Z (pas de 8,5 mm).

---

## 5. Repère et précision

### 5.1 Plan ou globe rond (C, rayon local 6 360,6 km)

| Distance | Chute due à la courbure | Avec réfraction moyenne | Décalage à l'écran (2560 px, champ de 90°) |
|---|---|---|---|
| 1,85 km (demi-pilote) | 0,27 m | | négligeable |
| **17 km (Moorea)** | **22,7 m** | 19,8 m | 1,7 px |
| 30 km | 70,7 m | 61,6 m | |
| **60 km** | **283 m** | 246 m | 6 px |

- **Moorea** : 22,7 m, c'est 1,9 % de la hauteur de son sommet (1 207 m, M). Depuis la plage, œil à 2 m, les 11 premiers mètres du rivage devraient être cachés. Personne ne le remarquera.
- **L'horizon marin, lui, se voit de haut.** Il devrait s'abaisser de 0,72° à 500 m d'altitude (16 px) et de 1,24° à 1 500 m (28 px). Remède : une mer lointaine courbée, purement visuelle, au-delà de 30 km. Les altitudes affichées restent celles du plan (D).

**Recommandation : plan, EPSG:3297.** Le plugin GeoReferencing gère un CRS projeté, un CRS géographique et le mode planète plate ou ronde (E, [doc](https://dev.epicgames.com/documentation/unreal-engine/georeferencing-a-level-in-unreal-engine)).

### 5.2 Deux pièges de l'EPSG:3297 (C, pyproj 3.8.0)

| Lieu | Facteur d'échelle | Convergence |
|---|---|---|
| Papeete | 1,000519 | 0,774° |
| Moorea | 1,000716 | 0,853° |
| Presqu'île, est | 1,000230 | 0,651° |

1. **« Échelle 1:1 » vaut pour la grille, pas pour le sol.** Une distance mesurée dans la scène est trop longue d'environ 0,052 % à Papeete : 1,9 m sur les 3,7 km du pilote, 8,8 m sur 17 km. À corriger dans l'outil de mesure ou à écrire dans l'application.
2. **Le nord de la grille n'est pas le nord géographique.** Le soleil et la boussole doivent être tournés de 0,774° à Papeete.

### 5.3 Origine et flottants

- Les grandes coordonnées (LWC) utilisent des flottants 64 bits côté moteur (M). Le GPU travaille en 32 bits : à 60 km, le pas y est de 5 mm (C). Donc **sommets toujours locaux à leur tuile**, jamais en coordonnées absolues.
- Origine proposée : **E 227 000, N 8 059 000**, Z = 0 au zéro NGPF. Le pilote va de (225 590 ; 8 057 178) à (229 263 ; 8 060 550). Moorea tombe à environ -27 km et la presqu'île à +47 km.
- Unreal inverse l'axe Y (nord) par rapport au SIG. GeoReferencing s'en charge (E). Les scripts qui écrivent des glTF doivent faire de même : contrôle par trois points connus.

---

## 6. Bâtiments

### 6.1 Pourquoi pas un asset par bâtiment

75 000 bâtiments, à un asset et un acteur chacun, font environ **150 000 fichiers** (C). L'éditeur, Git et l'import deviennent pénibles (D). En triangles, c'est léger : 75 000 × 300 = 22,5 millions (C).

**Choix (D) :** un mesh Nanite par tuile de 200 m, soit environ 310 tuiles pour le pilote (C). Les bâtiments repères restent des assets séparés.

### 6.2 Attributs et clic

- **Ne pas compter sur les `extras` du glTF.** D'après un fil Epic, l'importeur Interchange les ajoute comme attributs du nœud de scène, et il faut un pipeline maison pour les exploiter. Un utilisateur ne les retrouvait pas dans l'éditeur (E, [fil 1](https://forums.unrealengine.com/t/gltf-extensions-with-custom-interchange-pipelines-translators/2613514), [fil 2](https://forums.unrealengine.com/t/missing-gltf-extras-user-meta-data-tags-in-detals-window-when-importing-with-gltf-datasmith-importer/785784)).
- **Table à part** : `id_source`, `hauteur`, `source_hauteur`, `z_sol`, `z_toit`, emprise, tuile. Générée depuis le GeoPackage et embarquée dans le .exe.
- **Au clic** : un rayon donne le point touché, puis une recherche spatiale trouve le polygone. Cette méthode ne dépend pas de l'ordre des triangles, que Nanite peut modifier dans son mesh simplifié.
- Contrôle automatique : cliquer par script au centre de chaque toit et vérifier l'identifiant retrouvé.

### 6.3 Import et organisation

- **Import** : script Python avec Interchange, pris en charge pour glTF, FBX et USD (E, [doc](https://dev.epicgames.com/documentation/unreal-engine/importing-gltf-files-into-unreal-engine)). glTF d'abord, car il sert aussi au web. USD reste une option pour des scènes complètes.
- **Data Layers** : terrain, bâti générique, bâti repère, végétation, mobilier, nuit.
- **HLOD** : inutile sur le pilote de 3,7 km (D), utile pour l'île. Construction en ligne de commande (E, [référence](https://dev.epicgames.com/documentation/unreal-engine/world-partition-builder-commandlet-reference)) :
  ```
  UnrealEditor-Cmd.exe Tahiti3D.uproject /Game/Maps/Tahiti -run=WorldPartitionBuilderCommandlet -AllowCommandletRendering -builder=WorldPartitionHLODsBuilder
  ```

### 6.4 L'alternative Cesium 3D Tiles

- La lecture d'attributs au clic est native : `GetPropertyTableValuesFromHit` renvoie les valeurs de l'objet touché (L, [code source](https://raw.githubusercontent.com/CesiumGS/cesium-unreal/main/Source/CesiumRuntime/Public/CesiumMetadataPickingBlueprintLibrary.h)).
- Contre : pas de Nanite au journal, intégration plus faible aux matériaux et à PCG, dépendance de version.
- **Verdict (D)** : à garder pour la version web avec CesiumJS, à partir du même GeoPackage. Pas dans le .exe.

---

## 7. Automatisation depuis Claude Code

### 7.1 Quel outil pour quoi (D)

| Outil | Usage | Limites |
|---|---|---|
| **Python hors Unreal** (GDAL, PDAL) | Fusion du relief, meshes, tables, contrôles | Aucune : c'est le cœur du projet |
| **Python dans l'éditeur**, sans fenêtre | Import en lot, matériaux, placement | Éditeur seulement, absent du .exe (M) |
| **Unreal MCP** | Inspecter, corriger, capturer, compiler en direct | Expérimental, éditeur ouvert |
| **C++** | Caméra, piéton, clic, interface, soleil | Compilation |
| **Remote Control API** | Repli si MCP manque d'un outil (M) | À activer, usage local |
| **RunUAT** | Construire le .exe | Journal long à lire |

### 7.2 Le serveur MCP officiel

- Il existe : plugin **Unreal MCP** d'Epic, depuis la 5.8, expérimental, local seulement (E, [guide](https://voyager.so/blog/unreal-engine-mcp)). Des centaines d'outils en plus de 30 groupes : acteurs, matériaux, Blueprints, tests, compilation (L, documentation du plugin compagnon).
- Les serveurs communautaires, comme `chongdashu/unreal-mcp`, sont distincts et désormais inutiles ici.

Limites écrites par Epic (L, même dépôt, `SKILL.md` et `operations.md`) :
- les modifications ne sont **pas toujours annulables** : sauvegarder avant et après chaque lot ;
- les appels se bloquent ou échouent pendant une compilation ou un chargement ;
- la création d'assets se comporte autrement pendant Play-in-Editor ;
- certains outils signalent un échec sans lever d'erreur : lire chaque retour ;
- deux éditeurs sur le même port envoient le client vers le mauvais.

**Règle proposée (D) :** tout ce qui doit être refait passe par un script versionné. MCP sert à explorer et à vérifier, jamais comme seule trace d'une étape.

### 7.3 Script sans fenêtre (syntaxe M, à tester)

```
"C:\Program Files\Epic Games\UE_5.8\Engine\Binaries\Win64\UnrealEditor-Cmd.exe" D:\Tahiti3D\Tahiti3D.uproject -run=pythonscript -script="D:\Tahiti3D\scripts\import_tuiles.py" -unattended
```

### 7.4 Construire le .exe (syntaxe M, à tester)

```
"C:\Program Files\Epic Games\UE_5.8\Engine\Build\BatchFiles\RunUAT.bat" BuildCookRun -project="D:\Tahiti3D\Tahiti3D.uproject" -noP4 -utf8output -platform=Win64 -clientconfig=Shipping -build -cook -stage -pak -archive -archivedirectory="D:\Builds\phase1"
```

- La commande exacte de la version installée s'affiche dans l'Output Log après un premier empaquetage par le menu Platforms > Windows : la recopier.
- Construire un .exe **chaque semaine**, pas en fin de phase : certaines erreurs n'apparaissent que hors éditeur.
- Pièges classiques : table d'attributs ou base PROJ oubliée dans le .exe, code éditeur appelé à l'exécution.

---

## 8. Chaîne de production proposée (D)

```
1. Données brutes        data/ (hors Git), empreinte et licence notées
2. Fusion du relief      GDAL/PDAL -> un GeoTIFF terre + lagon, EPSG:3297, NGPF
3. Contrôle              points cotés -> docs/precision.md
4. Maillage              triangulation adaptative + arêtes des quais -> glTF 500 m
5. Bâtiments             polygones + hauteurs -> glTF 200 m + table d'attributs
6. Végétation            arbres du LiDAR sursol -> table de points -> PCG
7. Import Unreal         Python sans fenêtre, World Partition, Data Layers
8. Contrôle en scène     altitude et identifiant relus par script
9. Construction          RunUAT -> .exe, mesure des performances, archivage
```

Les étapes 1 à 6 ne dépendent pas d'Unreal. Elles servent aussi à la version web et peuvent démarrer avant l'installation du moteur.

---

## 9. Rendu et budget pour 60 ips

### 9.1 Chiffres publiés trouvés

| Fait | Preuve |
|---|---|
| Lumen vise 8 ms (30 ips) et **4 ms (60 ips)** sur console, à 1080p internes | E, [guide Epic](https://dev.epicgames.com/documentation/unreal-engine/lumen-performance-guide-for-unreal-engine) |
| Fortnite chapitre 4 : Lumen tenu dans 4 ms en moyenne | E, [Epic](https://www.unrealengine.com/en-US/tech-blog/lumen-brings-real-time-global-illumination-to-fortnite-battle-royale-chapter-4) |
| « Lumen Lite » (5.8, qualité Medium) : deux fois plus rapide que High | E, [Tom Looman](https://tomlooman.com/unreal-engine-5-8-performance-highlights/) |
| MegaLights : jusqu'à +50 % sur RTX 4080 en 1440p et 4K, démo Dark Ruins, UE 5.5 | E, [Wccftech](https://wccftech.com/unreal-engine-5-5-megalights-performance-improvements/) |
| MegaLights passé « Production-Ready » en 5.8 | E, source secondaire : [iRendering](https://irendering.net/unreal-engine-5-9-rendering/) |
| Démo The Witcher 4 : 60 ips avec lancer de rayons sur PS5 de base, Nanite Foliage | E, [PC Gamer](https://www.pcgamer.com/hardware/the-witcher-4s-leafy-glory-is-all-down-to-epics-nanite-foliage-and-largely-so-is-the-fact-it-can-run-ray-traced-at-60-fps-on-a-lowly-ps5/). Démo préparée par des experts |
| Nanite Foliage et son vent dynamique : **expérimentaux**, à ne pas livrer | E, [page Epic](https://dev.epicgames.com/documentation/unreal-engine/experimental-features), non datée |

**Aucune mesure publiée trouvée pour une RTX 4080 Super à 1440p en 5.8 ou 5.9 sur un monde ouvert.** Le budget ci-dessous est un point de départ, pas une prévision.

### 9.2 Budget de départ (D, total C)

60 ips = 16,67 ms par image. Rendu interne DLSS Qualité : 1707 × 960.

| Poste | Cible |
|---|---|
| Nanite et passe de base | 3,0 ms |
| Ombres virtuelles (VSM) | 2,5 ms |
| Lumen, éclairage et reflets | 4,0 ms |
| Ciel et nuages volumétriques | 1,5 ms |
| Océan et lagon | 1,5 ms |
| Lumières directes ou MegaLights | 1,0 ms |
| DLSS | 1,0 ms |
| Post-traitement et interface | 1,0 ms |
| **Total** | **15,5 ms, soit 1,2 ms de marge** |

**La marge est mince.** Postes les plus menaçants : végétation dense en mouvement (ombres), nuages volumétriques, vue rasante sur toute la ville.

Leviers, dans l'ordre : DLSS Équilibré, Lumen Medium, nuages allégés, distance des ombres, densité de végétation. La génération d'images de DLSS ne doit pas servir à valider le critère des 60 ips (D).

Mesure : `stat unit`, `stat gpu`, Unreal Insights, sur le .exe et non dans l'éditeur, depuis cinq points de vue fixes.

### 9.3 Gaussian splatting pour les bâtiments repères : non

- Les splats natifs de la 5.9 sont expérimentaux et désactivés par défaut. Ils ne sont **pas éclairés** par la scène et n'écrivent pas la profondeur (E, [référence Epic](https://dev.epicgames.com/documentation/unreal-engine/gaussian-splats-technical-reference-in-unreal-engine?lang=en-US)).
- L'éclairage figé contredit le cycle jour/nuit. GaussFX ré-éclaire en 5.8, mais reste jeune.
- Pas de collision : il faut un mesh en plus (E).
- Il faut des centaines de photos par bâtiment, avec les droits et sans visages ni plaques. Elles n'existent pas aujourd'hui.
- **À la place** : modélisation à partir de l'emprise, des hauteurs et de photos, ou photogrammétrie convertie en mesh si une séance photo a lieu sur place. Un splat peut servir de référence pour modéliser.

---

## 10. Licences

### 10.1 Unreal Engine

Contrat en vigueur daté du 10/12/2026 (E, [EULA](https://www.unrealengine.com/eula/unrealengine), [journal des changements](https://www.unrealengine.com/eula-change-log/unreal), [article Epic](https://www.unrealengine.com/news/whats-changing-in-the-unreal-engine-eula-with-5-9)).

| Question | Réponse |
|---|---|
| Coût pour ce projet | **Gratuit** s'il est distribué gratuitement ou rapporte peu |
| Redevance | 5 % au-delà de 1 M$ de revenus bruts cumulés du produit |
| Application non-jeu | Redevance aussi, si elle est cédée à des tiers et utilise le moteur à l'exécution (E, [Epic, 2024](https://www.unrealengine.com/blog/we-are-updating-unreal-engine-twinmotion-and-realitycapture-pricing-in-late-april?lang=en-US)) |
| Abonnement par poste | Seuil relevé de 1 M$ à **10 M$** de chiffre d'affaires. L'exemption des films et images ne couvre pas un jumeau numérique interactif |
| Agents IA | **Autorisés explicitement**, sans poste supplémentaire. Vous répondez de leurs actes (section 8(e)) |

Non établi : si le nouveau contrat s'applique tel quel à un projet en 5.8. À lire à l'installation, c'est à vous de l'accepter.

### 10.2 Contenus

- **Megascans** : bibliothèque annoncée gratuite sur Fab le 05/11/2026 (E, [article](https://indietooling.com/posts/megascans-free-fab-again)). Lire la licence affichée sur chaque fiche.
- **Fab, licence Standard** : deux paliers, Personal sous 100 000 $ de revenus annuels et Professional au-dessus, avec les mêmes droits. Usage hors Unreal permis, revente ou don de l'asset seul interdits (E).
- Ne pas pousser ces fichiers dans un dépôt public : ce serait les diffuser isolément (D, voir `rue.md`).

### 10.3 Cesium

- Cesium ion Community : gratuit pour un usage individuel non commercial, 10 Go de stockage. Offre commerciale vers 149 $ par mois (E, [tarifs](https://cesium.com/platform/cesium-ion/pricing/) et sites tiers).
- Hébergement local : pas besoin de Cesium ion si vous produisez vos propres tuiles. Plugin sous Apache 2.0 (M).

---

## 11. Git et Git LFS

| Élément | Valeur | Preuve |
|---|---|---|
| Stockage gratuit | **10 Gio** | L, [variables de la doc GitHub](https://raw.githubusercontent.com/github/docs/main/data/variables/large_files.yml) |
| Bande passante gratuite | **10 Gio par mois**, téléchargements seulement | L et E |
| Fichier maximal | 2 Gio en LFS, 100 Mio en Git simple | L |
| Dépassement | 0,07 $ par Gio et par mois de stockage, 0,0875 $ par Gio téléchargé | E, [doc](https://docs.github.com/en/billing/concepts/product-billing/git-lfs) |
| Budget à 0 $ | LFS bloqué jusqu'au mois suivant | L, [doc](https://raw.githubusercontent.com/github/docs/main/content/billing/concepts/product-billing/git-lfs.md) |

**Ce que cela implique (C) :**
- Un projet de 40 Gio ne tient pas dans l'offre gratuite, et un seul clone complet consomme quatre mois de bande passante gratuite.
- LFS garde **chaque version**. Des tuiles de 10 Gio régénérées dix fois occupent 100 Gio, soit 6,30 $ par mois.
- Payer reste abordable : 50 Gio stockés coûtent environ 2,80 $ par mois.

**Recommandation (D) :**
1. **Un dépôt séparé et privé** pour Tahiti. Le dossier est aujourd'hui dans le dépôt `jobboard`, sans rapport avec lui.
2. **Dans Git** : scripts, C++, configuration, documentation.
3. **Dans LFS** : seulement ce qui est fait à la main (bâtiments repères, matériaux, cartes).
4. **Hors Git** : données brutes, tuiles générées, Megascans, `Saved/`, `Intermediate/`, `DerivedDataCache/`, `Binaries/`, .exe. Un manifeste avec empreintes permet de tout reconstruire.
5. **Sauvegarde** de ces fichiers sur un disque externe : Git ne les protège pas.

---

## 12. Risques

| Risque | Gravité | Parade |
|---|---|---|
| 60 ips non tenus avec la végétation | Forte | Budget dès le pilote, mesure à chaque ajout, leviers du § 9.2 |
| Fissures ou collisions des tuiles de mesh | Moyenne | Test de départage du § 4.6, repli Landscape |
| Nanite Foliage encore expérimental | Moyenne | Feuillage Nanite classique d'abord |
| Plugin Water expérimental, prévu pour Landscape (M) | Moyenne | Matériau d'eau propre au projet, voir `lagon.md` |
| 32 Go de RAM saturés à la construction | Moyenne | Traitement par tuiles, éditeur seul ouvert |
| MCP modifie ou casse des assets | Moyenne | Commit avant chaque session, scripts pour tout ce qui se refait |
| Passage à UE 6 | Faible à court terme | Logique en C++, données hors moteur |

## 13. Ce qui reste incertain

1. Statut exact en 5.8 et 5.9 de Nanite Foliage, Nanite Tessellation, PCG, Sun Position, Landmass et GeoReferencing.
2. Tableau Visual Studio et SDK propre à la **5.8**, et disponibilité actuelle de VS 2022 au téléchargement.
3. Taille réelle du moteur sur disque.
4. Taille maximale du Landscape avec World Partition en 5.8.
5. Lecture d'un relief quantized-mesh depuis le disque dans un .exe Cesium.
6. Portée du nouvel EULA pour un projet en 5.8.
7. Performances réelles : rien ne remplace une mesure sur le PC.
8. État des plugins de splats XScene et PlayCanvas.

**Pour lever les points 1 à 6 depuis le cloud**, autoriser la lecture de : `dev.epicgames.com`, `forums.unrealengine.com`, `www.unrealengine.com`, `developer.nvidia.com`, `community.cesium.com`. Sinon, les pages sont lisibles directement depuis votre PC.

---

## Annexe A. Calculs

```python
import math
# Pas vertical 16 bits
for lo, hi in ((0,2241), (-60,0), (-60,2241), (-100,2300), (-60,500)):
    r = hi - lo
    print(lo, hi, r/65535*1000, "mm ; échelle Z", r*100/512)
# -> 34,20 / 0,92 / 35,11 / 36,62 / 8,55 mm

# Fausse inclinaison entre deux sommets voisins à 1 m
print(math.degrees(math.atan(0.03516)), math.degrees(math.atan(0.00855)))   # 2,01° et 0,49°

# Courbure : rayon = racine(M*N) à la latitude -17,54 sur GRS80 = 6 360 620 m
R = 6360620
for d in (1850, 17000, 30000, 60000):
    print(d, d*d/2/R, d*d/2/R*(1-0.13))      # 0,27 / 22,7 / 70,7 / 283,0 m
for h in (500, 1500):
    print(h, math.degrees(math.sqrt(2*h/R)))  # 0,72° et 1,24°
pixel = math.degrees(2*math.tan(math.radians(45))/2560)   # 0,0448° au centre
print(math.degrees(17000/2/R)/pixel, math.degrees(60000/2/R)/pixel)   # 1,7 et 6,0 px

# Partie cachée à 17 km, oeil à 2 m
print((17000 - math.sqrt(2*R*2))**2/2/R)     # 11,2 m

# Pas d'un flottant 32 bits, en cm, à 60 km
print(2.0**(math.floor(math.log2(60000*100)) - 23)*10, "mm")   # 5 mm

# Triangles : 2 par maille
print(2*1045e6/1e9, "milliards à 1 m ;", 2*12.34e6/1e6, "millions pour le pilote")
print(2*1045e6*14.4/2**30, "Gio")            # 28 Gio

# Git LFS
print((100-10)*0.07, (50-10)*0.07)           # 6,30 $ et 2,80 $ par mois
```

Facteurs d'échelle, convergences et coordonnées du pilote : `pyproj.Proj("EPSG:3297").get_factors(lon, lat)` et transformation EPSG:4687 vers EPSG:3297.
