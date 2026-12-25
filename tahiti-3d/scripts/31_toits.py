"""Reconstruit la forme des toits à partir du LiDAR, avec roofer (3DBAG, GPLv3, exécuté par Docker).

1. Emprises : tous les bâtiments de la BD carto qui touchent le carré du pilote, plus ceux qu'OpenStreetMap
   est seul à connaître (dans une couche séparée : licence ODbL).
   Le SHOM a parfois classé un toit entier dans le sol, surtout dans les pentes : le relief y monte sur la maison. Ces
   toits sont reconnus, et le sol sous eux est repris tout autour (relief_sans_toits.tif, qui ne sert qu'aux bâtiments).
2. Points : le SHOM range toits et arbres dans une même classe. Un point est gardé comme toit s'il
   repose, avec ses voisins, sur une surface plane.
3. roofer ajuste des pans de toit et produit un volume par bâtiment.
4. Reprises : un pan de roofer posé sur un arbre se reconnaît à ses points, qui remplissent l'épaisseur au lieu de le toucher. Le toit y est refait
   avec les plans nets du nuage brut, souvent visibles sous le feuillage. Même chose, en entier, pour les toits classés dans le sol.
   Un bout de houppier resté dressé sur un toit bas est rabattu sur le pan voisin ; un clocher, une cage d'escalier ou un édicule ont une surface, ils restent.
Sorties, dans data/travail : emprises.gpkg, relief_sans_toits.tif, toits/*.city.jsonl, toits_repris.json
Usage : python scripts/31_toits.py [emprises] [points] [roofer] [reprises]   (sans argument : tout)
Sans Docker : python scripts/31_toits.py emprises points archive reprises (déballe les toits de calculs/)
"""
import importlib
import json
import shutil
import subprocess
import sys
import tarfile

import geopandas as gpd
import laspy
import numba
import numpy as np
import pandas as pd
import rasterio
import shapely
import shapely.affinity
from rasterio.features import rasterize
from rasterio.transform import from_origin
from scipy import ndimage as ndi
from scipy.spatial import cKDTree
from shapely.geometry import box

from commun import (BATI, CARRE, CARRE_X0, CARRE_Y0, CRS_TRAVAIL, LIDAR, OVERTURE, PRODUITS, RACINE, SURSOL,
                    TRAVAIL)

EMPRISES = TRAVAIL / "emprises.gpkg"
POINTS, TOITS = TRAVAIL / "toits_points", TRAVAIL / "toits"
RELIEF_NU, REPRIS = TRAVAIL / "relief_sans_toits.tif", TRAVAIL / "toits_repris.json"
IMAGE = "3dgi/roofer:v1.1.0-beta.2"
EPAISSEUR_MAX = 0.12       # m : écart type des 12 voisins à leur plan ; au-delà, feuillage
HAUTEUR_MIN = 1.8          # m au-dessus du sol : écarte voitures, murets, buissons
SURFACE_MIN = 0.5          # m² : en dessous, une erreur de saisie
SANS_DONNEE_MAX = 0.6      # part de l'emprise sans point de toit au-delà de laquelle roofer renonce
OSM_SURFACE_MIN = 50       # m² : en dessous, un bâtiment vu par OSM seul est trop incertain
OSM_RECOUVREMENT_MAX = 0.5  # part déjà couverte par la BD carto ; ce qui dépasse seul est ajouté
TOIT_AU_SOL = (.3, .5, 1.2)  # part des points de sol d'une emprise au-dessus de la gouttière moins 50 cm ; et leur hauteur, en m, sur le sol d'alentour
TOUR_BAS = 0.65            # ou part du contour où le sol, tout contre, est à plus de 1,2 m sous la gouttière
RAMPE = 2.0                # m : autour d'un toit classé dans le sol, le relief redescend en pente
FEUILLAGE = 0.3            # m : écart médian des points à leur pan. Moins de 10 cm sur un toit, plus de 40 dans un arbre, presque rien entre les deux
BOSSE_MIN = (2.0, 1.5)     # m² et m au-dessus de la gouttière : un pan de feuillage plus petit ou plus bas ne se voit pas
PAN_TOL, PAN_NET, PAN_MIN = 0.12, 0.6, 3.0   # m, part des points à 50 cm d'un plan qui sont à 10 cm, m² : ce qui fait un vrai pan (0,2 dans un volume plein)
PROLONGE_MAX = 0.5         # part du toit à plus de 1 m d'un point net : au-delà, on n'a pas vu le toit
RESSEMBLE = 0.25           # part des points à moins de 25 cm sans laquelle un reste de toit roofer ne vaut pas mieux que la gouttière
BOULE = (.8, .1)           # m : rayon où se mesure l'épaisseur du nuage, et seuil. Moins de 8 cm sur un toit, plus de 14 dans un houppier, presque rien entre
LAME = (1.5, 60)           # m au-dessus des pans voisins, m² : plus grand ou moins haut, ce n'est pas une lame de houppier
BAS = 7.0                  # m : toit assez bas pour qu'un arbre en dépasse ; plus haut, ce qui dépasse est une cage d'escalier ou une machine
SOUS_TOIT = 0.5            # m au-dessus du terrain nu, au moins, pour un pan rabattu
CULTE = 5                  # catégorie de la BD carto : un clocher n'est pas plus plat qu'un arbre
MAILLE = 0.5
GROS = 1500                # m² : au-delà, terrasses à poutres et machines : on garde les volumes, pas le détail
ROND = .97                 # 4πA/P² d'un contour assez rond pour un toit de révolution
CARRE_BOX = box(CARRE_X0, CARRE_Y0, CARRE_X0 + CARRE, CARRE_Y0 + CARRE)
MARGE = 320                # m : un bâtiment à cheval sur le bord du carré est traité en entier, le laser va plus loin
CADRE_X0, CADRE_Y1, CADRE = CARRE_X0 - MARGE, CARRE_Y0 + CARRE + MARGE, CARRE + 2 * MARGE      # coin nord-ouest, côté


def rondeur(p):
    return 4 * np.pi * p.area / p.length ** 2


def polygones(gdf):
    """Un polygone valide par ligne, trous compris. Une emprise en plusieurs morceaux donne plusieurs lignes."""
    gdf = gdf.assign(geometry=shapely.make_valid(shapely.force_2d(gdf.geometry.values)))
    gdf = gdf.explode(index_parts=False)
    gdf = gdf[(gdf.geom_type == "Polygon") & (gdf.area > SURFACE_MIN)]
    return gdf.assign(partie=gdf.groupby("id_source").cumcount())


def emprises():
    audit = importlib.import_module("20_audit_batiments")
    g = gpd.read_file(BATI, layer="bati").to_crs(CRS_TRAVAIL)
    g = g[g.geometry.intersects(CARRE_BOX)].set_index("id_source", drop=False)
    z = audit.z_du_contour(g)
    g = g[["id_source", "nom", "categorie", "mode_acq", "geometry"]].assign(
        z_contour=z.z_mediane, contour_sans_z=(z.nb_sommets == 0) | z.z_nul.fillna(True).astype(bool)).reset_index(drop=True)
    bd = polygones(g)
    bd["id_bati"] = "BD" + bd.id_source.astype(str) + np.where(bd.partie > 0, "_" + bd.partie.astype(str), "")

    o = gpd.read_file(OVERTURE, layer="batiments").to_crs(CRS_TRAVAIL)
    o = o[o.geometry.representative_point().within(CARRE_BOX)].reset_index(drop=True)
    o["geometry"] = shapely.make_valid(o.geometry.values)
    union = shapely.union_all(bd.geometry.values)
    part = shapely.area(shapely.intersection(o.geometry.values, union)) / o.area
    o = o[(o.area > OSM_SURFACE_MIN) & (part < OSM_RECOUVREMENT_MAX)]
    o["geometry"] = shapely.difference(o.geometry.values, shapely.buffer(union, 0.05))
    o = o.rename(columns={"id": "id_source"})
    garder = [c for c in ("id_source", "names", "height", "num_floors", "geometry") if c in o]
    osm = polygones(o[garder])
    osm = osm[(osm.area > 10) & (shapely.area(shapely.buffer(osm.geometry.values, -1)) > 0)]    # sans liserés
    osm["id_bati"] = "OSM" + osm.id_source.astype(str).str.replace("-", "") + "_" + osm.partie.astype(str)

    relief = relief_elargi()
    T = ~from_origin(CADRE_X0 - .5, CADRE_Y1 + .5, 1, 1)
    bd["toit_au_sol"], pied, relief = toits_classes_sol(bd, relief)
    osm["toit_au_sol"] = False
    with rasterio.open(RELIEF_NU, "w", driver="GTiff", height=CADRE + 1, width=CADRE + 1, count=1, dtype="float32", crs=CRS_TRAVAIL, transform=~T, tiled=True, compress="deflate", predictor=3) as s:
        s.write(relief, 1)
    print("toits que le SHOM a classés dans le sol :", int(bd.toit_au_sol.sum()))
    for d, nom in ((bd, "bdcarto"), (osm, "osm")):
        s = [sol_autour(p, relief, T) for p in d.geometry]
        d["z_sol"], d["z_bas"] = np.array(s).T
        if nom == "bdcarto":
            vu = np.isfinite(pied[:, 0])
            d.loc[vu, "z_sol"], d.loc[vu, "z_bas"] = pied[vu, 0].round(2), np.fmin(d.z_bas[vu], pied[vu, 1]).round(2)
        d.to_file(EMPRISES, layer=nom, driver="GPKG")
        print(nom, ":", len(d), "emprises,", d.id_source.nunique(), "objets source")


def relief_elargi():
    """Le relief à 1 m du carré, prolongé de MARGE tout autour par celui à 8 m."""
    with rasterio.open(PRODUITS / "relief_horizon.tif") as s:
        c, l = ~s.transform * (CADRE_X0, CADRE_Y1)
        n = CADRE // 8 + 2
        gros = s.read(1, window=((int(l), int(l) + n), (int(c), int(c) + n)))
        i, j = (np.arange(CADRE + 1) / 8 + v - .5 - int(v) for v in (l, c))
    z = ndi.map_coordinates(gros, np.meshgrid(i, j, indexing="ij"), order=1, mode="nearest").astype("f4")
    with rasterio.open(PRODUITS / "relief_pilote.tif") as s:
        z[MARGE:MARGE + CARRE + 1, MARGE:MARGE + CARRE + 1] = s.read(1)
    return z


def rang_des_emprises(geoms, marge=0.0):
    """Image de 50 cm du carré et de sa marge : rang de l'emprise plus un, 0 dehors."""
    formes = [(g, i) for i, g in enumerate(shapely.buffer(np.asarray(geoms), marge) if marge else geoms, 1) if not g.is_empty]
    return rasterize(formes, (2 * CADRE, 2 * CADRE), transform=from_origin(CADRE_X0, CADRE_Y1, .5, .5), dtype="int32")


def lire_semis(dossier, rang, classe=None):
    """Points d'un dossier qui tombent dans une emprise : est et nord depuis le coin nord-ouest du cadre, altitude ; et leur emprise."""
    tout = []
    for f in sorted(dossier.glob("*.laz")):
        l = laspy.read(f)
        k = np.ones(len(l), bool) if classe is None else np.asarray(l.classification) == classe
        p = np.c_[np.asarray(l.x)[k] - CADRE_X0, np.asarray(l.y)[k] - CADRE_Y1, np.asarray(l.z)[k]]
        p = p[(p[:, 0] >= 0) & (p[:, 0] < CADRE) & (p[:, 1] <= 0) & (p[:, 1] > -CADRE)]
        q = rang[(-p[:, 1] * 2).astype(int), (p[:, 0] * 2).astype(int)]
        tout.append((p[q > 0].astype("f4"), q[q > 0]))
    return np.concatenate([p for p, _ in tout]), np.concatenate([q for _, q in tout])


def toits_classes_sol(bd, relief):
    """Emprises dont les points « sol » sont en réalité ceux du toit : à hauteur de la gouttière de la BD carto, et au-dessus de ce que donne le sol
    d'alentour prolongé sous la maison. Rend un booléen par emprise, l'altitude du pied des murs (points de sol relevés tout contre), et le relief
    où le sol sous ces toits est repris tout autour."""
    diffuser = importlib.import_module("30_relief").diffuser
    zc = bd.z_contour.where(~bd.contour_sans_z).to_numpy(float)
    p, q = lire_semis(LIDAR / "sol", rang_des_emprises(bd.geometry.values, -.75), 101)
    haut = pd.Series(p[:, 2] > zc[q - 1] - TOIT_AU_SOL[1]).groupby(q - 1).agg(["mean", "size"])
    doute = haut.index[(haut["mean"] > TOIT_AU_SOL[0]) & (haut["size"] >= 8)]

    def sans(rangs):
        trou = rasterize([(x, 1) for x in shapely.buffer(bd.geometry.values[rangs], RAMPE)], relief.shape, transform=from_origin(CADRE_X0 - .5, CADRE_Y1 + .5, 1, 1), dtype="uint8") > 0
        return diffuser(np.where(trou, np.nan, relief).astype("f4"), trou)
    nu = sans(doute)
    saillie = pd.Series(p[:, 2] - nu[np.rint(-p[:, 1]).astype(int), np.rint(p[:, 0]).astype(int)]).groupby(q - 1).quantile(.75)     # encastrée dans la pente, la maison n'en sort que d'un côté
    suspect = np.isin(np.arange(len(bd)), doute)
    autour = np.where(rang_des_emprises(bd.geometry.values, -.5) > 0, 0, rang_des_emprises(shapely.buffer(bd.geometry.values, np.where(suspect, 2.5, 0))))
    p, q = lire_semis(LIDAR / "sol", autour, 101)
    k = suspect[q - 1] & (p[:, 2] < zc[q - 1] - TOIT_AU_SOL[2])
    p, q = p[k], q[k] - 1
    # Entre deux talus, le sol prolongé passe au-dessus de la maison : il suffit alors que le sol soit plus bas presque tout autour
    tour = pd.Series(np.floor(shapely.line_locate_point(shapely.boundary(bd.geometry.values[q]), shapely.points(p[:, :2] + (CADRE_X0, CADRE_Y1))))).groupby(q).nunique()
    seul = (tour > TOUR_BAS * bd.length.reindex(tour.index)) & (haut["size"].reindex(tour.index) > 2 * bd.area.reindex(tour.index))
    pris = np.isin(np.arange(len(bd)), np.r_[doute[saillie[doute] > TOIT_AU_SOL[2]], seul.index[seul]])
    k = pris[q]
    pied = pd.Series(p[k, 2]).groupby(q[k]).agg(["median", "size", lambda v: np.percentile(v, 2)])
    pied = pied[pied["size"] >= 10].reindex(range(len(bd)))
    return pris, pied.iloc[:, [0, 2]].to_numpy(float), sans(np.flatnonzero(pris))


def sol_autour(p, relief, T):
    """Médiane et minimum du terrain le long du contour, lu tous les mètres. Au-dessus de l'eau
    (passerelles, pontons), la hauteur se compte depuis le niveau de la mer, pas depuis le fond."""
    b = shapely.get_coordinates(shapely.segmentize(p.exterior, 1.0))
    c, l = T * (b[:, 0], b[:, 1])
    v = relief[np.clip(np.floor(l).astype(int), 0, relief.shape[0] - 1),
               np.clip(np.floor(c).astype(int), 0, relief.shape[1] - 1)]
    v = np.maximum(v, 0)
    return round(float(np.median(v)), 2), round(float(v.min()), 2)


@numba.njit(parallel=True, cache=True)
def epaisseur(p, voisins):
    """Écart type des voisins perpendiculairement à leur plan (plus petite valeur propre de la covariance)."""
    r = np.empty(len(voisins), "f4")
    for i in numba.prange(len(voisins)):
        q = p[voisins[i]]
        m = np.zeros(3)
        for v in q:
            m += v
        m /= len(q)
        c = np.zeros((3, 3))
        for v in q:
            d = v - m
            for a in range(3):
                for b in range(3):
                    c[a, b] += d[a] * d[b]
        r[i] = np.sqrt(max(np.linalg.eigvalsh(c / len(q))[0], 0))
    return r


def points():
    """Écrit un .laz par dalle : classe 2 le sol, classe 6 les toits, y compris ceux que le SHOM a classés dans le sol."""
    if POINTS.exists():
        shutil.rmtree(POINTS)
    POINTS.mkdir(parents=True)
    e = pd.concat([gpd.read_file(EMPRISES, layer=c)[["geometry", "toit_au_sol", *(["z_contour"] if c == "bdcarto" else [])]] for c in ("bdcarto", "osm")])
    with rasterio.open(RELIEF_NU) as s:
        relief, T = s.read(1), s.transform
    masque = lambda g: rasterize([(x, 1) for x in shapely.buffer(g.values, 0.3)], (2 * relief.shape[0], 2 * relief.shape[1]),
                                 transform=T * rasterio.Affine.scale(0.5), dtype="uint8")
    dedans, au_sol = masque(e.geometry), masque(e.geometry[e.toit_au_sol])
    # Dans la pente, le sol prolongé sous la maison peut passer au-dessus du toit : là, c'est la gouttière qui dit où il commence
    plafond = [(g, z - 1 - HAUTEUR_MIN) for g, z in zip(e.geometry[e.toit_au_sol].buffer(1), e.z_contour[e.toit_au_sol])]
    if plafond:
        relief = np.minimum(relief, rasterize(plafond, relief.shape, fill=9999, transform=T, dtype="float32"))
    total = {"sursol dans une emprise": 0, "toit": 0}
    for f in sorted(SURSOL.glob("*.laz")):
        las = laspy.read(f)
        x, y, z = (np.asarray(v) for v in (las.x, las.y, las.z))
        sol = LIDAR / "sol" / f.name
        g = np.empty((0, 3))
        if sol.exists():
            s = laspy.read(sol)
            k = np.asarray(s.classification) == 101
            g = np.c_[np.asarray(s.x)[k], np.asarray(s.y)[k], np.asarray(s.z)[k]]
            c, l = ~T * (g[:, 0], g[:, 1])
            k = (c >= 0) & (l >= 0) & (c < relief.shape[1]) & (l < relief.shape[0])
            k[k] = (au_sol[(2 * l[k]).astype(int), (2 * c[k]).astype(int)] == 1) & (g[k, 2] - relief[l[k].astype(int), c[k].astype(int)] > HAUTEUR_MIN)
            x, y, z = (np.r_[a, b] for a, b in zip((x, y, z), g[k].T))
            g = g[~k][::3]                                  # 3 points/m² suffisent
        c, l = ~T * (x, y)
        ok = (c >= 0) & (l >= 0) & (c < relief.shape[1]) & (l < relief.shape[0])
        ok[ok] = dedans[(2 * l[ok]).astype(int), (2 * c[ok]).astype(int)] == 1
        ok[ok] = z[ok] - relief[l[ok].astype(int), c[ok].astype(int)] > HAUTEUR_MIN
        if ok.sum() < 50:
            continue
        p = np.c_[x[ok] - x.min(), y[ok] - y.min(), z[ok]]
        plan = epaisseur(p, cKDTree(p).query(p, 12, workers=-1)[1]) < EPAISSEUR_MAX
        total["sursol dans une emprise"] += len(p)
        total["toit"] += int(plan.sum())
        toit = np.c_[x[ok], y[ok], z[ok]][plan]
        h = laspy.LasHeader(point_format=6, version="1.4")
        tout = np.r_[toit, g]
        h.offsets, h.scales = np.floor(tout.min(0)), [0.01] * 3
        h.add_crs(las.header.parse_crs())
        r = laspy.LasData(h)
        r.x, r.y, r.z = tout.T
        r.classification = np.r_[np.full(len(toit), 6, "u1"), np.full(len(g), 2, "u1")]
        r.write(POINTS / f.name)
        print(f.name, len(p), "->", len(toit), flush=True)
    print(total)


@numba.njit(cache=True)
def ajuster(p, w):
    """Plan z = ax + by + c des points de poids w, moindres carrés."""
    s = w.sum()
    m = np.zeros(3)
    for k in range(3):
        m[k] = (p[:, k] * w).sum() / s
    xx = xy = yy = xz = yz = 0.
    for i in range(len(p)):
        if w[i]:
            x, y, z = p[i, 0] - m[0], p[i, 1] - m[1], p[i, 2] - m[2]
            xx += x * x; xy += x * y; yy += y * y; xz += x * z; yz += y * z
    d = xx * yy - xy * xy
    if d < 1e-6 * max(xx * yy, 1e-9) or s < 3:
        return np.array([0., 0., m[2]])
    a, b = (xz * yy - yz * xy) / d, (yz * xx - xz * xy) / d
    return np.array([a, b, m[2] - a * m[0] - b * m[1]])


@numba.njit(parallel=True, cache=True)
def tenter(p, graines, tol, pente):
    """Depuis chaque graine, un plan grandit de proche en proche. Rend plans et nombres de points."""
    r, n = np.zeros((len(graines), 3)), np.zeros(len(graines))
    for g in numba.prange(len(graines)):
        c = p[graines[g]]
        a = np.array([0., 0., 0.])
        for t, rayon in enumerate((.9, 1.8, 3.5, 7., 1e9, 1e9)):
            w = np.zeros(len(p))
            k = np.sqrt(1 + a[0] ** 2 + a[1] ** 2)
            for i in range(len(p)):
                if (p[i, 0] - c[0]) ** 2 + (p[i, 1] - c[1]) ** 2 < rayon ** 2:
                    e = abs(p[i, 2] - c[2]) if t == 0 else abs(p[i, 2] - a[0] * p[i, 0] - a[1] * p[i, 1] - a[2]) / k
                    w[i] = e < (.8 if t == 0 else tol * (2.5 if t == 1 else 1.))
            if w.sum() < 6:
                w[:] = 0
                break
            a = ajuster(p, w)
        r[g] = a
        n[g] = w.sum() if a[0] ** 2 + a[1] ** 2 < pente ** 2 else 0
    return r, n


def ecart(p, a):
    return (p[:, 2] - p[:, 0] * a[0] - p[:, 1] * a[1] - a[2]) / np.sqrt(1 + a[0] ** 2 + a[1] ** 2)


def chercher(p):
    """Plans nets du nuage : [(plan, rangs de ses points)]. Un plan est net si, là où il passe, les points sont serrés contre lui ; un feuillage,
    lui, remplit l'épaisseur."""
    if len(p) < 25:
        return []
    hasard, plans, rates = np.random.default_rng(0), [], 0
    ij = np.floor(p[:, :2] / MAILLE).astype(int)
    ij -= ij.min(0) - 1
    libre, v = np.ones(len(p), bool), cKDTree(p).query(p, min(10, len(p)))[1]
    graine = epaisseur(p, v) < .08
    aire = np.prod(p[:, :2].max(0) - p[:, :2].min(0))
    while rates < 10 + aire / 400 and len(plans) < np.clip(aire / 60, 60, 250):
        s = np.flatnonzero(libre & graine)
        if len(s) < 20:
            break
        la = (np.abs(p[:, :2] - p[hasard.choice(s), :2]) < 25).all(1)            # une fenêtre à la fois, pour les très grands bâtiments
        s = s[la[s]]
        s = hasard.choice(s, min(64, len(s)), replace=False)
        q = np.flatnonzero(libre & la)
        q = np.r_[s, q if len(q) < 12000 else hasard.choice(q, 12000, replace=False)]            # un échantillon suffit à trouver le plan, tous les points l'ajustent
        a, n = tenter(p[q], np.arange(len(s)), PAN_TOL, 1.8)
        for g in np.argsort(-n)[:4]:
            d = np.abs(ecart(p, a[g]))
            m = np.zeros(ij.max(0) + 2, bool)
            m[tuple(ij[libre & (d < PAN_TOL)].T)] = True
            num, _ = ndi.label(ndi.binary_dilation(m), np.ones((3, 3)))
            m &= (np.bincount(num[m], minlength=num.max() + 1) * MAILLE ** 2 >= PAN_MIN)[num]
            la = m[tuple(ij.T)]
            pres = la & (d < PAN_TOL)
            if pres.sum() >= 25 and (la & (d < .1)).sum() >= PAN_NET * (la & (d < .5)).sum():
                plan = ajuster(p, pres.astype("f8"))
                plans.append((plan, np.flatnonzero(pres), m))
                libre &= ~(la & (np.abs(ecart(p, plan)) < .2))
                break
        else:
            rates += 1
            graine[s] = False
    # Dans un arbre, quelques points s'alignent par hasard : ce petit plan-là est entouré de points qu'aucun plan n'explique
    seul = lambda m: m.sum() * MAILLE ** 2 < 15 and libre[ndi.binary_dilation(m, np.ones((3, 3)), 2)[tuple(ij.T)]].mean() > .5
    return [(a, k) for a, k, m in plans if not seul(m)]


def simplifier(pl, q):
    """Grandes terrasses : un plan à moins de 25 cm d'un plus grand qui le touche s'y fond. Poutres, relevés et joints ne font pas des toits."""
    pl = sorted(pl, key=lambda x: -len(x[1]))
    boite = [np.r_[q[k, :2].min(0) - 1, q[k, :2].max(0) + 1] for _, k in pl]
    r, b = [], []
    for (a, k), c in zip(pl, boite):
        for n, (g, h) in enumerate(zip(r, b)):
            if (c[:2] < h[2:]).all() and (h[:2] < c[2:]).all() and np.percentile(np.abs(ecart(q[k], g[0])), 80) < .25:
                r[n], b[n] = (g[0], np.r_[g[1], k]), np.r_[np.minimum(h[:2], c[:2]), np.maximum(h[2:], c[2:])]
                break
        else:
            r.append((a, k))
            b.append(c)
    return r


def axe(poly):
    """Direction dominante du contour, modulo 90 degrés."""
    c = np.asarray(poly.exterior.coords)
    d = np.diff(c[:, :2], axis=0)
    l = np.hypot(*d.T)
    t = np.arctan2(d[:, 1], d[:, 0])
    return float(np.angle((l * np.exp(4j * t)).sum()) / 4)


def decouper(zone, plans, points, gros=False):
    """Partage la zone entre les plans : chaque maille de 50 cm va au plan qui y a le plus de points, un vide au plan voisin. Les limites sont ensuite
    redressées : intersection des deux plans s'ils se croisent là, sinon marche parallèle au bâtiment. Rend [(polygone, plan)] et la part prolongée
    à plus d'un mètre d'un point. Sur un très grand bâtiment, les éclats sont comptés plus largement."""
    petit, mince, tol = (min(zone.area / 1500, 12), .5, .25) if gros else (1.5, .25, .15)
    x0, y0, x1, y1 = zone.bounds
    x0, y0 = np.floor(x0 / MAILLE) - 2, np.floor(y0 / MAILLE) - 2
    W, H = int(x1 / MAILLE - x0) + 4, int(y1 / MAILLE - y0) + 4
    q = np.concatenate(points)
    i, j = (np.floor(q[:, 1] / MAILLE) - y0).astype(int), (np.floor(q[:, 0] / MAILLE) - x0).astype(int)
    d = (i >= 0) & (j >= 0) & (i < H) & (j < W)
    q, i, j = q[d], i[d], j[d]
    compte = np.zeros((len(plans), H, W), "f4")
    for k, a in enumerate(plans):
        c = np.abs(ecart(q, a)) < tol
        np.add.at(compte[k], (i[c], j[c]), 1)
    vu = compte.max(0) > 0
    if not vu.any():
        return [], 1.
    rang = np.argsort(-compte.sum((1, 2)))                                      # à peu près à égalité, le plus grand pan : pas de liserés
    l = rang[(compte[rang] >= .8 * compte.max(0)).argmax(0)]
    d, (a, b) = ndi.distance_transform_edt(~vu, return_indices=True)
    l = l[a, b]
    if len(plans) > 1:
        l = np.stack([ndi.uniform_filter((l == k).astype("f4"), 5 if gros else 3) for k in range(len(plans))]).argmax(0)
    yy, xx = np.mgrid[:H, :W]
    centres = np.c_[(x0 + xx.ravel() + .5) * MAILLE, (y0 + yy.ravel() + .5) * MAILLE]
    dans = shapely.contains_xy(zone, *centres.T).reshape(H, W)
    prolonge = float((dans & (d * MAILLE > 1)).sum() / max(dans.sum(), 1))
    large, bords = ndi.binary_dilation(dans, np.ones((3, 3))), {}
    for sens, (s, t) in enumerate(((np.s_[:, :-1], np.s_[:, 1:]), (np.s_[:-1], np.s_[1:]))):       # limites debout, puis couchées
        for i, j in zip(*np.nonzero((l[s] != l[t]) & large[s] & large[t])):
            c = ((x0 + j + 1) * MAILLE, (y0 + i + .5) * MAILLE) if sens == 0 else ((x0 + j + .5) * MAILLE, (y0 + i + 1) * MAILLE)
            bords.setdefault(tuple(sorted((l[s][i, j], l[t][i, j]))), []).append((*c, sens))
    lignes, L = [zone.boundary], 1e3
    for (u, v), c in sorted(bords.items(), key=lambda b: -len(b[1]))[:80 if gros else 40]:
        c = np.array(c)
        g = plans[u] - plans[v]
        n, reste = np.hypot(*g[:2]), np.ones(len(c), bool)
        if n > .06:
            e = np.abs(c[:, :2] @ g[:2] + g[2]) / n
            if (e < .9).sum() > 1:
                o, t = -g[:2] * g[2] / n ** 2, np.array([-g[1], g[0]]) / n
                lignes.append(shapely.LineString([o - L * t, o + L * t]))
                reste = e >= .9
        for sens in (0, 1):
            e = c[reste & (c[:, 2] == sens), sens]
            while len(e) > 2:                                                   # une marche d'au moins 1,5 m de long
                pres = max((np.abs(e - w) < .6 for w in np.unique(e)), key=np.sum)
                if pres.sum() < 3:
                    break
                k = float(np.median(e[pres]))
                lignes.append(shapely.LineString([(k, -L), (k, L)] if sens == 0 else [(-L, k), (L, k)]))
                e = e[~pres]
    cadre = shapely.box(*zone.bounds).buffer(1)
    cellules = [c for c in shapely.get_parts(shapely.polygonize([*shapely.get_parts(shapely.union_all([shapely.intersection(x, cadre) for x in lignes]))]))
                if c.area > 1e-4 and zone.covers(c.representative_point())]
    arbre, ld = shapely.STRtree(shapely.points(centres)), l.ravel()
    par = {}
    for c in cellules:
        k = arbre.query(c, predicate="contains")
        k = k if len(k) else [arbre.nearest(c.representative_point())]
        par.setdefault(int(np.bincount(ld[k]).argmax()), []).append(c)
    r = [(x, k) for k, c in par.items() for x in shapely.get_parts(shapely.coverage_union_all(c))]
    taille = lambda x: np.inf if x.area > petit and not x.buffer(-mince).is_empty else x.area
    T, X, K = np.array([taille(x) for x, _ in r]), np.array([x for x, _ in r]), np.array([k for _, k in r])
    while len(X) > 1 and T.min() < np.inf:                                      # un éclat rejoint le pan avec lequel il a le plus long bord
        n = int(T.argmin())
        x = X[n].buffer(.01)
        pres = np.flatnonzero(shapely.intersects(X, x) & (np.arange(len(X)) != n))
        k = pres[shapely.length(shapely.intersection(x, X[pres])).argmax()] if len(pres) else None
        u = shapely.coverage_union_all([X[n], X[k]]) if len(pres) else None
        if u is None or u.geom_type != "Polygon":
            T[n] = np.inf
            continue
        X[k], T[k] = u, taille(u)
        X, T, K = np.delete(X, n), np.delete(T, n), np.delete(K, n)
    X = shapely.coverage_simplify(X, 1.2 if gros else .7, simplify_boundary=False)          # les marches d'escalier des mailles
    return [(shapely.make_valid(x), plans[k], k) for x, k in zip(X, K)], prolonge


def borner(c, a, bas, haut):
    """Un pan prolongé ne dépasse pas ses propres points : au-delà, il continue à plat."""
    n = np.hypot(*a[:2])
    if n < 1e-4:
        return [(c, a)]
    u, v, L = a[:2] / n, np.array([-a[1], a[0]]) / n, 1e4
    t = [-L, (bas - a[2]) / n, (haut - a[2]) / n, L]
    bande = lambda s, e: shapely.Polygon([u * s - v * L, u * e - v * L, u * e + v * L, u * s + v * L])
    r = []
    for s, e, p in ((t[0], t[1], np.array([0, 0, bas])), (t[1], t[2], a), (t[2], t[3], np.array([0, 0, haut]))):
        r += [(x, p) for x in shapely.get_parts(shapely.intersection(c, bande(s, e))) if x.geom_type == "Polygon" and x.area > .02]
    return r


def refaire(poly, p, z_min, zone=None, arbre=None):
    """Toit refait sur les points bruts p : [(polygone, plan)] sur toute l'emprise ou sur une zone, plans z = ax + by + c. None si aucun pan net.
    arbre : (zone où roofer avait suivi un arbre, altitude) ; un plan net trouvé là, plus haut, et qui n'en couvre pas le tiers, est un bout de houppier."""
    t, c0 = axe(poly), np.array(poly.centroid.coords[0])
    R = np.array([[np.cos(t), np.sin(t)], [-np.sin(t), np.cos(t)]])             # vers le repère du bâtiment
    q = p[p[:, 2] > z_min]
    n = max(60000, int(8 * poly.area))                                          # huit points au m² suffisent, le laser en donne jusqu'à cent
    q = q if len(q) <= n else np.random.default_rng(0).choice(q, n, replace=False)
    q = np.c_[(q[:, :2] - c0) @ R.T, q[:, 2]]
    zone = shapely.transform(zone or poly, lambda c: (c - c0) @ R.T)
    pl = chercher(q)
    houppier = np.zeros(len(q), bool)
    if arbre:
        houppier = shapely.contains_xy(shapely.transform(arbre[0], lambda c: (c - c0) @ R.T), q[:, 0], q[:, 1])
        pl = [(a, k) for a, k in pl if len(np.unique(np.floor(q[k, :2] / MAILLE), axis=0)) * MAILLE ** 2 > max(.3 * arbre[0].area, 10) or houppier[k].mean() < .5 or np.median(q[k, 2]) < arbre[1]]
    if not pl:
        return None
    gros = poly.area > GROS
    pl = simplifier(pl, q) if gros else pl
    cel, prolonge = decouper(zone, [a for a, _ in pl], [q[k] for _, k in pl], gros)
    pans = []
    for c, a, k in cel:
        z = q[pl[k][1][~houppier[pl[k][1]]] if houppier[pl[k][1]].mean() < .5 else pl[k][1], 2]      # un pan qui entre dans l'arbre ne monte pas avec lui
        for x in shapely.get_parts(c):
            pans += borner(x, a, z.min() - .2, z.max() + .2) if x.geom_type == "Polygon" else []
    sans_trou_nul = lambda c: shapely.Polygon(c.exterior, [h for h in c.interiors if shapely.Polygon(h).area > 1e-3])
    retour = lambda c: c @ R + c0
    monde = lambda a: np.r_[a[:2] @ R, a[2] - a[:2] @ R @ c0]
    pris = np.unique(np.concatenate([k for _, k in pl]))
    return {"pans": [(shapely.transform(sans_trou_nul(c), retour), monde(a)) for c, a in pans], "plans": len(pl), "prolonge": prolonge,
            "points": np.c_[retour(q[pris, :2]), q[pris, 2]]}


def lire_roofer(couche):
    """id_bati : (attributs, volumes en détail 2.2, sommets) de chaque bâtiment."""
    r = {}
    for f in (TOITS / couche).glob("*.city.jsonl"):
        with open(f, encoding="utf-8") as lignes:
            T = json.loads(next(lignes))["transform"]
            for l in lignes:
                d = json.loads(l)
                s = np.array(d["vertices"], "f8").reshape(-1, 3) * T["scale"] + T["translate"]
                for k, o in d["CityObjects"].items():
                    if o["type"] == "Building":
                        geos = [g for e in o.get("children", []) for g in d["CityObjects"][e].get("geometry", []) if g["lod"] == "2.2"]
                        r[k] = o["attributes"], geos, s
    return r


def pans_roofer(geos, s):
    """[(polygone, plan)] des pans de toit de roofer, repère du cadre."""
    r = []
    for g in geos:
        toits = [x["type"] == "RoofSurface" for x in g["semantics"]["surfaces"]]
        for coque, valeurs in zip(g["boundaries"], g["semantics"]["values"]):
            for face in (f for f, v in zip(coque, valeurs) if toits[v]):
                a = [s[x] - (CADRE_X0, CADRE_Y1, 0) for x in face]
                c = a[0].mean(0)
                n = np.cross(a[0] - c, np.roll(a[0], -1, 0) - c).sum(0)
                if len(a[0]) > 2 and abs(n[2]) > 1e-3 * np.linalg.norm(n):
                    p = -n[:2] / n[2]
                    r += [(x, np.r_[p, c[2] - p @ c[:2]]) for x in shapely.get_parts(shapely.make_valid(shapely.Polygon(a[0][:, :2], [x[:, :2] for x in a[1:]])))
                          if x.geom_type == "Polygon" and x.area > .02]
    return r


def feuillages(pans, p, z_ref):
    """Rangs des pans qui montent au-dessus de la gouttière sans que les points les touchent."""
    r = []
    for k, (c, a) in enumerate(pans):
        x = c.representative_point()
        if c.area < BOSSE_MIN[0] or a[0] * x.x + a[1] * x.y + a[2] < z_ref + BOSSE_MIN[1]:
            continue
        x0, y0, x1, y1 = c.bounds
        q = p[(p[:, 0] > x0) & (p[:, 0] < x1) & (p[:, 1] > y0) & (p[:, 1] < y1)]
        dedans = c.buffer(-.3)
        q = q[shapely.contains_xy(dedans if dedans.area > .3 * c.area else c, q[:, 0], q[:, 1])]
        if len(q) >= 8 and np.median(np.abs(ecart(q, a))) > FEUILLAGE:
            r.append(k)
    return r


def note(pans, q):
    """Part des points à moins de 25 cm du toit, et leur écart quadratique moyen."""
    z = np.full(len(q), np.nan)
    for c, a in pans:
        k = shapely.contains_xy(c, q[:, 0], q[:, 1])
        z[k] = np.fmax(z[k], q[k, :2] @ a[:2] + a[2])
    e = np.abs(z - q[:, 2])
    return float((e < .25).mean()), float(np.sqrt(np.nanmean(e ** 2))) if np.isfinite(e).any() else 9.


def boucher(poly, pans):
    """Là où l'emprise n'a pas de pan, celui qui borde le plus le trou est prolongé, sans dépasser ses altitudes. Rend une liste vide si rien ne le borde."""
    pris = list(pans)
    trous = [x for x in shapely.get_parts(shapely.difference(poly, shapely.union_all([c for c, _ in pans], grid_size=1e-3), grid_size=1e-3)) if x.area > .05]
    for c in sorted(trous, key=lambda c: -c.area):
        bord = [shapely.length(shapely.intersection(c.buffer(.02), g)) for g, _ in pans]
        if not max(bord, default=0):
            return []
        g, a = pans[int(np.argmax(bord))]
        z = np.asarray(g.exterior.coords)[:, :2] @ a[:2] + a[2]
        pris += borner(c, a, z.min(), z.max())
    return pris


def surface_vue(p, c, a):
    """Le laser voit-il une surface à hauteur de ce pan ? Un toit est mince, même mal modelé ou sous un arbre ; un houppier a des points dans toute son
    épaisseur. Un acrotère n'est pas mince non plus, mais presque tous ses points sont sur son dessus."""
    x0, y0, x1, y1 = c.buffer(BOULE[0]).bounds
    p = p[(p[:, 0] > x0) & (p[:, 0] < x1) & (p[:, 1] > y0) & (p[:, 1] < y1)]
    dedans = c.buffer(-.5)
    la, h = shapely.contains_xy(dedans if dedans.area > .25 * c.area else c, p[:, 0], p[:, 1]), ecart(p, a)
    if la.sum() < 8:
        return False
    if (np.abs(h[la]) < .15).mean() > .7:
        return True
    for k in (h > -1, np.abs(h) < .5) if (np.abs(h[la]) < .3).mean() > .25 else (h > -1,):       # tout ce qui n'est pas dessous, puis le pan sans l'arbre qui le couvre
        i = np.flatnonzero(la & k)
        q = p[k]
        v = cKDTree(q).query_ball_point(p[i[::len(i) // 80 + 1]], BOULE[0]) if len(i) else []
        e = [np.linalg.svd(q[x] - q[x].mean(0), compute_uv=False)[-1] / (len(x) - 3) ** .5 for x in v if len(x) > 5]
        if len(e) > 2 and np.median(e) < BOULE[1]:
            return True
    return False


def raboter(pans, p, z_sol, relief):
    """Bouts de houppier dressés sur un toit bas, rabattus sur le pan voisin. Rend les pans, et les contours rabattus."""
    formes, voisins = np.array([c for c, _ in pans]), {}
    arbre = shapely.STRtree(formes)

    def prolonge(c, d, a):
        """Le pan d, de plan a, prolongé jusqu'en c : ses altitudes extrêmes, et sa hauteur sur le terrain nu."""
        x, z = np.array(c.representative_point().coords[0]), np.asarray(d.exterior.coords)[:, :2] @ a[:2] + a[2]
        return z.min(), z.max(), np.clip(x @ a[:2] + a[2], z.min(), z.max()) - relief[round(-x[1]), round(x[0])]

    for k, (c, a) in enumerate(pans):
        v = []                                              # rang, longueur commune, hauteur au-dessus de lui, son altitude
        for j in arbre.query(c.buffer(.05), predicate="intersects") if c.area < LAME[1] else ():
            b = shapely.intersection(c.exterior, formes[j].buffer(.05)) if j != k else None
            if b is not None and b.length > .1 and prolonge(c, *pans[j])[2] > SOUS_TOIT:
                x = np.r_[np.array(b.centroid.coords[0]), 1]
                v.append((j, b.length, x @ (a - pans[j][1]), x @ pans[j][1]))
        if any(x[2] > LAME[0] for x in v) and not surface_vue(p, c, a):
            voisins[k] = v
    ordre, n = [], -1
    while len(ordre) > n:                                   # du plus haut au plus bas : une lame peut en cacher une autre
        n = len(ordre)
        for k in voisins.keys() - set(ordre):
            b = np.array([x for x in voisins[k] if x[0] not in ordre]).reshape(-1, 4)
            l, vus = b[:, 1].sum(), b[~np.isin(b[:, 0], list(voisins)), 3]
            if l and b[b[:, 2] > LAME[0], 1].sum() > l / 2 and b[b[:, 2] < -LAME[0], 1].sum() < l / 4 and (vus.mean() if len(vus) else b[:, 3].min()) < z_sol + BAS:
                ordre.append(k)
    toit, faits = {k: [x] for k, x in enumerate(pans)}, []
    for k in ordre[::-1]:                                   # et rabattues dans l'autre sens, sur un voisin déjà en place
        j = max((x for x in voisins[k] if x[2] > LAME[0] and (x[0] not in ordre or ordre.index(x[0]) > ordre.index(k))), key=lambda x: x[1])[0]
        d, a = max(toit[j], key=lambda x: x[0].area)
        bas, haut, h = prolonge(pans[k][0], d, a)
        if SOUS_TOIT < h < prolonge(pans[k][0], *pans[k])[2]:      # ni enterré, ni relevé
            toit[k] = borner(pans[k][0], a, bas, haut) or [(pans[k][0], a)]
            faits.append(pans[k][0])
    if not faits:
        return pans, []
    toit, r = raboter([x for v in toit.values() for x in v], p, z_sol, relief)      # ce qu'entouraient d'autres lames dépasse à son tour
    return toit, r + faits


def reprendre(poly, p, z_min, z_ref, motif, pans, relief=None):
    """Toit refait : None s'il n'y a rien à reprendre, sinon un dictionnaire, sans pans si le nuage ne montre pas le toit."""
    mauvais = [] if motif else feuillages(pans, p, z_ref)
    if not motif and not mauvais:
        return None
    r = {"motif": motif or "arbre", "surface": round(poly.area if motif else sum(pans[k][0].area for k in mauvais), 1)}
    zone = shapely.make_valid(shapely.union_all([pans[k][0] for k in mauvais], grid_size=1e-3)) if mauvais else None
    arbre = (zone, z_ref + BOSSE_MIN[1]) if mauvais else None
    tout = refaire(poly, p, z_min, None, arbre) or {"pans": [], "points": p[p[:, 2] > z_min], "prolonge": 1.}
    q = tout["points"]
    if mauvais:                                             # hors de l'arbre, tous les points jugent ; dedans, les points nets seulement
        q = np.r_[q[shapely.contains_xy(zone, q[:, 0], q[:, 1])], p[(p[:, 2] > z_min) & ~shapely.contains_xy(zone.buffer(1), p[:, 0], p[:, 1])]]
    q = q[::max(len(q) // 20000, 1)]
    essais, bons = [(tout["pans"], tout["prolonge"])], [x for k, x in enumerate(pans) if k not in mauvais]
    if mauvais:                                             # ne refaire que la zone de l'arbre, si le reste de roofer est bon
        x0, y0, x1, y1 = zone.buffer(2).bounds
        pres = p[(p[:, 0] > x0) & (p[:, 0] < x1) & (p[:, 1] > y0) & (p[:, 1] < y1)]
        la = refaire(poly, pres[shapely.contains_xy(zone.buffer(2), pres[:, 0], pres[:, 1])], z_min, zone, arbre)
        entier = boucher(poly, bons + la["pans"]) if la else []
        if entier:
            essais.append((entier, la["prolonge"] * zone.area / poly.area))
    notes = [note(e[0], q) for e in essais]
    k = max(range(len(essais)), key=lambda i: notes[i][0] + .02 * (i == 0) - 1.5 * len(essais[i][0]) / poly.area)          # à ressemblance égale, le toit le plus simple
    if essais[k][1] > PROLONGE_MAX:                         # le nuage seul ne suffit pas : roofer sans son arbre, s'il en reste assez
        essais[k] = (boucher(poly, bons), r["surface"] / poly.area)
        if not essais[k][0] or essais[k][1] > PROLONGE_MAX:
            return r
        notes[k] = note(essais[k][0], q)
        if notes[k][0] < RESSEMBLE:
            return r
    (toit, prolonge), sous = essais[k], []
    if mauvais and relief is not None:
        toit, sous = raboter(toit, p, z_min - HAUTEUR_MIN, relief)
    if sous:                                                # là, on n'a vu que l'arbre : le toit y est prolongé, et ces points ne le jugent plus
        z = shapely.union_all(sous, grid_size=1e-3)
        vus = q[~shapely.contains_xy(z, q[:, 0], q[:, 1])]
        notes[k], prolonge, r = note(toit, vus) if len(vus) else notes[k], min(prolonge + z.area / poly.area, 1), r | {"rabattus": len(sous)}
    f = lambda c, a: [np.c_[x + (CADRE_X0, CADRE_Y1), x @ a[:2] + a[2]].round(3).tolist() for x in (np.asarray(y.coords)[:-1] for y in (c.exterior, *c.interiors))]
    c = np.array([(x @ a[:2] + a[2], g.area) for g, a in toit for x in [np.array(g.representative_point().coords[0])]])
    c = c[c[:, 0].argsort()]
    return r | {"pans": [f(c, a) for c, a in toit], "z50": round(float(c[np.searchsorted(c[:, 1].cumsum(), c[:, 1].sum() / 2), 0]), 2), "zone": bool(k),
                "rmse": round(notes[k][1], 2), "net": round(notes[k][0], 3), "net_avant": round(note(pans, q)[0], 3) if pans else None, "prolonge": round(prolonge, 3)}


def reprises():
    sortie = {}
    with rasterio.open(RELIEF_NU) as s:
        relief = s.read(1)
    for couche in ("bdcarto", "osm"):
        e = gpd.read_file(EMPRISES, layer=couche)
        toits, rang = lire_roofer(couche), rang_des_emprises(e.geometry.values)
        (p1, q1), (p2, q2) = (lire_semis(LIDAR / d, rang) for d in ("sol", "sursol"))
        p, q = np.r_[p1, p2], np.r_[q1, q2]
        del p1, p2, q1, q2, rang
        o = np.argsort(q, kind="stable")
        p, debut = p[o], np.searchsorted(q[o], np.arange(1, len(e) + 2))
        zc = e.z_contour.where(~e.contour_sans_z) if "z_contour" in e else pd.Series(np.nan, e.index)
        for i, b in enumerate(e.itertuples()):
            g, (a, geos, s) = shapely.affinity.translate(b.geometry, -CADRE_X0, -CADRE_Y1), toits.get(b.id_bati, ({}, [], None))
            if rondeur(g) > ROND and len(g.exterior.coords) > 15 or debut[i + 1] - debut[i] < 25:       # cuves : 33_batiments.py
                continue
            geos = geos if a.get("rf_extrusion_mode") == "standard" else []
            motif = "toit_au_sol" if b.toit_au_sol else "bord_du_carre" if b.id_bati not in toits else None
            if not geos and not motif:
                continue
            bas = min(b.z_sol + HAUTEUR_MIN, zc[i] - 1) if b.toit_au_sol else b.z_sol + HAUTEUR_MIN
            r = reprendre(g, p[debut[i]:debut[i + 1]].astype("f8"), bas, zc[i] if np.isfinite(zc[i]) else b.z_sol + 3, motif, pans_roofer(geos, s) if geos else [],
                          None if getattr(b, "categorie", 0) == CULTE else relief)
            if r:
                sortie[b.id_bati] = r
            if i % 500 == 0:
                print(couche, i, len(sortie), flush=True)
    REPRIS.write_text(json.dumps(sortie, separators=(",", ":"), allow_nan=False), encoding="utf-8")
    d = pd.DataFrame(sortie.values())
    print(d.assign(refait=d.pans.notna()).groupby(["motif", "refait"]).agg(batiments=("surface", "size"), surface_m2=("surface", "sum")))


def archive():
    if TOITS.exists():
        shutil.rmtree(TOITS)
    for f in (RACINE / "calculs").glob("toits_*.tar.xz"):
        with tarfile.open(f) as t:
            t.extractall(TOITS, filter="data")


def roofer():
    if TOITS.exists():
        shutil.rmtree(TOITS)
    TOITS.mkdir()
    for couche in ("bdcarto", "osm"):
        subprocess.run([
            "docker", "run", "--rm", "-v", f"{TRAVAIL}:/d", IMAGE, "--id-attribute", "id_bati",
            "--polygon-source-layer", couche, "--h-terrain-attribute", "z_sol", "--h-terrain-strategy", "user",
            "--no-clip-terrain", "--lod12", "--lod22", "--max-nodata-fraction", str(SANS_DONNEE_MAX), "--jobs", "4",
            "/d/toits_points", "/d/emprises.gpkg", f"/d/toits/{couche}"], check=True)


if __name__ == "__main__":
    for etape in sys.argv[1:] or ["emprises", "points", "roofer", "reprises"]:
        {"emprises": emprises, "points": points, "roofer": roofer, "archive": archive, "reprises": reprises}[etape]()
