"""Choisit la hauteur de chaque bâtiment, et produit les volumes et la table d'attributs.

`source_hauteur`, dans l'ordre de préférence :
  lidar_2015      toit reconstruit depuis le LiDAR (script 31), à plusieurs niveaux et pans. Refait là où roofer avait suivi un arbre, ou là où le
                  SHOM a classé le toit dans le sol : `reprise` dit pourquoi (arbre, toit_au_sol, bord_du_carre),
                  `part_deduite` quelle part de ce toit le laser n'a pas vue : prolongée d'un pan voisin
  contour_bdcarto toit plat à la médiane du Z du contour (altitude de la gouttière, mesurée sur photo aérienne)
  osm_hauteur     toit plat à la hauteur saisie dans OpenStreetMap
  estimee         toit plat à 3 m par étage connu, sinon 3 m : rien n'a été mesuré
Le toit d'une cuve ronde est refait en cône ou en dôme quand il suit mieux les points laser que les pans du script 31.
Les bâtiments d'OpenStreetMap restent dans leurs propres fichiers (licence ODbL).
Sorties, dans data/produits :
  gltf/batiments/*.glb, gltf/batiments_osm/*.glb (tuiles de 200 m), gltf/batiments.json (positions)
  batiments.gpkg, batiments_osm.gpkg (emprises et attributs)
  unreal/batiments.json, unreal/batiments_osm.json (table lue au clic, en cm, repère d'Unreal)
  docs/rapports/batiments_modele.json
Usage : python scripts/33_batiments.py
"""
import importlib
import json
import zlib
from collections import defaultdict
from pathlib import Path

import geopandas as gpd
import laspy
import mapbox_earcut
import numpy as np
import pandas as pd
import rasterio
import shapely
from scipy import ndimage as ndi
from shapely.geometry import box

import maillage as m
from commun import BATI, CARRE, CARRE_X0, CARRE_Y0, COUCHES, CRS_TRAVAIL, ORIGINE, PILOTE, PRODUITS, RAPPORTS, TRAVAIL

COTE = 200                  # m : tuile de bâtiments
RMSE_SUR, RMSE_MAX = 1.0, 3.0   # m : au-delà de la première, le contour doit confirmer le LiDAR
ACCORD = 3.0                # m : écart admis entre toit LiDAR et Z du contour dans ce cas
PETITE_TOUR = 60            # m²
PETIT, PROLONGE = 60, .25    # m² ; part prolongée : un toit refait plus petit ou moins bien vu doit être confirmé par le contour, ou c'est un bout d'arbre
LISSE, COUVERT = .5, .5     # ou alors : part du toit où le laser voit une surface nette (toits connus : 72 à 97 %, arbres : 4 à 17 %), et part vue
# Moins de la moitié du toit est lisse (gradins, coursives, lanterneaux), mais les niveaux de l'immeuble se lisent sur l'image du laser : vérifiés un par un
VUS = {"BD115546", "BD59207", "BD61606", "BD67245", "BD49866", "BD34397", "BD103154", "BD96265"}
H_MIN, H_MAX = 2.0, 60.0    # hauteur plausible déduite du contour (audit)
ETAGE = 3.0                 # m : hauteur supposée d'un niveau
FONDATION = 0.5             # m : les murs descendent sous le point le plus bas du terrain
SOURCES = {"lidar_2015": 1, "contour_bdcarto": 2, "estimee": 3, "osm_hauteur": 4}
# Au-dessus de l'eau : altitude du plancher, lue au laser autour et sous le toit. Les murs s'arrêtent là ; 78_rues.py pose la plate-forme et ses pieux
PLANCHERS = {"BD42131": 1.3, "BD83653": 1.3, "BD113965": 1.45}
# Aucun point laser hors de l'eau dans ces trois contours, et le fond, à 9-13 m, se lit au travers : sans doute des bateaux à quai le jour de la photo.
# Ils ne sont pas dessinés
FLOTTANTS = {"BD56507", "BD60110", "OSMf72d80e5305c4a62a2efcdf4d4c0b03c_0"}
ROND, ROND_TOIT, ERREUR_ROND = .93, .97, .4     # 4πA/P² d'une cuve, d'un contour assez rond pour un toit de révolution ; m : erreur au-delà de laquelle il est essayé


T31 = importlib.import_module("31_toits")
MODELES = importlib.import_module("80_monuments").MODELES                           # volumes dessinés sur les points laser, un par un
MONUMENTS = importlib.import_module("80_monuments").SANS_AJOUT


def entretenu(teinte):
    """La teinte la plus proche qui donne un toit du même genre, sans rouille ni tôle changée. Le tirage est celui de la matière du toit (ue/sol.py)."""
    k = np.modf(np.arange(256)[:, None] / 255 * (97.31, 61.73, 211.9, 331.7) + (.13, .71, .37, .05))[0]
    genre = np.digitize(k[:, 0], (.40, .86))
    bon = np.flatnonzero((k[:, 3] < .29) & (genre == genre[teinte]))
    return int(bon[np.abs(k[bon, 1:3] - k[teinte, 1:3]).sum(1).argmin()])
LUES = list(enumerate(json.loads((PRODUITS / "facades.json").read_text(encoding="utf-8")), 1))                        # 45_facades.py
FICHES = {f["id_bati"]: (k, f) for k, f in LUES if "cap" not in f}
NATURES = {k: {7: 2, 8: 2}.get(f["style"], 1) for k, f in LUES}                                                     # bardage et cuve : en tôle
PIGNONS = {}                                                                                                        # id_bati : [(numéro, direction du mur)]
for k, f in LUES:
    if "cap" in f:
        PIGNONS.setdefault(f["id_bati"], []).append((k, (np.sin(np.radians(f["cap"])), np.cos(np.radians(f["cap"])))))


def trianguler(anneaux):
    """Polygone plan de l'espace, trous compris -> sommets et triangles tournés vers l'extérieur."""
    p = np.concatenate(anneaux)
    a = anneaux[0]
    n = np.cross(a, np.roll(a, -1, 0)).sum(0)
    l = np.linalg.norm(n)
    if len(a) < 3 or l < 1e-6:
        return None
    n /= l
    u = np.cross([0, 0, 1.0], n) if abs(n[2]) < 0.999 else np.array([1.0, 0, 0])
    u /= np.linalg.norm(u)
    q = np.stack([p @ u, p @ np.cross(n, u)], 1)
    t = mapbox_earcut.triangulate_float64(q - q[0], np.cumsum([len(r) for r in anneaux]).astype("u4")).reshape(-1, 3)
    if not len(t):
        return None
    v = q[t]
    aire = (v[:, 1, 0] - v[:, 0, 0]) * (v[:, 2, 1] - v[:, 0, 1]) - (v[:, 1, 1] - v[:, 0, 1]) * (v[:, 2, 0] - v[:, 0, 0])
    t = np.where((aire < 0)[:, None], t[:, ::-1], t).astype("i8")
    return p, t, np.repeat(n[None], len(p), 0), q


def toit_principal(parts):
    """Altitude sous laquelle se trouvent 90 % de la surface du toit : ni antenne, ni clocher, ni cage d'escalier."""
    a = np.array(parts)
    a = a[np.argsort(a[:, 0])]
    c = np.cumsum(a[:, 1])
    return float(a[np.searchsorted(c, 0.9 * c[-1]), 0])


def faces_lidar(geo, sommets, h_sol, z_bas, z_max):
    """Surfaces du volume de roofer. Le socle descend sous le terrain ; la dalle du bas est retirée.
    Un petit pan prolongé au-dessus du plus haut point mesuré est coupé à cette hauteur."""
    s = sommets.copy()
    s[:, 2] = np.minimum(s[:, 2], z_max + 0.3)
    s[np.abs(s[:, 2] - h_sol) < 0.002, 2] = z_bas - FONDATION
    types = [x["type"] for x in geo["semantics"]["surfaces"]]
    for coque, valeurs in zip(geo["boundaries"], geo["semantics"]["values"]):
        for face, v in zip(coque, valeurs):
            if types[v] != "GroundSurface":
                yield types[v] == "RoofSurface", [s[r] for r in face]


def faces_plates(poly, z_toit, z_bas):
    poly = shapely.geometry.polygon.orient(poly)
    a = [np.asarray(r.coords)[:-1] for r in (poly.exterior, *poly.interiors)]
    yield True, [np.c_[r, np.full(len(r), z_toit)] for r in a]
    for r in a:
        for p, q in zip(r, np.roll(r, -1, 0)):
            if np.hypot(*(q - p)) > 1e-3:
                yield False, [np.array([[*p, z_bas - FONDATION], [*q, z_bas - FONDATION], [*q, z_toit], [*p, z_toit]])]


def faces_pans(poly, pans, z_bas):
    """Volume sous des pans qui se partagent l'emprise : un mur par côté du contour, une joue entre deux pans voisins de hauteur différente."""
    poly = shapely.geometry.polygon.orient(poly)
    sens = lambda a, gauche: a if shapely.is_ccw(shapely.linearrings(a[:, :2])) == gauche else a[::-1]
    pans = [[sens(np.asarray(a), k == 0) for k, a in enumerate(p)] for p in pans]
    yield from ((True, p) for p in pans)
    formes = shapely.make_valid(np.array([shapely.Polygon(p[0][:, :2], [a[:, :2] for a in p[1:]]) for p in pans]))
    plans = []
    for p in pans:
        a = np.concatenate(p)
        m = a.mean(0)
        plans.append(np.r_[np.linalg.lstsq(a[:, :2] - m[:2], a[:, 2] - m[2], rcond=None)[0], m])
    z = lambda k, p: float(plans[k][:2] @ (p - plans[k][2:4]) + plans[k][4])
    traits = shapely.union_all([*shapely.boundary(formes), poly.boundary], grid_size=.005)       # au-delà de l'arrondi au millimètre des pans : deux bords voisins n'en font qu'un
    c, i = shapely.get_coordinates(shapely.get_parts(traits), return_index=True)
    k = i[1:] == i[:-1]
    p, q = c[:-1][k], c[1:][k]
    l = np.hypot(*(q - p).T)
    p, q, l = p[l > 2e-3], q[l > 2e-3], l[l > 2e-3]
    n, m = np.c_[p[:, 1] - q[:, 1], q[:, 0] - p[:, 0]] / l[:, None], (p + q) / 2                                    # n : vers la gauche de p -> q
    arbre, cote = shapely.STRtree(formes), np.full((2, len(p)), -1)
    for s, x in enumerate((m + .01 * n, m - .01 * n)):
        a, b = arbre.query(shapely.points(x), predicate="intersects")
        cote[s, a] = b
    dehors = (cote < 0).any(0) & (cote >= 0).any(0)
    for j in np.flatnonzero((cote >= 0).all(0) & (cote[0] != cote[1])):
        a, b = p[j], q[j]
        g, d = ([z(k, x) for x in (a, b)] for k in cote[:, j])
        e = np.subtract(g, d)
        if np.abs(e).max() < .02:
            continue
        t = e[0] / (e[0] - e[1]) if e[0] * e[1] < 0 else 1
        for u, v in ((0, t), (t, 1)):
            if v - u < 1e-6:
                continue
            A, B, gauche = a + u * (b - a), a + v * (b - a), e[0] * (1 - (u + v) / 2) + e[1] * (u + v) / 2 > 0
            h = lambda x, y: x[0] + (x[1] - x[0]) * y
            r = [[*A, min(h(g, u), h(d, u))], [*B, min(h(g, v), h(d, v))], [*B, max(h(g, v), h(d, v))], [*A, max(h(g, u), h(d, u))]]
            r = [x for x, y in zip(r, r[1:] + r[:1]) if np.linalg.norm(np.subtract(x, y)) > 1e-3]
            if len(r) > 2:
                yield False, [np.array(r if gauche else r[::-1])]
    p, q, l, qui, m = p[dehors], q[dehors], l[dehors], cote[:, dehors].max(0), m[dehors]
    for r in (np.asarray(a.coords)[:, :2] for a in (poly.exterior, *poly.interiors)):
        for a, b in zip(r[:-1], r[1:]):
            L = np.hypot(*(b - a))
            if L < 2e-3:
                continue
            u = (b - a) / L
            t = (m - a) @ u
            j = np.flatnonzero((np.abs((m - a) @ (-u[1], u[0])) < .008) & (t > 0) & (t < L) & (np.abs((q - p) @ u) > .9 * l))
            haut, fin = [], 0.
            for j in j[np.argsort(t[j])]:
                v, w = sorted(((p[j] - a) @ u, (q[j] - a) @ u))
                if w - fin > .005:                          # le bord d'un pan et le contour, à moins d'un centimètre l'un de l'autre, ne font qu'un mur
                    haut += [[*x, z(qui[j], x)] for x in (a + max(v, fin) * u, a + w * u)]
                    fin = w
            if not haut:
                continue
            haut = [x for x, y in zip(haut, [None, *haut]) if y is None or np.linalg.norm(np.subtract(x, y)) > 5e-3]
            k = [0, *(i for i in range(1, len(haut) - 1) if np.linalg.norm(np.cross(np.subtract(haut[i], haut[i - 1]), np.subtract(haut[i + 1], haut[i - 1]))) > .002), len(haut) - 1]
            haut = [haut[i] for i in k] if len(haut) > 2 else haut
            yield False, [np.array([[*haut[0][:2], z_bas - FONDATION], [*haut[-1][:2], z_bas - FONDATION], *haut[::-1]])]


def ouvrage(b, eau):
    """Cuve du port ou réservoir d'eau : contour presque rond, « bâtiment professionnel du secteur secondaire » de la BD carto (catégorie 1).
    L'usage du réservoir y est écrit ; celui de la cuve se déduit de la carte « mode d'occupation du sol » (industrie et port)."""
    p = b["geometry"]
    if b.get("categorie") != 1 or p.area < 25 or T31.rondeur(p) < ROND:
        return None
    return "reservoir" if b["id_source"] in eau else "cuve" if b["zone"] == "industrie" else None


def cylindre(p, role):
    """Vrai si le contour se lit comme un cercle : une cuve reconnue, ou seize côtés au moins et presque un disque."""
    return T31.rondeur(p) >= ROND if role else T31.rondeur(p) > ROND_TOIT and len(p.exterior.coords) > 16


def arrondir(f, c):
    """Normales du mur dirigées depuis l'axe c : la lumière tourne sans facettes autour d'une cuve. Le mur, lui, ne bouge pas."""
    n = f[0][:, :2] - c
    n /= np.hypot(*n.T)[:, None]
    if (f[2][:, :2] * n).sum(1).min() > .6:                                 # un ressaut entre deux toits garde la sienne
        f[2] = np.c_[n, np.zeros(len(n))]


def altitude(faces, q):
    """Altitude du toit au-dessus de chaque point."""
    z = np.full(len(q), np.nan)
    for toit, anneaux in faces:
        t = trianguler(anneaux) if toit else None
        for a, b, c in t[0][t[1]] if t else ():
            d = (b[0] - a[0]) * (c[1] - a[1]) - (c[0] - a[0]) * (b[1] - a[1])
            if abs(d) > 1e-9:
                u = ((q[:, 0] - a[0]) * (c[1] - a[1]) - (c[0] - a[0]) * (q[:, 1] - a[1])) / d
                v = ((b[0] - a[0]) * (q[:, 1] - a[1]) - (q[:, 0] - a[0]) * (b[1] - a[1])) / d
                k = (u >= -1e-6) & (v >= -1e-6) & (u + v <= 1 + 1e-6)
                z[k] = np.fmax(z[k], (a[2] + u * (b[2] - a[2]) + v * (c[2] - a[2]))[k])
    return z


def revolution(poly, anciennes, q, z_bas):
    """Toit rond refait en cône, ou en dôme si son profil est courbe, d'après les points laser q -> (faces, erreur, erreur des anciens pans).
    L'erreur ne porte que sur le toit : le laser voit aussi la robe de la cuve, et roofer compte ces échos-là. None si l'ancien toit est aussi bon,
    ou si moins de 80 % des points sont à 25 cm du profil : terrasse à édicule, toit à deux niveaux, arbre."""
    poly = shapely.geometry.polygon.orient(poly)
    c, rayon = np.array(poly.centroid.coords[0]), np.sqrt(poly.area / np.pi)
    q = q[shapely.contains_xy(poly.buffer(-max(.4, .06 * rayon)), q[:, 0], q[:, 1])]
    if len(q) < 50:
        return None
    _, i = np.unique(np.floor(q[:, :2] * 2), axis=0, return_inverse=True)
    dessus = np.full(i.max() + 1, -np.inf)
    np.maximum.at(dessus, i.ravel(), q[:, 2])
    q = q[q[:, 2] > dessus[i.ravel()] - 1]
    t, z = np.hypot(*(q[:, :2] - c).T) / rayon, q[:, 2]
    k = np.minimum((t ** 2 * 8).astype(int), 7)                              # huit couronnes de même surface : leur médiane donne le départ
    n = np.unique(k)
    pris = np.abs(z - np.interp(t, np.sqrt((n + .5) / 8), [np.median(z[k == j]) for j in n])) < .6
    for tol in (.6, .4, .3, .25, .25, .25):
        p = np.polyfit(t[pris], z[pris], 2)
        if abs(p[0]) < .2:                                                   # moins de 5 cm de flèche : un cône
            p = np.r_[0, np.polyfit(t[pris], z[pris], 1)]
        pris = np.abs(z - np.polyval(p, t)) < tol
    if pris.mean() <= .8:
        d = dome(q, c, rayon)
        if d is None:
            return None
        p, axe, vu = d
    r = np.array([0, 1]) if p[0] == 0 else np.arange(5) / 4
    h = np.minimum.accumulate(np.polyval(p, r))
    v = np.asarray(poly.exterior.coords)[:-1, :2]
    couronnes = [np.c_[c + (v - c) * x, np.full(len(v), y)] for x, y in zip(r, h)]
    faces = [(True, [np.array([couronnes[1][i], couronnes[1][i - len(v) + 1], [*c, h[0]]])]) for i in range(len(v))]
    faces += [(True, [np.array([e[i], e[i - len(v) + 1], d[i - len(v) + 1], d[i]])]) for d, e in zip(couronnes[1:], couronnes[2:]) for i in range(len(v))]
    faces += [f for f in faces_plates(poly, h[-1], z_bas) if not f[0]]
    if pris.mean() <= .8:
        e = np.polyval(p, np.hypot(*(q[vu, :2] - axe).T) / rayon) - z[vu]
        return faces, float(np.sqrt(np.mean(e ** 2))), np.inf
    neuf, ancien = altitude(faces, q) - z, altitude(anciennes, q) - z
    vu = np.isfinite(neuf) & np.isfinite(ancien)
    neuf, ancien = (float(np.sqrt(np.mean(e[vu] ** 2))) for e in (neuf, ancien))
    return (faces, neuf, ancien) if pris.mean() > .8 and neuf < ancien - .005 else None


def dome(q, c, rayon):
    """Cuve dont le dôme porte passerelles et tuyaux : le dôme est la surface du bas, et son axe n'est pas tout à fait celui du contour.
    Rend (profil selon la distance à l'axe, sur le rayon du contour), l'axe, et les points du dôme. None si on ne le reconnaît pas."""
    x, z = q[:, :2] - c, q[:, 2]
    X = np.c_[(x ** 2).sum(1), x, np.ones(len(x))]
    milieu = np.hypot(*x.T) < .8 * rayon
    _, i = np.unique(np.floor(x), axis=0, return_inverse=True)
    i = i.ravel()
    bas = np.array([np.percentile(z[i == k], 20) for k in range(i.max() + 1)])[i]
    pris = milieu & (np.abs(z - bas) < .3)
    for tol in (.8, .5, .35, .25, .25, .25):
        if pris.sum() < 50:
            return None
        a = np.linalg.lstsq(X[pris], z[pris], rcond=None)[0]
        e = z - X @ a
        pris = milieu & (np.abs(e) < tol)
    if a[0] >= 0 or (e[milieu] < -.25).mean() > .15 or pris.sum() < .4 * milieu.sum():
        return None
    axe = -a[1:3] / (2 * a[0])
    if np.hypot(*axe) > .15 * rayon:
        return None
    bord = min(np.percentile(np.hypot(*(x[np.abs(e) < .25] - axe).T), 99), rayon)
    return np.array([a[0] * bord ** 2, 0, a[3] - a[0] * axe @ axe]), c + axe, pris


def lire_points(g):
    """Altitude du troisième point LiDAR le plus haut de chaque emprise : le sommet réel, sans point isolé. Et toit nettement vu, ou non :
    sur 1,5 m, l'altitude varie de moins de 25 cm. Un feuillage n'y arrive presque jamais. Et tous les points des contours ronds."""
    n = T31.CADRE * 2
    cases = T31.rang_des_emprises(g.geometry.values)
    haut, dessus = np.full((len(g) + 1, 3), -np.inf), np.full((n, n), -99., "f4")
    rond, ronds = np.r_[False, [T31.rondeur(p) > ROND_TOIT and len(p.exterior.coords) > 15 for p in g.geometry]], []
    for f in (TRAVAIL / "toits_points").glob("*.laz"):
        l = laspy.read(f)
        k = np.asarray(l.classification) == 6
        i, j = np.floor((T31.CADRE_Y1 - np.asarray(l.y)[k]) * 2).astype(int), np.floor((np.asarray(l.x)[k] - T31.CADRE_X0) * 2).astype(int)
        d = (i >= 0) & (j >= 0) & (i < n) & (j < n)
        qui, z = cases[i[d], j[d]], np.asarray(l.z)[k][d]
        np.maximum.at(dessus, (i[d], j[d]), z)
        c = rond[qui]
        ronds.append(np.c_[np.asarray(l.x)[k][d][c], np.asarray(l.y)[k][d][c], z[c], qui[c]])
        for r in range(3):              # le plus haut, puis le suivant, sur les points restants
            m = np.full(len(g) + 1, -np.inf)
            np.maximum.at(m, qui, z)
            haut = -np.sort(-np.c_[haut, m], 1)[:, :3]
            garde = z < m[qui]
            qui, z = qui[garde], z[garde]
    vu = dessus > -50
    nb = ndi.uniform_filter(vu.astype("f4"), 3) * 9
    m1, m2 = (ndi.uniform_filter(np.where(vu, dessus, 0) ** e, 3) * 9 / np.maximum(nb, 1) for e in (1, 2))
    lisse = vu & (nb >= 5) & (m2 - m1 ** 2 < .25 ** 2)
    aire, total, net = (np.bincount(cases[q], minlength=len(g) + 1)[1:] for q in (cases > 0, vu, lisse))
    ronds = np.concatenate(ronds)
    return (dict(zip(g.id_bati, haut[1:, 2])), dict(zip(g.id_bati, g.id_bati.isin(VUS).values | (net > LISSE * total) & (total > COUVERT * aire) & (aire > 200))),
            {g.id_bati.iloc[i - 1]: ronds[ronds[:, 3] == i, :3] for i in np.flatnonzero(rond)})


def choisir(b, a, geos, net, repris):
    """Renvoie (source_hauteur, altitude du toit plat ou None)."""
    z = b.get("z_contour", np.nan)
    z_ok = np.isfinite(z) and not b.get("contour_sans_z", True)
    if repris:                                              # sans pans : le laser n'a vu qu'un arbre, ou trop peu du toit
        if repris.get("pans") and (z_ok and abs(repris["z50"] - z) < ACCORD or b["geometry"].area > PETIT and repris["prolonge"] < PROLONGE):
            return "lidar_2015", None
        geos = []
    if geos and a["rf_extrusion_mode"] == "standard" and None not in (a["rf_rmse_lod22"], a["rf_h_roof_50p"]):
        if a["rf_rmse_lod22"] <= RMSE_SUR or (
                a["rf_rmse_lod22"] <= RMSE_MAX and (net or z_ok and abs(a["rf_h_roof_50p"] - z) < ACCORD)):
            return "lidar_2015", None
    # Une tour plus haute que large, sans un point laser dessus : le relevé a sans doute pris la cime d'un arbre
    tour = z_ok and not np.isfinite(b.get("_sommet", np.nan)) and b["geometry"].area < PETITE_TOUR and z - b["z_sol"] > 1.2 * b["geometry"].area ** .5
    if z_ok and not tour:
        h = z - b["z_sol"]
        # Terrain en pente : le toit est mesuré, c'est l'altitude du sol qui varie sous le bâtiment
        if H_MIN <= h <= H_MAX or (h > 0.5 and H_MIN <= z - b["z_bas"] <= H_MAX):
            return "contour_bdcarto", z
    if np.isfinite(b.get("height") or np.nan):
        return "osm_hauteur", b["z_sol"] + b["height"]
    n = b.get("num_floors")
    return "estimee", b["z_sol"] + ETAGE * (n if n and np.isfinite(n) else 1)


def genre(b, surface, etages):
    """Type de façade, faute de photo : 0 maison, 1 immeuble, 2 atelier ou entrepôt, 3 abri. Déduit, jamais mesuré."""
    zone = b.get("zone")
    if b["id_bati"] in PLANCHERS or surface < 25 or b["z_sol"] < -1 or (b["z_sol"] < .1 and surface > 150):     # au-dessus de l'eau : passerelle couverte, ponton ou bateau à quai, sans étages ni fenêtres
        return 3
    if zone == "industrie" and surface > 120 and etages <= 3:
        return 2
    if etages >= 3 or (zone == "centre" and surface > 150) or (zone == "equipement" and surface > 300):
        return 1
    return 2 if surface > 900 and etages <= 2 else 0


def zoner(g):
    """Quartier de chaque bâtiment : centre, industrie, equipement, ou rien."""
    p, r = g.geometry.representative_point(), np.full(len(g), "", object)
    for nom, forme in importlib.import_module("36_sol").quartiers().items():
        r[shapely.contains_xy(forme, p.x, p.y)] = nom
    return r


BOSSE = .30                     # m : au-delà, le terrain qui monte devant le milieu d'un mur relève aussi le pied de la façade


def ligne_de_pied(z):
    """Hauteur du pied aux deux bouts d'un mur, le sol étant lu à pas égaux d'un bout à l'autre. Droite d'un bout à l'autre, sauf si le sol la dépasse au milieu :
    alors la plus basse droite qui passe au-dessus, à BOSSE près. Sans cela, des fenêtres s'ouvraient sous la terre."""
    n = len(z) - 1
    y = z - BOSSE
    y[0], y[-1] = z[0], z[-1]
    if n < 2 or (y <= y[0] + (y[-1] - y[0]) * np.arange(n + 1) / n + 1e-6).all():
        return z[[0, -1]]
    c = [0]                                                         # enveloppe par le dessus : le segment qui passe au-dessus du milieu du mur
    for i in range(1, n + 1):
        while len(c) > 1 and (y[c[-1]] - y[c[-2]]) * (i - c[-2]) <= (y[i] - y[c[-2]]) * (c[-1] - c[-2]):
            c.pop()
        c.append(i)
    s = [((y[b] - y[a]) / (b - a), a) for a, b in zip(c, c[1:]) if a <= n / 2 <= b]
    pente, a = min(s, key=lambda x: abs(x[0]))
    return np.array([y[a] - pente * a, y[a] + pente * (n - a)])


def mur(pts, uv, nor, z_sol, sol):
    """Repères de la façade, en mètres : le long du mur et depuis le sol ; longueur et hauteur de la rive ; pied du mur à ses deux bouts.
    La rive est le plus bas des sommets hauts : rien ne sera dessiné dans un pignon.
    Le pied est lu sur le relief à 80 cm devant le mur, ou sur le toit d'en dessous : une porte s'ouvre au niveau du terrain."""
    z = pts[:, 2]
    bas = z.min()
    hauts = z[z > (bas + z.max()) / 2]
    n = len(pts)
    x = uv[:, 0] - uv[:, 0].min()
    a, b = pts[[x.argmin(), x.argmax()], :2] + nor[0, :2] * .8
    pied = ligne_de_pied(np.maximum(sol(a + (b - a) * np.linspace(0, 1, max(int(np.ceil(x.max())), 1) + 1)[:, None]), bas) - z_sol)
    return np.c_[x, z - z_sol], np.tile([x.max(), (hauts.min() if len(hauts) else z.max()) - z_sol], (n, 1)), np.tile(pied, (n, 1))


def balcon(f, etages, nature, fiche, teinte, arbre, formes, rues):
    """Vrai si ce mur porte des balcons (87_volumes.py) : façade à loggias, au moins un étage, et la place devant. Déduit, sauf la fiche d'une photo."""
    L = f[4][0, 0]
    if nature != 1 or etages < 2 or L < 3.5 or (fiche["style"] not in (2, 3) if fiche else not .35 <= (teinte / 255 * 97.3 + .31) % 1 < .72):
        return False
    n = f[2][0, :2]
    t = np.array([-n[1], n[0]])
    a = f[0][f[3][:, 0].argmin(), :2]
    devant = shapely.polygons([a + t * .2 + n * .1, a + t * (L - .2) + n * .1, a + t * (L - .2) + n * 1.9, a + t * .2 + n * 1.9])
    k = arbre.query(devant, predicate="intersects")
    return shapely.area(shapely.intersection(formes[k], devant)).sum() < .1 and not shapely.intersects(rues, devant)


def produire(couche, dossier):
    g = gpd.read_file(TRAVAIL / "emprises.gpkg", layer=couche)
    g = g[~g.id_bati.isin(FLOTTANTS)].reset_index(drop=True)
    S = importlib.import_module("36_sol")
    arbre, bord = shapely.STRtree(g.geometry.values), S.SORTIE / "chaussee.wkb"
    if bord.exists():
        rues = shapely.from_wkb(bord.read_bytes())
    else:                                                                  # 78_rues.py passe après : sur un PC neuf, des chaussées de 8 m en attendant
        rues = shapely.union_all(S.couche("routes").geometry.values).buffer(4)
        print("Premier calcul : les balcons seront plus justes en relançant 33 et la suite une fois 78_rues.py passé")
    shapely.prepare(rues)
    g["zone"] = zoner(g)
    toits, (sommets, nets, ronds) = T31.lire_roofer(couche), lire_points(g)
    repris = json.loads(T31.REPRIS.read_text(encoding="utf-8"))
    s = gpd.read_file(BATI, layer="bati", columns=["id_source", "sous_categorie"], ignore_geometry=True)
    eau = set(s.id_source[s.sous_categorie == "STOCK_EAU_POTABLE"]) if couche == "bdcarto" else set()
    paquets, lignes = defaultdict(lambda: {True: [], False: []}), []
    with rasterio.open(PRODUITS / "relief_pilote.tif") as r:                # noeuds au mètre, premier noeud sur le coin nord-ouest
        z = r.read(1)
    relief = lambda q: ndi.map_coordinates(z, [CARRE_Y0 + CARRE - q[:, 1], q[:, 0] - CARRE_X0], order=1)
    sol = lambda q: relief(np.clip(q, (CARRE_X0 + 1, CARRE_Y0 + 1), (CARRE_X0 + CARRE - 1, CARRE_Y0 + CARRE - 1)))
    for b in g.to_dict("records"):
        if b["id_bati"] in PLANCHERS:                                       # le pied du mur se cache dans l'épaisseur de la plate-forme
            b["z_sol"], b["z_bas"] = PLANCHERS[b["id_bati"]], PLANCHERS[b["id_bati"]] + FONDATION - .15
        a, geos, s = toits.get(b["id_bati"], ({}, [], None))
        refait = repris.get(b["id_bati"], {}) if b["id_bati"] not in VUS else {}
        b["_sommet"] = sommets[b["id_bati"]]
        source, z_plat = choisir(b, a, geos, nets[b["id_bati"]], refait)
        p = b["geometry"].representative_point()
        i, j = (int(np.clip(v, 0, CARRE - 1) // COTE) for v in (CARRE_Y0 + CARRE - p.y, p.x - CARRE_X0))            # à cheval sur le bord du carré : tuile la plus proche
        modele = MODELES.get(b["id_bati"])
        if modele:
            faces = modele[0]()
        elif refait.get("pans") and source == "lidar_2015":
            faces = list(faces_pans(b["geometry"], refait["pans"], b["z_bas"]))
        elif source == "lidar_2015":
            faces = [f for geo in geos for f in faces_lidar(geo, s, a["rf_h_ground"], b["z_bas"], max(sommets[b["id_bati"]], a["rf_h_roof_max"]))]
        else:
            faces = list(faces_plates(b["geometry"], z_plat, b["z_bas"]))
        rond = None
        if b["id_bati"] in ronds and source == "lidar_2015" and not refait and a["rf_rmse_lod22"] > ERREUR_ROND and not modele:
            rond = revolution(b["geometry"], faces, ronds[b["id_bati"]], b["z_bas"])
            faces = rond[0] if rond else faces
        contour, rive = shapely.geometry.polygon.orient(b["geometry"]).exterior, []
        parts, du_batiment = [], []
        teinte, haut, n_tri = zlib.crc32(b["id_bati"].encode()) % 256, -np.inf, 0
        teinte_toit = entretenu(teinte) if b["id_bati"] in MONUMENTS else teinte
        for toit, anneaux in faces:
            t = trianguler(anneaux)
            if t is None:
                continue
            pts, tri, nor, uv = t
            if toit:
                haut = max(haut, pts[:, 2].max())
                v = pts[tri]
                aire = np.abs(np.cross(v[:, 1] - v[:, 0], v[:, 2] - v[:, 0])[:, 2]) / 2
                parts += zip(v[:, :, 2].max(1), aire + 1e-6)
                rive.append(pts[shapely.distance(shapely.points(pts[:, :2]), contour) < 0.3, 2])
            murs = (uv - uv.min(0), None, None) if toit else mur(pts, uv, nor, b["z_sol"], sol)
            du_batiment.append((toit, [pts, tri, nor, *murs]))
            n_tri += len(tri)
        if modele:
            rive = [np.array([modele[1]])]
        z_rive = float(np.median(np.concatenate(rive))) if any(map(len, rive)) else haut
        # Un immeuble a plusieurs hauteurs de mur : le nombre d'étages se compte mur par mur, sur un même pas
        hm = np.array(sorted((f[4][0, 1], f[4][0, 0]) for toit, f in du_batiment if not toit) or [(ETAGE, 1.)])
        murs_h = float(hm[np.searchsorted(np.cumsum(hm[:, 1]), .75 * hm[:, 1].sum()), 0])
        role = ouvrage(b, eau)
        numero, fiche = FICHES.get(b["id_bati"]) or FICHES.get(role) or (0, None)
        etages = (fiche and fiche["etages"]) or int(np.clip(round(murs_h / ETAGE), 1, 30))
        pas = max(murs_h, 2.) / etages
        nature = NATURES[numero] if fiche else genre(b, b["geometry"].area, etages)
        axe = b["geometry"].centroid.coords[0][:2] if not modele and cylindre(b["geometry"], role) else None
        for toit, f in du_batiment:
            n = next((k for k, d in PIGNONS.get(b["id_bati"], ()) if not toit and f[2][0, :2] @ d > .9), numero)
            if role and not toit:                                          # le tour se déroule d'une face à l'autre : les traces d'usure ne s'y répètent pas
                k = f[3][:, 0].argmin()
                f[3][:, 0] += contour.project(shapely.Point(f[0][k, :2]))
            if toit:
                paquets[i, j][toit].append((*f, [SOURCES[source] * 60, teinte_toit, 0, 255]))
                continue
            niveaux, sorte = int(np.clip(round(f[4][0, 1] / pas), 1, 30)), NATURES[n] if n else nature
            saillie = couche == "bdcarto" and not modele and balcon(f, niveaux, sorte, LUES[n - 1][1] if n else None, teinte, arbre, g.geometry.values, rues)
            if axe:
                arrondir(f, axe)
            paquets[i, j][toit].append((*f, [SOURCES[source] * 60, n or teinte, niveaux, sorte * 60 + bool(n) + 2 * saillie]))
        principal = toit_principal(parts)
        nom = b.get("nom") or (json.loads(b["names"]).get("primary") if isinstance(b.get("names"), str) else None)
        lignes.append({
            "id_bati": b["id_bati"], "id_source": b["id_source"], "nom": nom, "hauteur": round(haut - b["z_sol"], 2),
            "hauteur_toit": round(principal - b["z_sol"], 2), "source_hauteur": source, "z_sol": b["z_sol"],
            "z_toit": round(haut, 2), "z_rive": round(z_rive, 2) if any(map(len, rive)) else None, "etages_deduits": etages, "facade": ("maison", "immeuble", "atelier", "abri")[nature],
            "z_contour": b.get("z_contour") if not b.get("contour_sans_z", True) else None, "erreur_toit_m": modele[2]()["rmse_m"] if modele else round(rond[1] if rond else refait["rmse"] if refait else a["rf_rmse_lod22"], 2) if source == "lidar_2015" else None,
            "point_haut_lidar": round(sommets[b["id_bati"]] - b["z_sol"], 2) if np.isfinite(sommets[b["id_bati"]]) else None,
            "pans_de_toit": 1 if rond else (len(refait["pans"]) if refait else a.get("rf_roof_planes")) if source == "lidar_2015" else None,
            "reprise": None if modele else refait.get("motif"), "part_deduite": round(refait["prolonge"], 2) if refait.get("pans") and source == "lidar_2015" else None,
            "surface_m2": round(b["geometry"].area, 1), "tuile": f"{i}_{j}", "triangles": n_tri, "geometry": b["geometry"]})
    tuiles = []
    for (i, j), q in sorted(paquets.items()):
        c = (CARRE_X0 + j * COTE + COTE // 2, CARRE_Y0 + CARRE - i * COTE - COTE // 2)
        parties = []
        for toit, nom, couleur in ((True, "Toit", (.62, .6, .57)), (False, "Mur", (.85, .82, .76))):
            if not q[toit]:
                continue
            base = np.cumsum([0] + [len(x[0]) for x in q[toit]])
            parties.append({
                "nom": nom, "couleur": couleur,
                "sommets": m.vers_gltf(np.concatenate([x[0] for x in q[toit]]) - [*c, 0]),
                "triangles": np.concatenate([x[1] + d for x, d in zip(q[toit], base)]),
                "normales": m.vers_gltf(np.concatenate([x[2] for x in q[toit]])),
                "uv": np.concatenate([x[3] for x in q[toit]]),
                "couleurs": np.concatenate([np.tile(x[6], (len(x[0]), 1)) for x in q[toit]]),
                **({} if toit else {"uv1": np.concatenate([x[4] for x in q[toit]]), "uv2": np.concatenate([x[5] for x in q[toit]])})})
        nom = f"SM_{'Bati' if couche == 'bdcarto' else 'BatiOSM'}_{i}_{j}"
        m.ecrire_glb(PRODUITS / "gltf" / dossier / f"{nom}.glb", parties, {"est": c[0], "nord": c[1]})
        tuiles.append({"fichier": f"{dossier}/{nom}.glb", "est": c[0], "nord": c[1],
                       "triangles": int(sum(len(p["triangles"]) for p in parties)),
                       "position_unreal_cm": [100 * (c[0] - ORIGINE[0]), -100 * (c[1] - ORIGINE[1]), 0]})
    return gpd.GeoDataFrame(lignes, crs=CRS_TRAVAIL), tuiles


def table_unreal(d, chemin):
    """Attributs et contour extérieur en cm, repère d'Unreal (X est, Y sud), pour la recherche au clic."""
    def points(p):
        q = np.asarray(p.exterior.coords)[:-1]
        return np.rint(np.c_[q[:, 0] - ORIGINE[0], ORIGINE[1] - q[:, 1]] * 100).astype(int).ravel().tolist()
    r = [{"id": x.id_bati, "nom": x.nom if isinstance(x.nom, str) else "", "h": x.hauteur_toit, "hmax": x.hauteur, "src": x.source_hauteur, "sol": x.z_sol, "toit": x.z_toit,
          "err": None if pd.isna(x.erreur_toit_m) else x.erreur_toit_m, "p": points(x.geometry)} for x in d.itertuples()]
    chemin.parent.mkdir(parents=True, exist_ok=True)
    chemin.write_text(json.dumps(r, ensure_ascii=False, separators=(",", ":"), allow_nan=False), encoding="utf-8")


def bilan(d):
    l = d[d.source_hauteur == "lidar_2015"]
    return {"volumes": len(d), "objets_source": int(d.id_source.nunique()), "source_hauteur": d.source_hauteur.value_counts().to_dict(),
            "triangles": int(d.triangles.sum()),
            "toits_refaits": {k: int(n) for k, n in d.reprise[d.source_hauteur == "lidar_2015"].value_counts().items()},
            "toits_refaits_dont_plus_du_quart_deduit": int((l.part_deduite.astype(float) > .25).sum()),
            "toits_caches_par_un_arbre": int(((d.reprise == "arbre") & (d.source_hauteur != "lidar_2015")).sum()),
            "erreur_toit_lidar_m_centiles_50_75_90": [round(float(v), 2) for v in np.nanpercentile(l.erreur_toit_m.astype(float), [50, 75, 90])],
            "hauteur_toit_centiles_5_50_95_max": [round(float(v), 1) for v in (*np.percentile(d.hauteur_toit, [5, 50, 95]), d.hauteur_toit.max())],
            # Arbre, clocher ou mât vu par le laser et absent du volume
            "point_laser_plus_de_6m_au_dessus": int((l.point_haut_lidar.astype(float) - l.hauteur > 6).sum()),
            "point_le_plus_haut": round(float(d.hauteur.max()), 1)}


def main():
    bd, t1 = produire("bdcarto", "batiments")
    osm, t2 = produire("osm", "batiments_osm")
    voulus = {Path(t["fichier"]).name for t in t1 + t2}
    for x in ("batiments", "batiments_osm"):                                # tuiles d'un calcul précédent
        for f in (PRODUITS / "gltf" / x).glob("*.glb"):
            if f.name not in voulus:
                f.unlink()
    (PRODUITS / "gltf" / "batiments.json").write_text(json.dumps({"crs": CRS_TRAVAIL, "origine": ORIGINE, "tuiles": t1 + t2}, indent=1), encoding="utf-8")
    bd.to_file(PRODUITS / "batiments.gpkg", layer="batiments", driver="GPKG")
    osm.to_file(PRODUITS / "batiments_osm.gpkg", layer="batiments", driver="GPKG")
    table_unreal(bd, PRODUITS / "unreal" / "batiments.json")
    table_unreal(osm, PRODUITS / "unreal" / "batiments_osm.json")

    # Critère du brief : 100 % des contours du pilote affichés, ou la liste des absents
    pilote = gpd.GeoSeries([box(*PILOTE)], crs="EPSG:4326").to_crs(CRS_TRAVAIL).iloc[0]
    s = gpd.read_file(BATI, layer="bati", bbox=tuple(PILOTE)).to_crs(CRS_TRAVAIL)
    attendus = set(s.id_source[s.geometry.centroid.within(pilote)])
    p = bd[bd.id_source.isin(attendus)]
    r = {"carre_4096m": bilan(bd), "pilote_du_brief": bilan(p) | {
            "contours_attendus": len(attendus), 
            "absents": [{"id_source": int(v), "raison": f"contour de {s.area[s.id_source == v].iloc[0]:.2f} m² : erreur de saisie"
                         if s.area[s.id_source == v].iloc[0] < 0.5 else "à examiner"} for v in sorted(attendus - set(bd.id_source))],
            "sans_triangle": p.id_bati[p.triangles == 0].tolist()},
         "ajouts_openstreetmap": bilan(osm)}
    (RAPPORTS / "batiments_modele.json").write_text(json.dumps(r, indent=1, ensure_ascii=False), encoding="utf-8")
    print(json.dumps(r, indent=1, ensure_ascii=False))


if __name__ == "__main__":
    main()
