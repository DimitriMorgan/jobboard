# Journal

## Phase 2 : le réalisme (commencée le 23/12/2026)

**Accord.** « je veux le rendu le plus réaliste base toi sur tout ce que tu peux recup pour obtenir le meilleur rendu » (23/12/2026).

**Fait au 28/12/2026.** `G:\Tahiti3D\ue\phase2\Windows\Tahiti3D.exe`, 3,38 Go. Mer et lagon, montagnes, nuages, arbres, rues, port, marina, quais, façades en
relief, intérieurs derrière les vitres, enseignes, herbe, monuments, ponts, villes voisines, passants, circulation, feux tricolores, heure du jour et nuit éclairée.
Ce qui est mesuré et ce qui est déduit : [`habillage.md`](habillage.md).

| Contrôle sur ce .exe (28/12/2026) | Résultat |
|---|---|
| Altitude, 1 000 points | Hors parois, inchangée : RMSE de 2,8 cm, 17 cm au pire. Près des parois, 22 cm à cause d'un seul point, sur l'arête du quai de la marina (3,5 m d'écart pour 6 m de chute) ; sans lui, comme avant. Unreal n'ajoute rien de mesurable |
| Clic, 9 174 toits | 9 149 retrouvés. Pour les 25 autres, un autre bâtiment répond, ou aucun |
| Marche, 35 départs | Aucune chute, aucun arrêt sans obstacle. 5 départs sur 40 sans place libre |
| Fluidité, 2560 × 1440, RTX 4080 Super, 7 vues de l'application, 8 s chacune | 90 images par seconde, la limite de l'application ; 99 % des images en moins de 11,2 ms, la pire en 14 ms, aucun à-coup. Carte graphique : 7,0 à 8,3 ms |
| Les 47 vues de `vues.json`, passants et voitures compris | 90 images par seconde ; 99 % sous 11,4 ms, la pire en 15 ms (mesure de 2 s par vue) |
| Clarté, 5 vues comparées aux photos de rue hors contre-jour | Médiane de 107 sur la maquette, 111 sur les photos |

Détail : [`controle_unreal.json`](rapports/controle_unreal.json), [`images_seconde.json`](rapports/images_seconde.json).

**Limite à 90 images par seconde.** Mesuré sur le .exe du 27/12. Sans limite, la carte graphique se sature et, dans les trois vues lointaines, une image sur trente dépasse 20 ms, jusqu'à 155 ms, PC au calme. À 120, il en reste
8 sur 6 695, 22 ms au pire. À 90, 9 images sur 5 017 dépassent deux fois la durée normale, 44 ms au pire ; à 60, une seule. Un .exe de la phase 1, dans le même mode, n'en a aucune : c'est bien la ville d'aujourd'hui qui sature la carte.
L'application s'arrête donc à 90 (`TahitiControleur.cpp` ; dans `DefaultEngine.ini`, Unreal la remettait à zéro au démarrage). `62_controle_unreal.py … --reglages=t.MaxFPS=0` mesure sans la limite.

**Ce qui se voit encore, du plus au moins visible.**
1. Façades déduites pour presque tous les bâtiments : aucune photo libre pour eux. Il faut des photos de rue (Mapillary, ou les tiennes dans `refs/`).
2. Couleur des petits toits trop grise : un pixel du satellite fait 10 m. Il faut la photo aérienne du Pays (message 1 de `mails.md`).
3. Ville de 2015 : les bâtiments plus récents manquent.
4. Marches de plus de 35 cm en travers de la chaussée à 137 endroits, à la couture entre le laser et la BD carto. Non corrigées : il faut refaire le relief et tout ce qui est posé dessus.
5. Environ 3 000 voitures vues par le laser sont derrière la bordure, sur un trottoir déduit.
6. De près : feuilles anguleuses au-dessus de 6,50 m, grandes terrasses nues, tirets sur certaines tôles claires vues de loin, quelques feuilles à travers un mur.
7. Passants : 17 modèles, des sosies se croisent.

**Pas fait.** Le .exe n'a tourné que sur ce PC.

**Prochaine étape.** Essai du .exe par l'utilisateur. Puis les marches de la chaussée, qui demandent un recalcul complet. Phase 3 sur accord explicite seulement.

**Trouvé en ouvrant la phase.**
- Les points LiDAR ont gardé leur brillance. Tramée à 50 cm, elle montre marquages, places de parking, toits et arbres : une photo grise du sol, sous
  licence ouverte. La végétation y est sombre et la tôle claire, comme à l'œil.
- Photos aériennes du Pays : celle de 2004 (`MOS_IDV_THT_2004_0`, 20 cm) couvre tout le pilote et ne vient pas d'un satellite. La page de la cellule
  Topographie annonce ses mosaïques aériennes gratuites et ses données en CC BY 4.0, mais aucun téléchargement n'existe, et l'arrêté cité (501 CM de 2018) a été
  remplacé en 2024 (275 CM, texte non lu). À demander : message 1 de `mails.md`.
- La couche du WMTS Te Fenua s'intitule « Images satellites » : elle reste exclue.

**Boucle par carrés, premier passage : le centre-ville (24/12/2026).** Quatre photos par carré de 512 m (`62_controle_unreal.py --carres=3_3,…`), les
plus gros défauts, corrections, nouvelles photos.

| Défaut vu | Correction |
|---|---|
| Parcs et cours noirs | La photo satellite mélange herbe et béton sur 10 m : on rend à chacun sa couleur, lue sur la photo (`37`) |
| Trottoirs boueux | Pavés rouges ou gris du centre, comme sur les photos (`70`, `ue/sol.py`) |
| Terre-pleins nus | 127 bandes plantées (`76`, `78`) |
| Troncs coupés net, fruits fluo, feuilles à facettes | Modèles d'arbres refaits (`75`), nervures et écorce (`ue/vegetation.py`) |
| Auvents turquoise, liseré blanc le long des rues, bordures finissant en bloc coupé | Couleurs sobres (`81`), liseré effacé de près, bouts abaissés (`78`) |
| Peu de lignes blanches, ni potelets ni câbles | Traits discontinus, potelets jaunes, lignes aériennes (`78`, `79`) |
| Mairie et Vaima quelconques | Modelés sur les points laser et des photos libres (`80`) |
| Toits nus | Climatiseurs et édicules relevés au laser (`82`) |
| **35 immeubles à la mauvaise hauteur, de 3 à 18 m** | Erreur de la phase 1, trouvée en comparant toits et laser. Règle corrigée (`33`), voir [`precision.md`](precision.md) |

**Second passage : comparaison avec les vraies rues (24/12/2026).** 930 vues de rue libres (Panoramax, CC BY-SA 4.0), prises à 1 à 3 m près : on place la
caméra de la maquette au même endroit, et `45_facades.py comparer` met les deux images côte à côte. Aucun pixel n'entre dans la maquette.

| Défaut vu | Correction |
|---|---|
| Façades tirées au sort sur le boulevard Pomare et l'avenue du Prince Hinoi | 54 immeubles : étages, type de façade et couleurs lus sur les photos (`45`, `33`, `ue/bati.py`) |
| Deux étages géants au Fare Tony au lieu de six | Étages comptés mur par mur, pas immeuble par immeuble (`33`) |
| Temple de Paofai quelconque | Modelé sur les points laser et les photos (`80`) |
| Lanternes noires de 4,7 m | Blanches, 8,4 m, au milieu des terre-pleins (`77`, `79`) |
| Pelouses et massifs sur les terre-pleins du boulevard | Terre nue et haute bordure de béton ; herbe sèche ailleurs (`70`, `76`, `78`) |
| Trémie du boulevard sans murs ni tunnel | Murs, muret central et bouches, posés sur le relief laser (`80`) |
| Trottoirs sans barrières | 325 barrières blanches croisées (`77`, `79`) |
| Rues qui plongent dans la rivière sous chaque pont : le relief ne garde que le sol | 18 tabliers, viaduc de l'ouest compris, à l'altitude vue par le laser ; lignes blanches lues au laser, bordures, voitures et lampadaires s'y posent (`84`, `maillage.py`) |
| Passerelle du boulevard absente | Treillis blanc, escalier et rampe, à leur place au laser (`84`) |
| Feux, bancs et bornes connus d'OpenStreetMap, absents | 125 objets, dans un fichier séparé (`83`) |
| Voitures en travers ou à contresens | En pleine chaussée, elles suivent l'axe et le sens de circulation (`79`) |
| Manguiers dont les feuilles touchent la chaussée | Au bord des rues, espèces au tronc dégagé, pied ramené hors de la chaussée (`76`) |
| Ombres deux à trois fois trop sombres | Ombres débouchées zone par zone, comme un appareil photo ; réglées sur les photos (`ue/ciel.py`) |
| Blancs jaunes l'après-midi, façades trop vives | Balance des blancs selon la hauteur du soleil, un quart de la saturation lue sur les photos retiré (`TahitiCiel.cpp`, `ue/bati.py`) |
| Troncs lisses, branches en tuyaux, feuilles en losange | Écorce photographiée (Poly Haven, CC0), branches qui prolongent la mère, feuilles arrondies (`38`, `75`) |
| Troncs de cocotiers plantés dans la chaussée ou contre un mur | Le laser donne la couronne : le pied se place à côté, du côté libre (`76`) |
| Pignon aveugle percé de fenêtres | Un mur peut avoir sa propre fiche ; un seul lu pour l'instant (`45`, `33`) |
| Lampadaires sur le trottoir de l'avenue du Prince Hinoi | Mâts à deux crosses au milieu des terre-pleins (`79`) |
| Photos et maquette décalées de quelques degrés | Appareil photo mesuré sur la passerelle, confirmé par la place du soleil sur 319 photos (`45`) |

**Troisième passage : tous les carrés (24/12/2026).** 51 carrés de 512 m sur 64, quatre vues chacun. Les treize autres sont en mer ou presque, sauf un, la montagne au sud (6_0), vu plus tard.

| Défaut vu | Correction |
|---|---|
| Rues des hauteurs penchées en travers comme le versant | Hors du laser, la chaussée prend l'altitude relevée par la BD carto et reste à plat (`30`), mesuré dans [`precision.md`](precision.md) |
| Grandes toiles noires au-dessus des arbres | Les câbles, réduits de loin en triangles géants par Nanite : ils en sont sortis (`ue/habillage.py`) |
| Trémie du boulevard inondée, un bateau dedans | Mer percée là où la terre passe dessous (`60`, `70`, `79`) |
| Route qui retombe dans l'eau à l'embouchure de la Papeava | Cinq ponts oubliés, trouvés en croisant rues, rivières et relief (`84`) |
| Voitures à plat dans les rues en pente, ou perchées sur un talus | Couchées sur la pente ; écartées si le sol est trop raide pour une voiture garée (`79`, `TahitiHabillage.cpp`) |
| Voitures qui se touchent, lampadaire à travers un pick-up, poteaux au ras de la chaussée | Gabarit vrai des modèles, mâts décalés (`79`) |
| Cuves du port avec des fenêtres et un toit chiffonné | 44 cuves et 16 réservoirs : tôle ou béton, sans ouverture ; 34 toits refaits en cône ou en dôme sur les points laser (`33`) |
| Façades au hasard hors du centre | 40 immeubles de plus lus sur les photos, 94 en tout, et 8 pignons (`45`) |
| Gare maritime, Assemblée, Présidence et Poste quelconques | Modelées sur les points laser et des photos libres (`86`) |
| Talus rocheux flous et étirés | Roche plaquée par le côté, à l'échelle de 7 m (`ue/sol.py`) |
| Troncs dressés sur un sol nu dans la forêt, feuilles de buisson de 40 cm | Sous-bois sous les couronnes, feuilles deux fois plus petites et plus nombreuses (`76`, `75`) |
| Récifs lisses comme de la pâte | Taches de corail plus petites que les pixels du satellite (`ue/sol.py`) |
| Pontons en dalles blanches nues | Lisse de bois, joints, pieux (`78`) |

**Quatrième passage : relecture de tous les carrés, à plusieurs (24/12/2026).** Des agents ont relu les images, d'autres ont corrigé les bâtiments, le sol et la forêt.

| Défaut vu | Correction |
|---|---|
| Bosses et creux de plus de 25 cm au milieu des rues | Le laser y gardait une voiture ou manquait de points : relief lissé dans l'axe des chaussées (`30`). Sur 634 km sondés, 295 bosses et 359 creux deviennent 132 et 173 ; les autres sont des ponts, des murs ou des talus |
| Toits percés par le terrain, fausses tours, pans dressés en lame | Le SHOM avait classé des toits entiers dans le sol, et roofer posait des pans sur des arbres : 1 214 toits repris sur le nuage brut (`31`, `33`). RMSE au contour relevé : 1,19 → 1,03 m |
| Un ferry de 80 m et deux voiliers sur un pont | Le laser y voyait le pont : rien ne flotte plus sur une chaussée ou un tablier (`79`) |
| Voitures l'une dans l'autre, ou à travers une clôture | Gabarit vrai de chaque modèle, contre les clôtures et contre les voisines (`79`) |
| Voiture à cheval sur le mur de la trémie ou sur une marche | Le sol doit être plan sous toute son emprise (`79`) |
| Vitres de voiture noires comme du plastique | Fausse profondeur : sièges, tableau de bord, volant, ciel vu au travers (`ue/habillage.py`) |
| Grand couloir vide au nord dans les nuages | Le motif se répétait en rangs : il est déformé à grande échelle (`ue/ciel.py`) |
| Mer violacée sous un ciel clair | Le reflet du ciel gardait la teinte donnée à la lumière du ciel : compensée (`ue/mer.py`) |
| Lignes blanches doublées, coins de rue en crochet | Un trait déduit s'efface près d'un trait mesuré ; coins arrondis à 4,5 m (`78`) |
| Ponts qui s'arrêtent avant la rive, bord bleuté | Tablier prolongé jusqu'à la vraie largeur de la rue, goudron dessous (`84`) |
| Quais percés de petites flaques de terrain et de brins d'herbe | La dalle passe au-dessus du relief, rien n'y pousse (`78`, `85`) |
| Pelouses en aplat | Vrais brins autour de la caméra, là où le sol est déjà de l'herbe (`85`, `TahitiHerbe.cpp`) |
| Forêt pâle et trouée vue du ciel, troncs dégagés dans la pente, fleurs en pentagone | Exposition plancher en vol, couronnes à l'aire mesurée, sous-étage, pieds ancrés, vrais hibiscus (`75`, `76`, `ue/vegetation.py`, `TahitiCiel.cpp`) |
| Feuilles jaune orangé à contre-jour | La lumière qui traverse une feuille prenait deux fois trop de rouge (`ue/vegetation.py`) |
| Lames d'herbe de cinq centimètres de large au bord des routes en pente | Les brins cachés se repliaient dans le mauvais repère : chaque sommet connaît maintenant la place exacte de son pied (`85`, `ue/herbe.py`) |
| Taches noires au pied des talus | La forme simplifiée du terrain, qui sert à la lumière indirecte, s'écarte de 1 m du vrai sol : les rayons partent 1 m plus haut (`DefaultEngine.ini`) |
| Grandes ombres anguleuses sans rien pour les faire | Calculées avant l'arrivée du relief fin, elles restaient figées : elles sont refaites dès qu'il est là (`DefaultEngine.ini`) |
| Eau en travers d'une chaussée | Le lit passe sous une dalle : l'eau n'est dessinée que là où le relief descend jusqu'à elle (`70`) |
| Rochers blancs à facettes | Blocs érodés, à la clarté du basalte, lichen et mousse (`78`) |
| Rues sous les arbres trop pâles | L'œil s'habitue à l'ombre, mais plus au point de brûler le trottoir au soleil (`TahitiCiel.cpp`). Les vues réglées sur les photos de 2019 ne bougent pas |
| Types de façade tirés d'un zonage sans licence affichée | Remplacé par la carte « mode d'occupation du sol », Licence Ouverte 2.0 (`36`, [`sources.md`](sources.md)) |

**Cinquième passage : seconde relecture de tous les carrés (24/12/2026, soir).** 177 vues neuves, relues par trois agents.

| Défaut vu | Correction |
|---|---|
| Ombres bleu marine sur le goudron, soleil haut | Bleu sur rouge jusqu'à 1,7 contre 0,8 à 1,1 sur les photos. Balance reprise dans les tons sombres, au sol seulement : 0,9 à 1,2 (`TahitiCiel.cpp`) |
| Portes et rideaux de fer en l'air dans la pente | Le pied de chaque mur est lu sur le relief : le rez-de-chaussée est le premier niveau hors de terre, une porte ne s'ouvre qu'au niveau du sol (`33`, `ue/bati.py`) |
| Véhicules à cheval sur la bordure ou couchés dans un talus | Décalés de 1,8 m au plus : 3 200 le sont, 1 075 restent à cheval faute de place. Dévers de plus de 7° : écartés (`79`) |
| 184 voitures dans des broussailles | Rien hors des rues là où la BD carto voit de la végétation (`79`) |
| Blocs de béton dans la trémie, dalle sur un pont, cimes d'arbres prises pour des bateaux | Un ouvrage se cherche en eau profonde, un bateau a une hauteur de bateau (`43`). 34 bateaux au lieu de 68 |
| Îlots de terre dans la rade | Pieds de ducs-d'albe restés dans le relief : 1 200 nœuds rendus au fond marin (`30`) |
| Rochers sur un pont, tiret plié, cocotier à la place d'un mât, tronc sur la bordure | Écartés (`78`, `76`) |
| Bordures et murs de soutènement en dents de scie, murets en vague sous un grillage droit | Pas de bordure au pied d'une paroi, crêtes lissées, murs en paliers (`78`) |
| Quais qui serpentent | Redressés à 50 cm près (`78`) |
| Terrain qui perce un tablier de pont | Le tablier passe 3 cm au-dessus, en pente douce (`84`) |
| Talus de sable contre les murs de la trémie | Chaussée à plat d'un mur à l'autre (`80`, `32`) |
| Talus flous ou gris-blanc, marche nette entre roche et trottoir | Détail à toutes les distances, teinte sans gris, transitions suivant le grain (`70`, `ue/sol.py`) |
| Bavures blanches sur la chaussée | Elles venaient de la photo et des échos bruts : de près, seuls les traits redessinés restent (`70`) |
| Feuilles trop grandes et anguleuses, cocotiers en marches d'escalier au pied creux | Tailles tirées des flores, folioles, pied enterré avec ses racines (`75`) |
| Voitures toutes neuves, à plaque vide | Plaques illisibles, poussière, rouille, phares à réflecteurs, trois modèles de plus, couleurs comptées sur les vues de rue (`77`, `ue/habillage.py`) |
| Tourelles de toit dans les arbres | 277 toits rabattus là où le laser ne voit pas de surface (`31`) |
| Branches à hauteur de pare-brise | 2,4 m libres au-dessus des chaussées : 24 plantes basses au lieu de 1 900 (`76`) |

**Sixième passage : troisième relecture, sur le .exe (nuit du 24 au 25/12/2026).** 177 vues, trois relecteurs. Net progrès, mais des défauts nouveaux, nés des corrections.

| Défaut vu | Correction |
|---|---|
| Trait gris à hauteur des yeux en travers des vitrines, il suit la caméra | Un signe perdu dans le calcul du retrait quand le regard est horizontal (`ue/bati.py`) |
| Flamboyants tout verts vus du ciel | Leurs fleurs, ramenées à leur vraie taille, se fondaient au loin : la couronne garde ses bouquets rouges (`ue/vegetation.py`) |
| Feuilles de flamboyant en triangles empilés | Sept ou neuf paires de pennes en fuseau (`75`) |
| Ombres du .exe encore un peu bleues, contrairement à l'essai dans l'éditeur | Tons sombres désaturés d'un quart en plus de la balance (`TahitiCiel.cpp`) |
| Image assombrie de moitié près d'un fourgon blanc | **Corrigé en partie** : exposition plafonnée (`TahitiCiel.cpp`), la rue y reste un peu sombre |
| Bouts de marche clairs sur les murs en paliers | Tranche à la couleur du mur (`78`) |
| Goudron qui monte sur le pied des talus | Aucune rue au-delà de 30° de pente (`ue/sol.py`) |
| Fond de la trémie bosselé | Sous le niveau de la mer, la matière y dessinait des coraux (`ue/sol.py`) |
| Clignotants en boule, camions et voitures penchés, cocotier dans la bordure, bosse à l'entrée d'un pont, trottoir cerné de noir | `77`, `79`, `76`, `32`, `ue/sol.py` |
| Feuillage jusqu'au sol sur les trottoirs | La règle des 2,4 m s'étend à 1,5 m du bord de chaussée (`76`) |

**Septième passage : du volume et des enseignes (25/12/2026).** Verdict de l'utilisateur sur le .exe : « de ce que j'ai vu ça a pas l'air très complet ni
réaliste ». Arrêt des petites retouches. Les trois manques les plus visibles d'abord : façades plates, ville trop propre, rien qui vive.

| Manque | Réponse |
|---|---|
| Façades : des boîtes avec des fenêtres dessinées | Avancées de toit, gouttières, balcons, nez de dalle, appuis, grilles, climatiseurs, posés sur les murs mesurés sans les bouger (`87`) |
| Appuis et balcons au mauvais endroit | Le tirage au sort des fenêtres passe en nombres entiers : la carte graphique et Python trouvent le même (`ue/bati.py`, `87`) |
| Une porte sur chaque mur de maison | Un mur sur deux environ |
| Commerces muets | Un mot (« PHARMACIE ») à la place réelle des commerces d'OpenStreetMap ; ni nom ni marque (`89`) |
| Peinture au sol trop neuve | Usée par plaques, comme sur les vues de rue (`ue/habillage.py`) |
| Lignes blanches doublées ou croisées | Une seule garde sa place (`78`) |
| Nuit : une place brûlée, la rue d'à côté noire | Lumière des lampadaires plafonnée, faible lueur de ville partout (`ue/base.py`) |
| Personne dans les rues, voitures posées au milieu des voies | 2 267 voitures relevées en 2015 quittent leur place et roulent ; passants sur les trottoirs et les passages piétons. Trajets et nombre déduits (`88`, `90`, `91`, `TahitiVie`) |
| Moitié de pont absente à la Fautaua et à l'entrée du viaduc | La rue y change de tronçon au milieu du pont : seconde moitié du tablier posée (`84`) |
| Terrain qui affleure ou perce les tabliers à 35 endroits, 21 cm au pire | La chaussée passe par-dessus en pente douce ; le relief ne change pas (`84`) |
| Rue noire et immeubles blancs juste après un passage du jour à la nuit | Le ciel se recalcule en entier au changement d'heure, puis de nouveau par morceaux (`TahitiCiel.cpp`) |

Essayé puis écarté : rustines et plaques d'égout. Les vues de rue montrent une chaussée plutôt unie.

**Huitième passage : les petits détails (26/12/2026).** Demandes de l'utilisateur : « corrige-les » (entrée du pont de la Fautaua, carrefours où des
voitures restent bloquées), puis « j'ai l'impression qu'il manque plein de détails partout ».

| Manque | Réponse |
|---|---|
| Marche entre la rue et le tablier, à l'entrée des ponts | Pente de 5 m à chaque bout libre (`84`). Plus grande marche par pas de 50 cm : pont de la Fautaua, de 97 à 5 cm à l'ouest, de 78 à 22 cm à l'est ; viaduc, de 45 à 4 cm. Un bout du viaduc garde 26 cm : c'est le terrain qui monte |
| Voitures bloquées aux carrefours, ou qui se chevauchent | Priorités réécrites (`TahitiTrafic`), voies trop proches écartées (`88`). Sur 5 minutes simulées, 320 voitures, 4 quartiers : bloquées plus de 40 s, de 12 à 84 avant, de 0 à 13 après ; chevauchements, de 16 à 25 avant, de 1 à 4 après |
| Chaussée unie, comme neuve | Traces de roues, huile, fissures, feuilles au pied des bordures (`95`, `ue/sol.py`) |
| Caniveaux sans rien | 1 954 avaloirs (`95`) |
| Rues à l'ombre trop bleues et trop sombres | Balance des blancs automatique, selon la part d'ombre devant l'œil, et ombre plus claire (`TahitiCiel`). Bleu sur rouge du goudron, médiane de 13 vues : 0,86 sur les photos de rue, 1,42 sur la maquette avant, 0,79 au dernier essai mesuré |
| Marina vide, pontons nus, bateaux en boîtes blanches | 34 catways et un ponton en arc retrouvés au laser, planches, taquets, bornes, bittes, pneus, échelles ; 17 faux bateaux retirés sur 34 ; 56 bateaux déduits dans les places de la marina (`94`, `94b`) |
| Cours et parcs vides | Étendoirs, tables, pots, citernes, arbustes fleuris dans 4 273 cours ; massifs, bancs, pirogues dans les parcs (`94b`) |
| Vitres vides, murs neufs, balcons nus | Pièces derrière les vitres, coulures et moisissures, linge, plantes, coffrets, antennes, stores (`93`, `ue/bati.py`) |

**Neuvième passage : 353 photos relues par cinq agents (27/12/2026).** Demande de l'utilisateur : « j'ai l'impression que ça manque de details et de
precision ». Tous les carrés de terre ont été rephotographiés : à mi-hauteur, dans les rues, devant des façades, dans des cours. D'abord ce qui est cassé, ci-dessous ; les détails vus de près viennent ensuite.

| Défaut vu | Correction |
|---|---|
| Nez de dalle, balcons, linge et cadres de fenêtres qui flottent devant un mur au haut incliné | Chaque élément suit le vrai haut du mur : 4,5 km de nez de dalle et 1 km de balcons étaient concernés (`87`, `93`) |
| Fenêtres enterrées là où le sol bombe devant un mur | Le bas de la façade dessinée remonte avec le sol. Sol à plus de 30 cm au-dessus de l'appui : de 909 à 183 fenêtres sur 107 000 (`33`) |
| Troncs et bananiers qui sortent d'un mur ou d'une clôture | Écartés aussi des murs de parcelle. Troncs à moins de 12 cm du tracé : d'environ 1 600 à 7 (`76b`) |
| Clôtures et haies en pleine rue | La largeur des rues est déduite, le tracé est relevé : là où ils se contredisent, il n'est pas monté. 1 283 panneaux et pieds de haie à plus de 1 m dans la chaussée, 0 après (`78`) |
| Grillages suspendus en escalier dans les pentes | Panneaux d'un mètre, posés sur leur bout le plus bas (`78`) |
| Lampadaire au milieu d'un passage piéton, panneaux dans la chaussée | 125 objets ramenés au bord, 15 non posés (`78`, `79`, `83`) |
| Passages piétons peints deux fois l'un sur l'autre | Le moins net est ôté : 9 (`78`) |
| Voitures sans personne au volant | Silhouettes derrière les vitres (`ue/habillage.py`) |
| Voitures qui roulent sur la bordure ou entre deux files | 1,05 m entre l'axe de la voie et le bord, autant de voies peintes que de files (`88`, `78`) |
| Passants sur les terre-pleins | On les traverse, on ne s'y promène plus (`91`) |
| Terrain qui perce l'eau des piscines | Eau relevée de 40 cm au plus. Bassins percés sur plus de 5 % de leur surface : de 233 à 27 (`78`) |
| Herbe blanche à contre-jour | Reflet et brillance réduits (`ue/herbe.py`) |
| Maisons en éclats blancs quand on arrive en volant | Forme fine gardée en mémoire, réserve doublée (`61`, `DefaultEngine.ini`) |
| Toit déchiré d'un réservoir | Dôme lissé sur les points du laser (`33`) |
| Fond des rues blanc pendant dix secondes quand on passe du jour à la nuit | Les sondes de Lumen gardent les trois quarts de leur ancienne lumière à chaque passage. Elles sont refaites en entier pendant 1,5 s après chaque changement d'heure (`TahitiCiel`) |
| Images qui calent en vue lointaine | Application limitée à 90 images par seconde (`TahitiControleur.cpp`) |

**Vu, pas corrigé.** À 137 endroits (148 avant un raccord au bord vu par le laser, `30`, qui ne suffit pas), surtout dans les collines, la chaussée a une marche de plus de 35 cm en travers, à la jointure du laser et de la route posée d'après la BD carto. Environ 3 000 voitures relevées se trouvent
derrière la bordure : leur place est mesurée, c'est le trottoir qui est déduit. Bâtiments que le relevé de 2015 montre et que les photos de 2019 ne montrent plus : BD72373, BD93522, BD79470, BD116817 ; BD106636 a été remplacé. Deux bâtiments
absents de la maquette, vers (228600, 8059830) et (228210, 8060060) : jamais mesurés, donc pas ajoutés. Toits ouverts sur poteaux encore fermés par des murs : BD97413, BD49581, BD125897, BD80769, BD111925, BD108729, BD106338.

**Dixième passage : sept chantiers de détail (27 et 28/12/2026).** Suite de la même demande, pour ce qui se voit de près. Sept agents, chacun sur sa copie, d'après les vues de rue libres ; puis
réunion, recalcul de toute la ville, import, 103 photos relues. Presque tout est **déduit** : ce qui est mesuré est dit ligne par ligne dans [`habillage.md`](habillage.md). Ni le relief, ni les murs, ni les toits mesurés ne bougent.

| Ce qui manquait de près | Ce qui est fait |
|---|---|
| Façades lisses, loggias vides | Parements (clins, parpaings, panneaux), soubassements peints, fond des loggias, rideaux de fer, vitrines, marches, descentes d'eau (`93c`, `87`, `45`) |
| Toits unis | Ondes, nervures et tuiles, joints, rouille, tôles changées ; faîtages, noues, rives, murets, chauffe-eau et panneaux solaires (`98_toits`, `82`) |
| Trottoirs et goudron trop propres | Caniveaux de béton, terre et feuilles au pied des murs, goudron repris, regards, peinture usée, bordures abaissées, touffes d'herbe (`98_sols`, `78`, `ue/usure.py`) |
| Talus nus, routes de colline au bord en créneaux | Fougères, hautes herbes, lianes, racines et terre rouge ; accotements, rigoles, glissières et parapets (`98_talus`) |
| Clôtures toutes neuves, cours en boue | Quatre sortes de murs, neuf de clôtures, portails ouverts, allées et tours de maison en béton, lianes (`78b`, `94a`) |
| Feuilles anguleuses | Contour, nervures, taches et rameaux par espèce, à moins de 5 m (`75`, `limbes.py`) |
| Gare maritime sans passerelles, cuves nues | Deux passerelles d'embarquement relevées au laser, escaliers, garde-corps et tuyaux des cuves (`86b`, `97`) |

| Trouvé en réunissant | Correction |
|---|---|
| Climatiseur sur la façade de la cathédrale | Rien de déduit n'est plus accroché à un monument (`80`, `87`, `89`, `93`) |
| Tags et fresques des murs de clôture disparus : ces murs avaient changé de fichier | `93` les lit au bon endroit |
| Allées de béton couvertes d'un tapis vert et brun | La dalle n'avait de points qu'au bord, où la terre et la mousse gagnent : une couronne intérieure (`94a`) |
| Mairie et temple de Paofai rouillés, avec des tôles changées | Le toit d'un monument est propre : rouille et tôles changées sont tirées au sort pour les autres (`33`) |
| Hautes herbes de talus sur la promenade de la marina | Rien à moins de 4 m d'un sol sous l'eau, ni sur un quai (`98_talus`) |
| Affiche « SOLDES » devant le temple de Paofai | Ni affiche ni banderole à moins de 25 m d'un lieu de culte ou d'un monument : 13 ôtées (`92b`) |
| Jardinières de la mairie vides, prises pour des caissons | Terre et fleurs, déduites (`80`, `93`) |
| Boîtes blanches dans la rade | Ce sont les ducs-d'albe mesurés au laser : dalle sur pieux, bittes, défenses, échelle (`80`) |
| Deux bandes blanches sur les chaussées, face au soleil | Goudron poli par les roues, reflet réduit (`ue/sol.py`) |

**Décisions.** (architecture revue avant de commencer)
| Sujet | Choix | Pourquoi |
|---|---|---|
| Géométrie mesurée | Inchangée | Les contrôles de la phase 1 restent valables tels quels |
| Sol | Trois textures de 8192² : couleur, classes, distance au bord de chaussée, plus des matières de détail de près | 4 096 m à 50 cm tiennent dans une texture ordinaire |
| Couleur du sol | Sentinel-2 démêlé matière par matière, détail redonné par la brillance laser | Tout est mesuré, rien n'est peint à la main |
| Arbres | Position, hauteur et couronne au LiDAR ; modèles Poly Haven (CC0) et cocotier fait par script | Aucune espèce n'est relevée : la forme suit une règle, marquée comme telle |
| Façades | Matière qui dessine baies et étages. Depuis le 25/12, le relief (balcons, avancées de toit) est posé devant, dans des maillages à part | 97 % des façades sont inconnues : tout doit pouvoir s'effacer en vue Provenance |
| Mer | Matière d'eau maison sur le vrai fond, pas le plugin Water | Le plugin est expérimental et creuse un Landscape |
| Import | Étapes indépendantes de quelques minutes | L'import complet dure 26 minutes |
| Montagnes | Ombres de la photo satellite retirées avec la vraie position du soleil ce jour-là | Sinon elles restent en place quand le soleil tourne |
| Villes voisines | Décor léger : vrais contours et vraies gouttières (BD carto), toits à pans déduits, arbres semés selon la verdure du satellite | Une photo plate au bord de la maquette cassait toutes les vues larges. Ce n'est pas la phase 3 : ni contrôle de précision, ni rues, ni clic |
| Quais et enrochements | Murs et blocs posés sur les tracés de la BD carto | Le relief seul donnait des berges en bosses |
| Rendu | Contraste, saturation et balance des blancs d'un appareil photo, selon l'heure | Les couleurs mesurées paraissaient ternes à côté des photos |
| Port | Conteneurs, grues et mâts posés là où le laser les a vus en 2015 | Le relevé les montre un par un |
| Cathédrale | Modelée à la main sur les points laser | La reconstruction automatique perd le clocher |
| Nuit | Éclairement calculé d'avance, une valeur par mètre, lu par toutes les matières | 3 700 vraies lampes coûteraient trop cher |

**Essais ratés, et ce qu'ils ont appris.**
- Séparer l'herbe du béton par la brillance du laser : impossible, les deux renvoient pareil. Seul le goudron s'en distingue. La place de l'herbe est déduite.
- Retirer de la photo l'ombre des immeubles : 4 800 véhicules disparaissaient du relevé, sans gain à l'image. Abandonné.
- Premier relevé des toits : 5 375 blocs, dont trois sur quatre étaient des bords de toit ou des branches. Il faut un toit net tout autour.
- Traverses des poteaux parallèles à la rue : personne ne l'avait vu tant qu'ils ne portaient aucun câble.
- Passants : seize modèles sous licence MIT, mais aux visages photographiés. Le brief interdit les visages : ils sont effacés avant l'import, relief compris.
- Première foule : la teinte tirée au sort pour les habits colorait aussi la peau, au loin. Vu en agrandissant les photos, pas à l'œil nu.
- Trop peu de monde sur les premières photos : densité à peu près doublée, 180 passants au plus au lieu de 90.
- Ciel par morceaux (`r.SkyLight.RealTimeReflectionCapture.TimeSlice`) : après un saut du jour à la nuit, la clarté du jour restait encore 6 s plus tard. Forcer
  Lumen à recalculer ses surfaces n'y change rien : ce sont ses sondes qui se souviennent, trouvé en éteignant ses mémoires une par une.
- Première photo de nuit noire : l'exposition mettait plus de 10 s à s'adapter au saut de jour à nuit. Elle s'adapte d'un coup quand on change l'heure.
- Vues grises, sans nuages : prises avant que l'éditeur ait compilé ses matières. Il attend maintenant.
- Murs rouges au crépuscule : le soleil couché les éclairait par en dessous. Il ne touche plus la scène sous l'horizon.
- Nuages : premiers réglages trop denses, donc granuleux, et leur ombre éteignait toute la ville. Puis en boîtes, parce que leur coupe était la même du
  bas en haut : le cœur de chaque bulle monte maintenant plus haut que ses bords. Mis au point hors d'Unreal, en quelques secondes par essai.
- Verdure et arbres : première courbe fausse (64 % d'arbres sur du sol nu). Un feuillage renvoie plus d'échos laser qu'un sol nu, et exiger une couverture
  serrée ne gardait que des arbres.
- Forêt émeraude : 0,44 à 0,52 de rouge pour 1 de vert dans nos images, 0,67 à 0,83 sur trois photos libres. Les réflectances du satellite et des modèles
  d'arbres étaient justes, mais un appareil photo a des bandes larges. Corrigé dans les matières, sans toucher aux gris ni aux terres : 0,65 à 0,74 après correction.
- Crépuscule violet : corriger la couleur de toute l'image verdissait les fenêtres. La correction porte maintenant sur l'atmosphère seule.
- Quais en dents de scie : le tracé de la BD carto passe jusqu'à 4 m à côté du vrai bord. Le mur suit maintenant la marche vue par le laser.
- Pelouses quadrillées : les matières de détail gardaient de grandes taches qui se répétaient. Elles sont filtrées.
- Conteneurs classés en arbres : même hauteur, même brouillage du laser. Une hauteur multiple de 2,59 ou 2,90 m et un dessus plat les distinguent.
- Lames d'herbe géantes : ni la simplification de Nanite, ni la limite de déplacement des sommets. Dans une matière, « Local » désigne le repère du paquet
  d'instances ; celui de la touffe s'appelle « Instance ».
- Taches noires au pied des talus : couper la lumière indirecte les agrandissait, donc le champ de distance du terrain passait au-dessus du sol. Un recul
  de 1 m des rayons suffit, sans rien changer en ville.
- Couper le script qui pilote l'éditeur laisse celui-ci tourner sans sortie. Il s'est figé et a gardé les fichiers du projet ouverts, même arrêté de
  force. D'où `TAHITI_PROJET`, qui permet de travailler sur une copie. Débloqué le lendemain, le travail est revenu dans `unreal/`. Ne plus mettre de délai
  autour de ces commandes.

## Phase 1, seconde moitié : l'application, sur le PC (23/12/2026)

**Fait.**
- PC vérifié, Unreal 5.9 et outils C++ installés sur `G:`, données recalculées : résultats identiques à ceux du cloud.
- Projet Unreal (`unreal/`), ses scripts (60 à 63) et le .exe de la phase 1 : `G:\Tahiti3D\ue\phase1\Windows\Tahiti3D.exe`, 1,3 Go.
- Contrôles sur ce .exe, tout Papeete (les rapports liés ont depuis été remplacés par ceux de la phase 2) :

| Contrôle | Résultat |
|---|---|
| Altitude, 1 000 points | Unreal n'ajoute rien de mesurable. RMSE de 2,8 cm avec le relief d'origine, 10 cm au pire hors parois |
| Clic, 9 181 toits | 9 155 retrouvés. Pour 25 des 26 autres, la BD carto dessine deux bâtiments l'un sur l'autre |
| Marche, 36 départs avec un saut | Aucune chute, aucun arrêt sans obstacle |
| Fluidité, 2560 × 1440, RTX 4080 Super | 184 à 209 images par seconde selon la vue, 99 % des images en moins de 8,2 ms |

- Test du terrain sur 1 km², dans l'éditeur, 10 000 rayons verticaux : Unreal n'ajoute aucune erreur mesurable (moins de 0,001 cm).
  Écart total au relief d'origine : 2,8 cm de RMSE hors parois, soit la simplification du maillage déjà publiée. Aucun trou, coutures comprises.
  Axes est et nord dans le bon sens.

**Consigne de l'utilisateur.** Le clic ne sert que si l'on sait ce qu'est le bâtiment, ou à quoi il sert. Il remplace la fiche prévue par le brief
(altitude, hauteur, source).

**Décisions.**
| Sujet | Choix | Pourquoi |
|---|---|---|
| Moteur | Unreal 5.9, au lieu de la 5.8 | C'est elle qui a été installée. DLSS et Cesium, raisons d'attendre, ne servent pas en phase 1 |
| Terrain | Tuiles de maillage Nanite, retenues | Exactes. Le Landscape n'a pas été essayé en comparaison |
| World Partition | Pas utilisé | 4 km de côté tiennent en mémoire. À revoir pour l'île entière |
| Nom et usage | BD carto seule : 1 068 bâtiments sur 9 131, plus 16 d'OpenStreetMap | Source officielle, rattachée au bâtiment |
| Commerces d'Overture (2 253) | Écartés | 43 % à moins de 15 m du bon endroit, 70 % pour les plus sûrs |
| Eau et couleur des murs | Provisoires, génériques | Rien de mesuré n'est encore branché. Dit dans le panneau « Sources » pour les murs |

**Essais ratés, et ce qu'ils ont appris.**
- Réglages posés un par un à l'import : Unreal reconstruisait chaque tuile plusieurs fois, champ de distance compris (10 à 20 s). Tout se pose
  maintenant d'un coup.
- Vider `/Game/Tahiti` depuis l'éditeur : il recharge et recompile tout avant de supprimer. Le dossier est effacé avant de le lancer.
- Rayons tirés juste après l'ouverture de la carte : aucun ne touche, les maillages se préparent en arrière-plan.
- Premier contrôle dans l'éditeur arrêté au bout de 15 minutes : il compilait encore ses shaders. Il se fait désormais sur le .exe.
- Sol presque blanc dans le premier .exe : sa texture était l'aperçu web, éclairci pour l'écran, alors qu'Unreal ajoute son propre soleil. Elle vient
  maintenant de la lumière réfléchie mesurée par Sentinel-2, sans retouche.
- Marches de quelques mètres sans bâtiment devant : le départ tiré au hasard tombait dans le port, le marcheur partait du quai et s'arrêtait au bord.
  Le contrôle note désormais ce qui arrête chaque marche.
- Photo du sol absente du premier .exe complet : l'import s'était arrêté sur la mer avant de l'enregistrer, et Unreal la remplace alors en silence par
  une image par défaut. Elle est maintenant enregistrée dès son import, et l'import échoue si elle manque.
- Marcheur figé après la moindre chute ou un saut : `DefaultLandMovementMode` à « aucun » s'applique à chaque atterrissage. Vu grâce aux arrêts
  « inconnu » du contrôle, dont chaque marche comprend désormais un saut.
- Rejeter tout toit dont un pan touche le sol : la règle aurait effacé celui de la Présidence et du Haut-Commissariat. Abandonnée.

- Lumière : exposition automatique trop forte, murs brûlés ; un cran en dessous, on aurait dit le soir. Réglage retenu : −0,35. La brume ajoutée à
  l'atmosphère simulée effaçait Moorea : retirée.

**Défauts connus.**
- Six petits bâtiments sans nom ont un toit reconstruit qui plonge dans le sol sur plus d'un quart de leur surface (BD56818, BD73262, BD98265,
  BD81289, BD123268, BD73415).
- 144 toits (1,6 %) passent sous le terrain en leur milieu, dont 118 à toit plat supposé, tiré de la BD carto. Le clic les reconnaît quand même.
- Bords de quai encore un peu dentelés vus de près. Sol flou de près : pixels de 10 m. Ombres très foncées dans les rues.
- Essayé sur ce seul PC.

**Prochaine étape.** Essai du .exe par l'utilisateur. Phase 2 sur son accord explicite seulement.

## Phase 1, première moitié : les données (23/12/2026)

**Feu vert** donné par l'utilisateur le 23/12/2026. Portée de cette session : tout ce qui se fait sans le PC.

**Fait.**
- Relief et fonds marins assemblés sans trou ni couture, puis maillés : 6,4 millions de triangles pour le pilote, 5,5 pour l'horizon.
- 9 203 bâtiments en volume, avec leur hauteur et sa provenance, et la table lue au clic.
- Précision mesurée : [`precision.md`](precision.md).
- Aperçu dans un navigateur (`apercu/`, `scripts/50_apercu_web.py`) : vol, marche, clic, provenance. Hors brief, ajouté pour juger
  la maquette avant Unreal. Il valide aussi la recherche au clic.

**Décisions.**
| Sujet | Choix | Pourquoi |
|---|---|---|
| Relief 2013 | Corrigé par 80 % des points cotés | RMSE de 1,07 à 0,89 m dans le pilote, sur les 20 % réservés |
| Puits du LiDAR 2015 | Retirés par comparaison avec le 2013 | Creux de 30 à 80 m, fausses tours de 57 m |
| Toits | `roofer`, détail LoD 2.2 | Erreur médiane de 0,28 m |
| Toit laser douteux (1 à 3 m d'erreur) | Gardé seulement si le contour le confirme à 3 m près | Écarte les arbres, garde la cathédrale |
| Hauteur affichée | Celle sous laquelle se trouvent 90 % du toit | Un mât faisait annoncer 33 m pour un magasin de 6 m |
| Toits versionnés dans `calculs/` | 6 Mo | Évite Docker sur le PC |
| Code Unreal | Pas écrit ici | Rien ne peut être compilé ni testé sans le PC |

**Essais ratés, et ce qu'ils ont appris.**
- Seuil d'erreur de 2 m sur les toits : il remplaçait la cathédrale par une boîte de 9,9 m. Vu en contrôlant les repères un par un.
- Couper les pans prolongés à la hauteur annoncée par roofer : la flèche du temple Siloama disparaissait. La limite vient maintenant
  des points laser eux-mêmes.
- Corriger Moorea avec les points cotés : abandonné, ce sont les points qui sont douteux.
- Bords de quai repris par la seule grille de 1 m : dents de scie. Redressés sur le tracé de la BD carto.

**Reste ouvert.**
- Clocher de la cathédrale et autres pointes : à modéliser à la main.
- Le test « tuiles de maillage contre Landscape » sur 1 km² n'est pas fait : il demande Unreal.
- Orientation des axes à l'import glTF : à contrôler sur trois points connus.

**Prochaine étape, sur le PC.** Lancer `scripts/verifier-pc.ps1`, installer Unreal sur `G:` (voir `installation.md`), produire les
données (README), puis : .exe vide, import du terrain sur 1 km², reste du terrain, bâtiments, caméra et marche, clic, premier .exe.


## 2026-12-23 : phase 0, deux points ouverts refermés

Feu vert pour la phase 1 : **« pas encore »** (réponse de l'utilisateur). Travail limité à ce qui restait ouvert dans l'audit.
- **Fond marin :** le décalage de 1,02 m vient du MNT côtier, pas du relief du Pays. Vérifié sur les points LiDAR bruts
  (`scripts/12_audit_fond_marin.py`). La correction prévue est donc la bonne.
- **Tetuna'e :** OSM semble avoir placé ce nom sur l'hémicycle. L'immeuble serait celui d'en face, « CCISM/Assemblée PF ».
- **Images Commons :** toujours refusées depuis le cloud (attente de 600 s demandée). À faire depuis le PC.
- **PC :** aucun ordinateur connecté à la session, diagnostic toujours attendu.

## 2026-12-22 : phase 0 terminée, en attente du feu vert

**Contexte réel.** La session tourne dans un conteneur Linux dans le cloud, sans accès au PC Windows ni à Unreal, et sur le dépôt
`jobboard`. Le brief prévoyait l'inverse. Conséquences :
- le projet vit dans `tahiti-3d/`, isolé du jobboard, à extraire vers son propre dépôt privé ;
- l'état du PC ne peut pas être constaté d'ici : `scripts/verifier-pc.ps1` le relève ;
- le moteur, les plugins et les 60 images par seconde n'ont pas pu être testés.

**Consignes ajoutées par l'utilisateur.**
- Chercher au-delà du brief, ne rien exclure, il s'occupe des licences.
- Google : pas d'aspiration en masse, le strict nécessaire. Appliqué comme affichage direct seulement (voir `sources.md`, section 7).
- Stockage : tout sur `G:`.

**Décisions.**
| Sujet | Choix | Pourquoi |
|---|---|---|
| Terrain | LiDAR 2015, complété par le 2013 recalé, fondu au raccord | Mesuré : RMSE de 1,39 m hors LiDAR, meilleur que la reconstruction par courbes de niveau |
| Hauteurs | Toit LiDAR s'il est net, sinon médiane du Z du contour, sinon estimation marquée | 90,5 % des contours à moins de 1 m de la gouttière |
| Moteur | Unreal 5.8, réévaluation de la 5.9 en fin de phase 1 | 5.9 sortie il y a 12 jours, plugins pas prêts |
| Terrain dans Unreal | Tuiles de maillage Nanite par script ; Landscape en plan B | À départager sur 1 km² au début de la phase 1 |
| Repère | Plan EPSG:3297 avec GeoReferencing, pas Cesium | Erreur de courbure négligeable à l'échelle de l'île, données locales, pas de service en ligne |
| Bâtiments | Un maillage par tuile de 200 m, attributs dans une table lue au clic | 75 000 objets séparés seraient trop lourds |
| Date de référence | Fin 2026, avec corrections manuelles datées | Les données vont de 2015 à 2026 |

**Essais ratés, et ce qu'ils ont appris.**
- Recalage horizontal sorti avec le signe inversé : vu grâce à un jeu de test à vérité connue.
- Points cotés « LIDAR » utilisés comme contrôle : précision parfaite et fausse, ils viennent du même LiDAR. Exclus.
- Reconstruire le relief par courbes de niveau et talus : moins bon que le MNT 2013 recalé.
- LiDAR pris comme vérité pour tous les toits : dans 283 cas sur 343 de gros désaccord, il voyait un arbre. D'où le critère de rugosité.
- KartaView (certificat invalide), Overpass et Geofabrik (connexion coupée) : abandonnés, OSM récupéré par Overture.
- Wikimedia Commons : débit bridé sur l'adresse partagée du cloud. L'index est fait, les images se téléchargeront depuis le PC.

**Reste ouvert.**
- Couleurs de la ville : dépend de la réponse de la DAF.
- Intérieur de la ville : 96 % des bâtiments sans photo libre.
- Terminal Te Anuanua et quai au long cours : absents de toutes les bases.
- Immeuble Tetuna'e : très probablement en face de l'hémicycle, à confirmer par une photo (voir ci-dessus).
- Origine du décalage du MNT côtier SHOM : erreur localisée et corrigeable, cause à demander au SHOM (message 7 de `mails.md`).
- `roofer` (reconstruction des toits) : pas encore testé.

**Prochaine étape.** Attendre le feu vert, le diagnostic du PC et le choix du dépôt. Puis phase 1, dans l'ordre : test du terrain sur 1 km²,
terrain et fond marin du pilote, bâtiments, caméra et clic, premier .exe.
