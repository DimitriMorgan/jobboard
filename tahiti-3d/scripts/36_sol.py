"""Ce qu'il y a au sol, à 50 cm : hauteurs, brillance laser, routes, voitures, arbres. Tout est mesuré ou marqué estimé.

1. grilles()  : points LiDAR 2015 -> brillance du sol, brillance du dessus, hauteur du dessus.
2. routes()   : surface de chaussée entre les bords relevés par la BD carto, tracée depuis l'axe de chaque rue.
Sortie : data/travail/sol/*.npy, une valeur par maille de 50 cm, ligne 0 au nord. Les couleurs sont dans 37_couleurs.py.
"""
import sys
import time
from concurrent.futures import ThreadPoolExecutor

import geopandas as gpd
import laspy
import numpy as np
import pandas as pd
import rasterio
import shapely
from rasterio.features import rasterize
from rasterio.transform import from_origin
from scipy import ndimage as ndi

from commun import CARRE, CARRE_X0, CARRE_Y0, COUCHES, CRS_TRAVAIL, LIDAR, PRODUITS, TRAVAIL

PAS = 0.5
N = int(CARRE / PAS)
SORTIE = TRAVAIL / "sol"
CADRE = from_origin(CARRE_X0, CARRE_Y0 + CARRE, PAS, PAS)
CARRE_BOITE = shapely.box(CARRE_X0, CARRE_Y0, CARRE_X0 + CARRE, CARRE_Y0 + CARRE)
PETITS_FONDS = (103, 104)       # classes SHOM : points sous l'eau
PORTEE = 14.0                   # m : on cherche le bord de la chaussée jusque-là
# Demi-largeur quand aucun bord n'est trouvé : estimée, et marquée comme telle
DEMI_LARGEUR = {"PRIMAIRE": 4.0, "EXPRESS": 4.5, "SECONDAIRE": 3.5, "TERTIAIRE": 3.0, "PIETON": 1.5}


def couche(nom, colonnes=None, altitude=False):
    """Une couche de la BD carto, dans le carré du pilote et dans le repère de travail."""
    boite = gpd.GeoSeries([CARRE_BOITE], crs=CRS_TRAVAIL)
    g = gpd.read_file(COUCHES, layer=nom, bbox=boite, columns=colonnes).to_crs(CRS_TRAVAIL)
    if not altitude:
        g.geometry = shapely.force_2d(g.geometry.values)
    return g[g.intersects(CARRE_BOITE)].reset_index(drop=True)


def quartiers():
    """Trois sortes de quartiers, d'après la carte « mode d'occupation du sol » du Pays (2018, Licence Ouverte 2.0) : industrie et port, équipements
    publics, et centre-ville. Le centre, déduit, réunit les îlots « mixte urbain » distants de moins de 260 m."""
    m = couche("mode_occupation_sol", ["niveau_4", "détail"])
    union = lambda k: shapely.union_all(shapely.make_valid(m.geometry.values[k]))
    mixte = union(m.niveau_4 == "Mixte urbain").buffer(130).buffer(-130)
    return {"industrie": union(m["détail"].isin(["Zone industrielle", "Zone portuaire", "Chantier naval", "Port de pêche", "Quai"])),
            "equipement": union(m.niveau_4 == "Equipement public"),
            "centre": shapely.union_all([p for p in shapely.get_parts(mixte) if p.area > 2e4])}


def dessiner(formes, valeur=1, partout=False, type_="uint8"):
    formes = [(f, valeur) if not isinstance(f, tuple) else f for f in formes]
    return rasterize(formes, (N, N), transform=CADRE, all_touched=partout, dtype=type_) if formes else np.zeros((N, N), type_)


def garder(nom, a):
    SORTIE.mkdir(parents=True, exist_ok=True)
    for reste in range(60, -1, -1):             # Windows refuse d'écrire un fichier qu'un autre calcul est en train de lire
        try:
            return np.save(SORTIE / f"{nom}.npy", a)
        except OSError:
            if not reste:
                raise
            time.sleep(5)


def lire(nom):
    return np.load(SORTIE / f"{nom}.npy", mmap_mode="r")


def relief():
    """Altitude du sol au centre de chaque maille de 50 cm."""
    with rasterio.open(PRODUITS / "relief_pilote.tif") as s:
        z = s.read(1)
    c = (np.arange(N) + .5) * PAS
    return ndi.map_coordinates(z, np.meshgrid(c, c, indexing="ij"), order=1, mode="nearest").astype("f4")


def _points(fichier):
    l = laspy.read(fichier)
    x, y = np.asarray(l.x) - CARRE_X0, CARRE_Y0 + CARRE - np.asarray(l.y)
    j, i = np.floor(x / PAS).astype("i4"), np.floor(y / PAS).astype("i4")
    k = (i >= 0) & (i < N) & (j >= 0) & (j < N)
    return (i[k].astype("i8") * N + j[k]), np.asarray(l.z)[k].astype("f4"), np.asarray(l.intensity)[k].astype("f4"), np.asarray(l.classification)[k]


def grilles():
    z0 = relief().ravel()
    somme, nb = np.zeros(N * N, "f4"), np.zeros(N * N, "u2")
    haut, dessus = np.full(N * N, np.nan, "f4"), np.zeros(N * N, "f4")

    with ThreadPoolExecutor(4) as ex:
        for q, z, i, c in ex.map(_points, sorted((LIDAR / "sol").glob("*.laz"))):
            sec = ~np.isin(c, PETITS_FONDS)
            np.add.at(somme, q[sec], i[sec])
            np.add.at(nb, q[sec], 1)
        for q, z, i, c in ex.map(_points, sorted((LIDAR / "sursol").glob("*.laz"))):
            ordre = np.argsort(z, kind="stable")       # le point le plus haut écrase les autres
            q, z, i = q[ordre], z[ordre], i[ordre]
            h = z - z0[q]
            mieux = ~(haut[q] >= h)
            haut[q[mieux]], dessus[q[mieux]] = h[mieux], i[mieux]
    garder("brillance_sol", np.where(nb > 0, somme / np.maximum(nb, 1), np.nan).reshape(N, N).astype("f4"))
    garder("brillance_dessus", np.where(np.isfinite(haut), dessus, np.nan).reshape(N, N).astype("f4"))
    garder("hauteur", haut.reshape(N, N))
    print(f"mailles à terre avec un point au sol : {100 * (nb[z0 > .2] > 0).mean():.0f} %, avec un point au-dessus : "
          f"{100 * np.isfinite(haut[z0 > .2]).mean():.0f} %", flush=True)


def chaussees():
    """Chaussée : de chaque point de l'axe, tous les 2 m, on va à gauche et à droite jusqu'au premier bord relevé.
    Un tronçon : classe, sens, puis est, nord, largeur à gauche, à droite, et l'altitude relevée de l'axe (vide sur un pont ou un gué)."""
    axes = couche("routes", ["classement", "position_sol", "sens"], altitude=True)
    axes = axes[~axes.position_sol.isin(["TUNNEL"])]
    axes["classement"] = axes.classement.fillna("INDETERMINE")
    bords = couche("limites_route", ["position_sol"])
    seg = shapely.get_parts(bords[bords.position_sol != "TUNNEL"].geometry.values)
    arbre = shapely.STRtree(seg)
    quads, ordre, estime, total, troncons = [], [], 0, 0, []
    rang = {"PIETON": 1, "SERVICE": 2, "INDETERMINE": 2, "PISTE4-4": 2}
    for classe, sens, position, geo in zip(axes.classement, axes.sens, axes.position_sol, axes.geometry):
        for l in shapely.get_parts(geo):
            sommets = shapely.get_coordinates(l, include_z=True)
            cumul = np.r_[0, np.cumsum(np.hypot(*np.diff(sommets[:, :2], axis=0).T))]
            l = shapely.force_2d(l)
            if l.length < 1:
                continue
            d = np.linspace(0, l.length, max(2, int(l.length / 2) + 1))
            p = shapely.get_coordinates(shapely.line_interpolate_point(l, d))
            t = np.gradient(p, axis=0)
            t /= np.maximum(np.hypot(*t.T), 1e-9)[:, None]
            g = np.c_[-t[:, 1], t[:, 0]]
            largeur = []
            for cote in (1, -1):
                rayon = shapely.linestrings(np.stack([p, p + cote * PORTEE * g], 1))
                a, b = arbre.query(rayon, predicate="intersects")
                dist = np.full(len(p), np.nan)
                if len(a):
                    x = shapely.distance(shapely.points(p[a]), shapely.intersection(rayon[a], seg[b]))
                    np.fmin.at(dist, a, np.where(x > .8, x, np.nan))
                largeur.append(dist)
            defaut = DEMI_LARGEUR.get(classe, 2.5)
            w = []
            for v in largeur:
                med = np.nanmedian(v) if np.isfinite(v).any() else defaut
                # Un trou dans le bord (carrefour, entrée) ne doit pas élargir la rue : on s'écarte peu de la médiane du tronçon
                bon = np.isfinite(v) & (v < 1.8 * med + .5)
                total, estime = total + len(v), estime + (0 if np.isfinite(v).any() else len(v))
                v = np.where(bon, v, np.nan)
                v = pd.Series(v).interpolate(limit_direction="both").fillna(med).rolling(5, center=True, min_periods=1).median().to_numpy()
                w.append(v)
            G, D = p + w[0][:, None] * g, p - w[1][:, None] * g
            q = shapely.make_valid(shapely.polygons(np.stack([G[:-1], G[1:], D[1:], D[:-1]], 1)))
            quads += list(q)
            ordre += [rang.get(classe, 3)] * len(q)
            su = sommets[:, 2] > .01
            z = np.interp(d, cumul[su], sommets[su, 2]) if su.any() and position not in ("PASS_SUP", "PASS_INF", "PASSAGE_GUE") else np.full(len(d), np.nan)
            troncons.append((classe, str(sens), np.c_[p, w[0], w[1], z]))
    return quads, np.array(ordre), troncons, estime / total


def routes():
    quads, ordre, troncons, estime = chaussees()
    r = np.zeros((N, N), "u1")
    for v in (1, 2, 3):         # 1 allée piétonne, 2 desserte, 3 rue
        k = np.nonzero(ordre == v)[0]
        r = np.maximum(r, dessiner([quads[i] for i in k], v))
    # Carrefours : les petits vides entre deux rues se referment
    plein = ndi.binary_closing(r == 3, ndi.generate_binary_structure(2, 1), iterations=4)
    r[plein & (r < 3)] = 3
    garder("routes", r)
    np.savez(SORTIE / "troncons.npz", classe=[t[0] for t in troncons], sens=[t[1] for t in troncons],
             fin=np.cumsum([len(t[2]) for t in troncons]), points=np.concatenate([t[2][:, :4] for t in troncons]))      # est, nord, largeur à gauche, à droite
    print(f"chaussée : {(r == 3).sum() * PAS ** 2 / 1e4:.0f} ha de rues, {(r == 2).sum() * PAS ** 2 / 1e4:.0f} ha de dessertes ; "
          f"largeur estimée faute de bord relevé : {100 * estime:.0f} %", flush=True)


if __name__ == "__main__":
    for f in sys.argv[1:] or ("grilles", "routes"):
        globals()[f]()
