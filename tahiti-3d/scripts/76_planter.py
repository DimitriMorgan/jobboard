"""Choisit un modèle et une taille pour chaque arbre recensé (73_arbres.py), et écrit la table que l'application lit au lancement.

La position, la hauteur et la largeur viennent du laser. L'espèce est une déduction : la forme, la taille et la pente, puis un tirage.
La teinte aussi : familles() la donne par petits groupes d'une même espèce, sans rien savoir des vrais arbres.
Sortie : unreal/Content/Donnees/instances_arbres.bin, lue par TahitiHabillage.cpp. Format : ecrire_instances().
"""
import json
import struct

import numpy as np
import shapely
from scipy import ndimage as ndi
from scipy.spatial import cKDTree

import importlib

from commun import CARRE, CARRE_X0, CARRE_Y0, ORIGINE, PRODUITS, PROJET_UE, RAPPORTS, en_metres
from maillage import Sol

DONNEES_UE = PROJET_UE / "Content" / "Donnees"
MODELES = PRODUITS / "modeles" / "tahiti" / "modeles.json"
T_ARBRE = np.dtype([("x", "f4"), ("y", "f4"), ("z", "f4"), ("h", "f4"), ("r", "f4"), ("lacet", "f4"), ("teinte", "f4"), ("forme", "u1"),
                    ("source", "u1"), ("zero", "<u2")])
T_INSTANCE = np.dtype([("modele", "<u4"), ("x", "<f4"), ("y", "<f4"), ("z", "<f4"), ("lacet", "<f4"), ("large", "<f4"), ("haut", "<f4"), ("teinte", "<f4")])
SOUS_COURONNE = .45, .95        # part du sol couverte sous les arbres d'un versant : couvert ouvert, couvert fermé
FERME = .6                      # part de ciel cachée dans 20 m : au-delà, le couvert est fermé
MELER = 1.22                    # deux couronnes voisines s'interpénètrent : élargies d'autant au plus, et jamais hors du couvert vu par le laser
BUISSONS = ("fourre_b", "fourre_a", "fourre_c", "fourre_d", "fourre_e", "fourre_f")          # du plus bas au plus haut, pour ne jamais étirer une feuille
# Part de chaque famille de teinte (vert moyen, vert-jaune, vert bouteille, roux, argenté) par espèce : déduit. Décodé par vegetation.py
FAMILLES = {"foret": (.45, .19, .20, .09, .07), "fourre": (.50, .21, .17, .05, .07), "manguier": (.56, 0, .30, .14, 0), "uru": (.70, .12, .18, 0, 0),
            "badamier": (.66, .16, .06, .12, 0), "marumaru": (.62, .28, .10, 0, 0), "flamboyant": (.70, .30, 0, 0, 0), "cocotier": (.72, .28, 0, 0, 0),
            "bananier": (.66, .34, 0, 0, 0), "haie": (1, 0, 0, 0, 0)}
GROUPE = 15.                    # m entre deux groupes d'une même teinte
SOUS_COUVERT = 8                # ajouté à la famille : ce buisson pousse à l'ombre d'une couronne
PAS_FOURRE = 3.0                # m entre deux fourrés du sous-bois
HAIES_EST = 227600              # Est, m : plus loin, les vues de rue montrent des terre-pleins sans massifs
DEGAGE = 2.4                    # hauteur libre sous les branches au-dessus d'une chaussée, en mètres : déduit
PENTE = .25                     # au-delà, on est sur un versant : forêt, pas des arbres de parc
# Forme -> [(espèce, poids)], sur le plat puis sur les versants
PLAT = {0: [("cocotier", 1)], 1: [("marumaru", .95), ("flamboyant_fleuri", .05)], 2: [("uru", .3), ("badamier", .25), ("manguier", .3), ("flamboyant", .15)],
        3: [("manguier", .75), ("foret", .25)], 4: [("flamboyant_vert", .25), ("uru_a", .25), ("manguier_a", .3), ("bananier", .2)],
        5: [("haie", .7), ("bananier", .3)]}
VERSANT = {0: [("cocotier", 1)], 1: [("foret", .8), ("manguier", .2)], 2: [("foret", .75), ("manguier", .15), ("uru", .1)], 3: [("foret", .8), ("manguier", .2)],
           4: [("foret", .75), ("bananier", .25)], 5: [("haie", .3), ("bananier", .7)]}


def ecrire_instances(nom, modeles, t, pentes=None):
    """« THAB », version, nombre de modèles ; par modèle : chemin sous /Game/Tahiti sur 64 octets, distance d'effacement en m (0 : jamais) ;
    puis le nombre d'instances et une ligne de 32 octets chacune, positions en cm dans le repère d'Unreal.
    Version 2, avec `pentes` : deux nombres de plus par ligne, la montée du sol vers l'est et vers le sud. L'objet se couche sur la pente."""
    DONNEES_UE.mkdir(parents=True, exist_ok=True)
    with open(DONNEES_UE / f"instances_{nom}.bin", "wb") as f:
        f.write(struct.pack("<4sII", b"THAB", 1 if pentes is None else 2, len(modeles)))
        for chemin, distance in modeles:
            f.write(struct.pack("<64sf", chemin.encode("ascii"), distance))
        f.write(struct.pack("<I", len(t)))
        t = t.astype(T_INSTANCE)
        if pentes is not None:
            q = np.zeros(len(t), T_INSTANCE.descr + [("vers_est", "<f4"), ("vers_sud", "<f4")])
            for n in T_INSTANCE.names:
                q[n] = t[n]
            q["vers_est"], q["vers_sud"] = pentes.T
            t = q
        t.tofile(f)


def familles(p, especes, rng, sous=0):
    """Teinte de chaque plante : partie entière, la famille ; décimales, la nuance. Les plantes d'une même espèce proches l'une de l'autre se ressemblent."""
    germes = np.random.default_rng(7615)
    n = int((CARRE / GROUPE) ** 2)
    q, nuance = germes.random(n), germes.random(n)
    k = cKDTree(germes.uniform(0, CARRE, (n, 2))).query((p - (CARRE_X0, CARRE_Y0)) % CARRE)[1]          # le motif se répète hors du carré : 44_voisins.py peut s'en servir
    seul = rng.random(len(p)) < .3
    q, nuance = np.where(seul, rng.random(len(p)), q[k]), .55 * nuance[k] + .45 * rng.random(len(p))
    f = np.zeros(len(p))
    for e in np.unique(especes):
        m = especes == e
        f[m] = np.searchsorted(np.cumsum(FAMILLES[e])[:-1], q[m], side="right")
    return f + sous + np.clip(nuance, .01, .99)


def vu_du_ciel(t, noms):
    """Le sol caché par le feuillage de ces instances, sur la trame de 36_sol.py."""
    M = importlib.import_module("75_arbres_tahiti")
    n = 2 * CARRE
    plein = np.zeros((n, n), bool)
    for m in np.unique(t["modele"]):
        x = M.lire(noms[m])["Feuillage"]
        q = np.unique(np.round(M.silhouette(x["POSITION"], x["I"]) / .25).astype(int), axis=0) * .25
        for k in np.array_split(np.flatnonzero(t["modele"] == m), max(1, len(q) * (t["modele"] == m).sum() // 4_000_000)):
            a = np.radians(t["lacet"][k])[:, None]
            x, y = q[:, 0] * t["large"][k][:, None], q[:, 1] * t["large"][k][:, None]
            j = ((t["x"][k][:, None] / 100 + np.cos(a) * x - np.sin(a) * y + ORIGINE[0] - CARRE_X0) * 2).astype(int)
            i = ((CARRE_Y0 + CARRE - ORIGINE[1] + t["y"][k][:, None] / 100 + np.sin(a) * x + np.cos(a) * y) * 2).astype(int)
            bon = (i >= 0) & (i < n) & (j >= 0) & (j < n)
            plein[i[bon], j[bon]] = True
    return plein


def ancrer(sol, p, r, z):
    """Altitude où poser une plante de rayon r au pied : le point le plus bas du sol tout autour, pour qu'aucune pente ne dégage sa base. z : à défaut de sol."""
    a = np.arange(8) * np.pi / 4
    autour = p[:, None] + np.stack([np.cos(a), np.sin(a)], 1) * np.asarray(r)[:, None, None]
    q = sol(np.concatenate([p[:, None], autour], 1).reshape(-1, 2)).reshape(len(p), 9)
    return np.fmin(np.nanmin(np.where(np.isfinite(q), q, np.inf), 1), z) - .10


def terrains_de_sport():
    """Emprises relevées, celles où 78_rues.py trace des lignes."""
    g = importlib.import_module("36_sol").couche("constructions_surfaciques")
    return g.geometry[g.sous_categorie.isin(("TERRAIN_FOOT", "TERRAIN_TENNIS", "PLATEAU_MULTI_SPORT"))].values


def sous_bois(plein, rng):
    """Entre les couronnes : là où le laser mesure de la végétation, un fourré à la hauteur mesurée. Versants hors laser : même proportion, mêmes hauteurs.
    Trou d'un couvert haut : un sous-étage de 9 m au plus, moins haut que la mesure (déduit). Sous les couronnes, le laser ne voit rien : une régénération
    basse y est semée (déduite), continue là où le couvert est fermé, sinon les troncs sortent d'un sol nu. `plein` : vu_du_ciel() des arbres."""
    S = importlib.import_module("36_sol")
    n, pas = CARRE // 2, 2.
    bloc = lambda x, f: f(np.asarray(x).reshape(n, 4, n, 4), axis=(1, 3))
    h = np.array(S.lire("hauteur"))
    vu, h = bloc(np.isfinite(h), np.mean) > .8, bloc(np.nan_to_num(h), np.mean)
    z = bloc(S.relief(), np.mean)
    pris = bloc((np.array(S.lire("bati")) > 0) | (np.array(S.lire("routes")) >= .5) | (np.array(S.lire("classes")) == 1)          # 1 : l'eau
                | (S.dessiner(list(terrains_de_sport()), partout=True) > 0), np.max) > 0
    occupe = ndi.binary_dilation(pris)
    c = np.asarray(S.lire("couleur_mesuree")[::4, ::4], "f4")
    vert = c[..., 1] > 1.04 * c[..., 0]
    gy, gx = np.gradient(ndi.gaussian_filter(z, 2), pas)
    raide = np.hypot(gx, gy) >= PENTE
    feuillu = bloc(np.array(S.lire("arbres")) > 0, np.mean) > .5
    ciel = bloc(plein, np.mean)
    couronne = ciel > .5
    ferme = ndi.uniform_filter(np.where(vu, feuillu, couronne).astype("f4"), int(40 / pas)) >= FERME
    libre = ~couronne & ~occupe & (z > .5)
    # Un bord de quai ressemble à une pente : on ne sème que là où la carte dit « végétation », et rien au ras de l'eau
    sauvage = bloc(importlib.import_module("73_arbres").strates() > 0, np.mean) > .5
    rive = ndi.distance_transform_edt(z > .2) * pas < 8
    libre &= ~rive | sauvage
    trouee = libre & vu & (h >= 9) & feuillu & (raide | sauvage)
    mesure = (libre & vu & (h > .7) & (h < 9) & (raide | vert)) | trouee
    trous = libre & vu & raide
    part, reserve = [float((h[trous & (ferme == f)] > .7).mean()) for f in (False, True)], h[trous & (h > .7) & (h < 9)]
    g = np.arange(PAS_FOURRE / 2, CARRE, PAS_FOURRE)
    y, x = (q.ravel() + rng.uniform(-.45, .45, q.size) * PAS_FOURRE for q in np.meshgrid(g, g, indexing="ij"))
    i, j = np.clip((y / pas).astype(int), 0, n - 1), np.clip((x / pas).astype(int), 0, n - 1)
    tire = libre[i, j] & ~vu[i, j] & (raide | ferme)[i, j] & sauvage[i, j] & (rng.uniform(size=len(i)) < np.where(ferme[i, j], part[1], part[0]))
    ombre = (couronne & ~occupe & ~rive & (raide | ferme) & sauvage)[i, j] & (rng.uniform(size=len(i)) < np.where(ferme[i, j], SOUS_COURONNE[1], SOUS_COURONNE[0]))
    m = mesure[i, j] | tire | ombre
    haut = np.select([ombre, tire, trouee[i, j]], [rng.uniform(.9, 2.6, len(i)), rng.choice(reserve, len(i)), rng.uniform(6.5, 9., len(i))], h[i, j])[m]
    haut = np.where(trouee[i, j][m], haut, haut * rng.uniform(.95, 1.25, m.sum()))
    place = ndi.distance_transform_edt(~pris)[i, j][m] * pas - .5 * pas                  # m jusqu'à la chaussée ou au mur
    return np.c_[CARRE_X0 + x[m], CARRE_Y0 + CARRE - y[m]], np.clip(haut, .8, 10.), ombre[m], place, {
        "mesures_au_laser": int((m & ~tire & ~ombre & ~trouee[i, j]).sum()), "sous_etage_des_trouees_deduit": int((m & trouee[i, j]).sum()),
        "sous_les_couronnes": int(ombre.sum()), "semes_hors_laser": int(tire.sum()), "part_des_trous_couverte_au_laser": dict(zip(("couvert_ouvert", "couvert_ferme"), np.round(part, 2).tolist()))}


def massifs(arbres, rng):
    """Arbustes bas des terre-pleins, comme sur les photos du boulevard Pomare : déduit. Rien près des passages piétons ni contre un tronc."""
    R = importlib.import_module("78_rues")
    zones = R.terre_pleins(shapely.from_wkb((R.S.SORTIE / "chaussee.wkb").read_bytes()))
    x = shapely.get_x(shapely.centroid(zones))
    zones = zones[~R.en_terre(zones) & (x < HAIES_EST)]                    # terre nue à l'ouest, herbe rase à l'est
    passages, r = cKDTree(np.load(R.S.SORTIE / "passages.npy")[:, :2]), []
    for z in shapely.buffer(zones, -.75):
        if z.is_empty:
            continue
        x0, y0, x1, y1 = z.bounds
        g = np.stack(np.meshgrid(np.arange(x0, x1 + 1.1, 1.1), np.arange(y0, y1 + 1.1, 1.1)), -1).reshape(-1, 2)
        g = g + rng.uniform(-.4, .4, g.shape)
        g = g[shapely.contains_xy(z, *g.T)]
        # des massifs de 4 à 8 m séparés par de l'herbe
        r.append(g[np.sin(g[:, 0] * .55 + z.area) + np.sin(g[:, 1] * .47) + rng.uniform(-.5, .5, len(g)) > -.55])
    p = np.concatenate(r)
    return p[(passages.query(p)[0] > 7) & (cKDTree(arbres).query(p)[0] > .9)]


def emprise(ident):
    """Contour d'un bâtiment."""
    import geopandas as gpd
    b = gpd.read_file(PRODUITS / "batiments.gpkg", columns=["id_bati"], where=f"id_bati = '{ident}'")
    return shapely.union_all(shapely.force_2d(b.geometry.values))


def pencher(a, centre, large, chaussee, rng):
    """Un cocotier penche : le laser donne sa couronne, son pied est à côté. Direction tirée au sort parmi celles qui l'écartent des murs et de la
    chaussée. Rend la place du pied (est, nord) et l'orientation du modèle."""
    import geopandas as gpd
    murs = shapely.STRtree(shapely.force_2d(gpd.read_file(PRODUITS / "batiments.gpkg", columns=[]).geometry.values))
    p = en_metres(a)
    lacet = (rng.uniform(0, 360, len(a))[:, None] + np.arange(12) * 30) % 360
    c, s = np.cos(np.radians(lacet)), np.sin(np.radians(lacet))
    d = np.stack([c * centre[:, :1] - s * centre[:, 1:], -(s * centre[:, :1] + c * centre[:, 1:])], -1) * large[:, None, None]         # Unreal : Y vers le sud
    pied = p[:, None] - d
    q = shapely.points(pied.reshape(-1, 2))
    i, loin = murs.query_nearest(q, max_distance=3., return_distance=True, all_matches=False)
    ecart = np.full(len(q), 3.)
    ecart[i[0]] = loin
    ecart = np.where(shapely.contains(chaussee, q), -1, ecart).reshape(len(a), 12)
    k = np.where(ecart.max(1) > 1.8, (ecart > 1.8).argmax(1), ecart.argmax(1))              # un balcon avance de 1,15 m
    r = np.arange(len(a))
    return pied[r, k], lacet[r, k]


def sur_pont(points):
    """Vrai si le point est sur un tablier de pont (84_ponts.py) : le laser y a pris le pont, ou l'arbre du dessous, pour un arbre."""
    f = PRODUITS / "unreal" / "ponts.npz"
    p = shapely.get_coordinates(points)
    n = CARRE * 2
    k = np.floor((CARRE_Y0 + CARRE - p[:, 1]) * 2).astype("i8") * n + np.floor((p[:, 0] - CARRE_X0) * 2).astype("i8")
    return np.isin(k, np.load(f)["maille"]) if f.exists() else np.zeros(len(p), bool)


def couvert_autour(a):
    """Rayon de couvert plein autour de chaque arbre : jusqu'où sa couronne peut s'étendre sans sortir de ce que le laser voit couvert.
    Second résultat : vrai hors du laser, où l'arbre est semé ; là, seuls les routes, les murs et l'eau arrêtent la couronne."""
    S, A = importlib.import_module("36_sol"), importlib.import_module("73_arbres")
    pris = (S.lire("bati") > 0) | (S.lire("routes") >= .5) | (S.lire("classes") == A.EAU)
    plein = ndi.binary_closing(S.lire("arbres") > 0, iterations=2) & ~pris              # un trou d'un mètre n'est pas une clairière
    a_1_m = lambda x: x.reshape(CARRE, 2, CARRE, 2).all((1, 3))                           # à 50 cm, le calcul des distances demande 2 Go
    e, n = en_metres(a).T
    i, j = np.clip((CARRE_Y0 + CARRE - n).astype(int), 0, CARRE - 1), np.clip((e - CARRE_X0).astype(int), 0, CARRE - 1)
    seme = a["source"] > 1
    au_laser, partout = (ndi.distance_transform_edt(a_1_m(x)).astype("f4")[i, j] for x in (plein, ~pris))
    return np.where(seme, partout, au_laser), seme


def main():
    a = np.fromfile(PRODUITS / "unreal" / "arbres.bin", T_ARBRE, offset=8)
    a = a.astype([(n, "f8" if n in ("x", "y", "z") else d) for n, d in T_ARBRE.descr])          # sur 32 bits, un nord de 8 059 000 m s'arrondit au demi-mètre
    m = json.loads(MODELES.read_text(encoding="utf-8"))["arbres"]
    noms = [x["nom"] for x in m]
    haut, rayon, pied_m = (np.array([x[k] for x in m]) for k in ("hauteur_m", "rayon_m", "pied_m"))
    plan = np.sqrt(np.array([x["aire_m2"] for x in m]) / np.pi)         # rayon du disque de même aire que la silhouette : le laser mesure une aire, pas une envergure
    genre = np.array([next(e for e in FAMILLES if x.startswith(e)) for x in noms])
    rng = np.random.default_rng(76)

    z = importlib.import_module("36_sol").relief()[::4, ::4]
    gy, gx = np.gradient(ndi.gaussian_filter(z, 2), 2.0)
    e, n = en_metres(a).T
    i, j = np.clip(((CARRE_Y0 + CARRE - n) / 2).astype(int), 0, len(z) - 1), np.clip(((e - CARRE_X0) / 2).astype(int), 0, len(z) - 1)
    raide = np.hypot(gx, gy)[i, j] >= PENTE
    # Le laser a pu prendre pour un arbre une pile de conteneurs, une grue, ou une borne en pleine eau
    port = importlib.import_module("43_port").lire()
    ici = shapely.points(en_metres(a))
    fleches = shapely.multilinestrings([[(x, y), (x + l * np.cos(t), y + l * np.sin(t))] for x, y, t, l, _ in port["grues"]])
    # Le laser voit le haut de l'arbre, pas son pied. Une couronne au-dessus de la chaussée pousse au bord : le tronc y est ramené (déduit)
    R = importlib.import_module("78_rues")
    chaussee = shapely.from_wkb((R.S.SORTIE / "chaussee.wkb").read_bytes())
    shapely.prepare(chaussee)
    k = np.flatnonzero(shapely.contains(chaussee, ici))
    pied = shapely.get_coordinates(shapely.shortest_line(ici[k], chaussee.boundary)).reshape(-1, 2, 2)
    v = pied[:, 1] - pied[:, 0]
    loin = np.hypot(*v.T)
    pied = pied[:, 1] + v / np.maximum(loin, 1e-6)[:, None] * 1.1
    egare = np.zeros(len(a), bool)
    egare[k[loin > 5]] = True
    ici[k] = shapely.points(pied)
    sol = Sol()
    alt = sol(pied)
    a["x"][k], a["y"][k] = 100 * (pied[:, 0] - ORIGINE[0]), 100 * (ORIGINE[1] - pied[:, 1])
    a["z"][k] = np.where(np.isfinite(alt), 100 * alt, a["z"][k])
    garde = ~egare & ~sur_pont(ici) & ~port["masque"][::4, ::4][i, j] & (ndi.maximum_filter(z, 5)[i, j] > .3) & ~shapely.dwithin(ici, fleches, 9.) & ~shapely.dwithin(ici, shapely.multipoints(port["mats"][:, :2]), 5.)
    garde &= ~shapely.intersects(ici, importlib.import_module("86b_passerelles").emprise())     # les passerelles débordent du contour de la BD carto : cinq troncs traversaient le tablier ou touchaient l'escalier
    ecartes = int((~garde).sum())
    a, raide = a[garde], raide[garde]

    choix = np.zeros(len(a), int)
    for versant, table in ((False, PLAT), (True, VERSANT)):
        for forme, especes in table.items():
            k = np.flatnonzero((a["forme"] == forme) & (raide == versant))
            p = np.array([x[1] for x in especes])
            tire = rng.choice(len(especes), len(k), p=p / p.sum())
            for e, (espece, _) in enumerate(especes):
                q = k[tire == e]
                var = [n for n, nom in enumerate(noms) if nom.startswith(espece)]
                # La variante dont les proportions s'éloignent le moins des mesures, avec un peu de hasard pour ne pas se répéter
                ecart = np.abs(np.log(np.maximum(a["h"][q], 1)[:, None] / haut[var])) + .5 * np.abs(np.log(np.maximum(a["r"][q], .5)[:, None] / plan[var]))
                choix[q] = np.array(var)[(ecart + rng.uniform(0, .35, ecart.shape)).argmin(1)]
    # Terre-pleins du boulevard Pomare : sur les vues de rue, tous les arbres sont des arbres à pluie, sauf les palmiers
    zones = R.terre_pleins(chaussee)
    zones = shapely.union_all(zones[shapely.within(zones, R.pomare())]).buffer(1.)
    ici = ici[garde]

    def imposer(ou, especes):
        """Remplace l'espèce tirée au sort par celle que montrent les vues de rue, dans la variante la plus proche des mesures."""
        k = np.flatnonzero(ou)
        var = [n for n, nom in enumerate(noms) if nom.startswith(especes)]
        ecart = np.abs(np.log(np.maximum(a["h"][k], 1)[:, None] / haut[var])) + .5 * np.abs(np.log(np.maximum(a["r"][k], .5)[:, None] / plan[var]))
        choix[k] = np.array(var)[(ecart + rng.uniform(0, .35, ecart.shape)).argmin(1)]

    # Au bord d'une chaussée, un tronc dégagé : les branches basses y sont taillées
    imposer(shapely.dwithin(chaussee, ici, 2.5) & (a["forme"] != 0) & (a["h"] > 4), ("marumaru", "flamboyant_vert", "foret"))
    imposer(shapely.contains(zones, ici) & (a["forme"] != 0) & (a["h"] > 4), ("marumaru",))
    imposer(shapely.dwithin(emprise("BD60085"), ici, 18) & shapely.within(ici, R.pomare()), ("cocotier_8", "cocotier_11"))         # devant le Fare Tony
    # Entre le boulevard et la marina, six vues de rue montrent surtout des cocotiers : deux arbres sur trois, là où la couronne mesurée n'est pas trop large
    G = importlib.import_module("36_sol")
    e, n = shapely.get_coordinates(ici).T
    i, j = np.clip((CARRE_Y0 + CARRE - n).astype(int), 0, CARRE - 1), np.clip((e - CARRE_X0).astype(int), 0, CARRE - 1)
    eau = ndi.distance_transform_edt(np.asarray(G.lire("classes")[::2, ::2]) != 1)[i, j]
    marina = (e > 227110) & (e < 227350) & (n > 8058770) & (n < 8059240) & (eau < 45) & ~shapely.contains(zones, ici) & (a["h"] > 4.5) & (a["h"] < 16) & (a["r"] < 5.2)
    imposer(marina & (np.random.default_rng(761).random(len(a)) < .66), ("cocotier",))
    libre_m = np.array([x["libre_m"] for x in m])

    trottoir = chaussee.buffer(1.5)
    shapely.prepare(trottoir)

    def trop_bas(q, chaussee=chaussee):
        """Plantes dont le feuillage passe à moins de DEGAGE au-dessus de la chaussée, et leur distance au bord. Les cocotiers penchent déjà ailleurs."""
        k = np.flatnonzero(genre[q["modele"]] != "cocotier")
        xy = en_metres(q[k])
        dessus = shapely.dwithin(chaussee, shapely.points(xy), (q["large"][k] * rayon[q["modele"][k]]).astype(float))
        k, xy = k[dessus], xy[dessus]
        bord = shapely.get_coordinates(shapely.shortest_line(shapely.points(xy), chaussee)).reshape(-1, 2, 2)[:, 1]
        zr, pied = sol(bord), q["z"][k] / 100
        bas = pied + libre_m[q["modele"][k]] * q["haut"][k] - np.where(np.isfinite(zr), zr, pied) < DEGAGE
        return k[bas], np.hypot(*(bord - xy).T)[bas]

    t = np.zeros(len(a), T_INSTANCE)
    t["modele"] = choix
    sz = a["h"] / haut[choix]
    # Largeur mesurée, sans dépasser ce qui déformerait l'arbre : un cocotier garde des palmes à sa taille
    sx = a["r"] / plan[choix]
    palme = genre[choix] == "cocotier"
    place, seme = couvert_autour(a)
    sx = np.where(palme, np.clip(a["r"] / plan[choix], .85, 1.35), np.clip(np.clip(place / rayon[choix], sx, np.where(seme, 1.12, MELER) * sx), .62 * sz, 1.6 * sz))
    p = en_metres(a)
    t["lacet"] = a["lacet"]
    k = np.flatnonzero(palme)
    terrain = shapely.union_all(terrains_de_sport())
    interdit = shapely.union(chaussee.buffer(.8), terrain)              # le pied et ses racines ne mordent pas la bordure
    shapely.prepare(interdit)
    p[k], t["lacet"][k] = pencher(a[k], np.array([x["centre_xz_m"] for x in m])[choix[k]], sx[k], interdit, rng)
    # Un gros tronc recule de son propre rayon : il ne mord ni la bordure ni la chaussée
    R.shapely.prepare(chaussee)
    ici = shapely.points(p)
    k = np.flatnonzero(shapely.dwithin(chaussee, ici, 2.2) & ~shapely.contains(chaussee, ici) & ~palme)
    lien = shapely.get_coordinates(shapely.shortest_line(chaussee.boundary, ici[k])).reshape(-1, 2, 2)
    v = lien[:, 1] - lien[:, 0]
    loin, voulu = np.maximum(np.hypot(*v.T), 1e-3), pied_m[choix[k]] * sx[k] + .45
    p[k] += v / loin[:, None] * np.clip(voulu - loin, 0, 1.2)[:, None]
    # Rien de semé sur un terrain de sport. Un arbre vu au laser n'en part que si son tronc est franchement dedans : le tracé relevé a son erreur
    laser, tronc = a["source"] == 1, shapely.points(p)
    sport = np.where(laser, shapely.contains(terrain.buffer(-1.5), tronc), shapely.contains(terrain, tronc))
    otes = {"vus_au_laser": int((sport & laser).sum()), "semes": int((sport & ~laser).sum())}
    a, raide, choix, palme, sz, sx, p, t = (x[~sport] for x in (a, raide, choix, palme, sz, sx, p, t))
    z = ancrer(sol, p, pied_m[choix] * sx, np.where(palme, np.inf, a["z"] / 100.))
    z = np.where(np.isfinite(z), z, a["z"] / 100. - .15)
    t["x"], t["y"], t["z"] = 100 * (p[:, 0] - ORIGINE[0]), 100 * (ORIGINE[1] - p[:, 1]), 100 * z
    # La cime reste où le laser l'a vue, quel que soit l'ancrage ; un cocotier dont le pied tombe bien plus haut ou plus bas n'est pas déformé pour autant
    t["large"], t["haut"] = sx, np.clip((a["z"] / 100. + a["h"] - z) / haut[choix], np.where(palme, .8 * sz, 0), np.where(palme, 1.25 * sz, np.inf))
    k, _ = trop_bas(t, trottoir)
    k = k[t["haut"][k] * haut[choix[k]] > 4]
    var = np.array([n for n, nom in enumerate(noms) if nom.startswith(("marumaru", "flamboyant_vert", "foret"))])
    cime, r = z[k] + t["haut"][k] * haut[choix[k]], t["large"][k] * rayon[choix[k]]
    h = cime - z[k]
    ecart = np.abs(np.log(h[:, None] / haut[var])) + .5 * np.abs(np.log(r[:, None] / rayon[var])) + 9 * (libre_m[var] / haut[var] * h[:, None] < DEGAGE)
    choix[k] = var[ecart.argmin(1)]
    neuf = ancrer(sol, p[k], pied_m[choix[k]] * r / rayon[choix[k]], a["z"][k] / 100.)
    z[k] = np.where(np.isfinite(neuf), neuf, z[k])
    h = cime - z[k]
    t["modele"][k], t["z"][k], t["haut"][k] = choix[k], 100 * z[k], h / haut[choix[k]]
    t["large"][k] = np.clip(r / rayon[choix[k]], .62 * t["haut"][k], 1.6 * t["haut"][k])
    degages = {"changes_d_espece": len(k)}
    t["teinte"] = familles(p, genre[choix], rng)
    poses = np.zeros(len(a), [("source", "u1"), ("h", "f4"), ("r", "f4")])          # 76b_degager.py : ce qui est mesuré de chaque arbre, dans l'ordre du fichier
    for n in poses.dtype.names:
        poses[n] = a[n]
    np.save(PRODUITS / "unreal" / "arbres_poses.npy", poses)

    p, haut_bois, ombre, place, bois = sous_bois(vu_du_ciel(t, noms), rng)
    alt = sol(p)
    garde = np.isfinite(alt) & ~sur_pont(shapely.points(p))
    p, haut_bois, ombre, place, alt = (x[garde] for x in (p, haut_bois, ombre, place, alt))
    taille = np.array([noms.index(x) for x in BUISSONS])
    hasard, monte = rng.uniform(.9, 1.1, len(p)), haut_bois
    for _ in range(2):                                                                   # en pente, le pied descend : le modèle se choisit sur toute la hauteur à couvrir
        k = taille[np.digitize(monte, 1.1 * haut[taille][:-1])]
        large = np.minimum(np.clip(haut_bois / haut[k], .85, 1.1) * hasard, np.maximum(place / rayon[k], .45))
        z = ancrer(sol, p, .4 * rayon[k] * large, alt)
        monte = alt + haut_bois - z
    f = np.zeros(len(p), T_INSTANCE)
    f["modele"], f["x"], f["y"], f["z"] = k, 100 * (p[:, 0] - ORIGINE[0]), 100 * (ORIGINE[1] - p[:, 1]), 100 * z
    f["lacet"], f["teinte"] = rng.uniform(0, 360, len(f)), familles(p, genre[k], rng, SOUS_COUVERT * ombre)
    f["haut"], f["large"] = np.minimum(monte / haut[k], 1.25), large
    p = massifs(en_metres(a), rng)
    alt = sol(p)
    libre = importlib.import_module("36_sol").lire("bati")[((CARRE_Y0 + CARRE - p[:, 1]) * 2).astype(int), ((p[:, 0] - CARRE_X0) * 2).astype(int)] == 0
    p, alt = p[np.isfinite(alt) & libre], alt[np.isfinite(alt) & libre]
    b = np.zeros(len(p), T_INSTANCE)
    # une espèce par massif : le motif change tous les 9 m
    motif = np.floor(p / 9).astype(int) @ np.array([7, 13])
    k = np.array([noms.index(x) for x in ("haie_verte", "fourre_b", "haie_verte", "haie_rouge", "fourre_b", "haie_rose")])[motif % 6]
    b["modele"], b["x"], b["y"], b["z"] = k, 100 * (p[:, 0] - ORIGINE[0]), 100 * (ORIGINE[1] - p[:, 1]), 100 * alt - 6
    b["lacet"], b["teinte"] = rng.uniform(0, 360, len(b)), rng.uniform(0, .999, len(b))
    b["haut"] = rng.uniform(.45, .85, len(b)) / haut[k]
    b["large"] = rng.uniform(.60, .85, len(b)) / rayon[k]
    tout = np.concatenate([t, f, b])
    k, bord = trop_bas(tout)                                    # ce qui dépasse encore est taillé au ras de la chaussée
    r = rayon[tout["modele"][k]]
    etroit = np.maximum(np.minimum(tout["large"][k], (bord + .2) / r), .35 * tout["large"][k])
    degages["tailles"] = int((etroit < .999 * tout["large"][k]).sum())
    tout["large"][k] = etroit
    degages["restent_bas"] = int(((etroit * r - bord) > .3).sum())
    ecrire_instances("arbres", [(f"Arbres/SM_{n}", 0.) for n in noms], tout)
    bilan = {"branches_au_dessus_des_rues": degages, "sous_bois": bois, "arbustes_des_terre_pleins": len(b), "ecartes_port_et_mer": ecartes, "otes_des_terrains_de_sport": otes, "arbres": len(t), "par_modele": {n: int((choix == k).sum()) for k, n in enumerate(noms)}, "sur_un_versant": int(raide.sum()),
             "triangles_milliards": round(float((np.array([x["triangles"] for x in m])[choix]).sum() / 1e9), 2)}
    (RAPPORTS / "plantation.json").write_text(json.dumps(bilan, indent=1, ensure_ascii=False), encoding="utf-8")
    print(json.dumps(bilan, ensure_ascii=False))


if __name__ == "__main__":
    main()
