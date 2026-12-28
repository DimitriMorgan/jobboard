"""Assemble un seul relief, terre et fond marin, sans marche aux raccords.

1. relief_pilote.tif  : carré de 4096 m autour de Papeete, un noeud par mètre.
2. relief_horizon.tif : Tahiti, Moorea et le large, un noeud tous les 8 m.
relief_*_source.tif donne la provenance de chaque noeud (codes : SOURCES_RELIEF dans commun.py).

Le LiDAR officiel contient, surtout en bordure de levé, des puits de plusieurs dizaines de mètres dus à
des points aberrants : ils sont retirés. Le reste est gardé tel quel. Le MNT 2013 est corrigé par les points
cotés de la BD carto (sauf 20 % réservés au contrôle, voir 34_precision.py). Un trou est rempli par la source suivante, à laquelle on ajoute l'écart
constaté au bord du trou, qui s'éteint avec la distance : le raccord est exact et sans marche. Hors du laser, le MNT 2013
est trop flou pour montrer une route taillée dans la pente : la chaussée y prend l'altitude relevée de son axe dans la BD carto. La terre
et la mer sont traitées séparément de part et d'autre du trait de côte, pour garder les quais nets.
Sorties : data/produits/relief_*.tif et docs/rapports/relief_assemble.json
"""
import importlib
import json
import tempfile
from pathlib import Path

import geopandas as gpd
import numba
import numpy as np
import py7zr
import rasterio
import shapely
from rasterio.enums import Resampling
from rasterio.features import rasterize
from rasterio.transform import from_origin
from rasterio.warp import reproject
from scipy import ndimage as ndi
from scipy.spatial import cKDTree

from commun import (BRUT, CARRE, CARRE_X0, CARRE_Y0, COUCHES, CRS_TRAVAIL, HORIZON_NX, HORIZON_NY,
                    HORIZON_X0, HORIZON_Y0, MNT_2013, MNT_2015, MNT_MOOREA, PAS_H, PRODUITS, RAPPORTS)

CALAGE_2013 = (-1.52, 1.49)     # audit, section 1 : déplacement est, nord
BIAIS_COTIER = 1.02             # audit : fonds du MNT côtier trop hauts
PETIT_TROU = 15                 # m : au-delà, on préfère une vraie source à une interpolation
FONDU_TERRE, FONDU_MER = 60, 100   # m : distance où l'écart au bord s'éteint
# Un noeud LiDAR est rejeté s'il s'écarte de l'autre relief de plus de ECART_BASE + ECART_PENTE x pente à moins
# de LISIERE du bord du levé, ou de ECART_SUR partout ; la tache est étendue aux voisins à plus de ECART_SUITE.
ECART_BASE, ECART_PENTE, ECART_SUR, ECART_SUITE, LISIERE = 6, 8, 20, 4, 25   # m
LISSAGES = ((400, 1.0), (40, 0.35))     # m, poids de rappel : correction du 2013, d'abord large puis locale
TALUS = 8                       # m : au-delà de cette distance d'une route posée sur le relief de 2013, il ne bouge pas
ACCOTEMENT = 0.8                # m : la route reste à plat jusque-là, de chaque côté
BOSSE, BOSSE_LONG, BOSSE_FENETRE = 0.2, 10, 20     # m : écart au profil médian de la rue, longueur au plus, fenêtre de la médiane
BORD_MER, BORD_TERRE = -0.1, 0.1   # un noeud comblé reste de son côté du trait de côte
bilan = {}


@numba.njit(parallel=True, cache=True)
def _relaxer(v, vide, tours):
    h, l = v.shape
    for t in range(2 * tours):
        for i in numba.prange(h):
            for j in range((i + t) % 2, l, 2):
                if vide[i, j]:
                    s, n = 0.0, 0
                    for di, dj in ((-1, 0), (1, 0), (0, -1), (0, 1)):
                        a, b = i + di, j + dj
                        if 0 <= a < h and 0 <= b < l and not np.isnan(v[a, b]):
                            s += v[a, b]
                            n += 1
                    if n:
                        v[i, j] = s / n


def diffuser(v, vide, tours=40):
    """Surface la plus lisse qui passe par les valeurs connues (équation de Laplace, du grossier au fin).
    v : NaN là où la valeur est inconnue ; seuls les noeuds de `vide` sont remplis."""
    if not vide.any():
        return v
    h, l = v.shape
    connu = np.isfinite(v)
    if min(h, l) > 4:
        p = np.pad(np.where(connu, v, 0), ((0, h % 2), (0, l % 2)))
        n = np.pad(connu.astype("f4"), ((0, h % 2), (0, l % 2)))
        bloc = lambda a: a[::2, ::2] + a[1::2, ::2] + a[::2, 1::2] + a[1::2, 1::2]
        n, p = bloc(n), bloc(p)
        with np.errstate(invalid="ignore"):
            grossier = np.where(n > 0, p / n, np.nan).astype("f4")
        q = bloc(np.pad(vide.astype("f4"), ((0, h % 2), (0, l % 2)))) > 0
        grossier = diffuser(grossier, q & (n == 0), tours)
        depart = np.repeat(np.repeat(grossier, 2, 0), 2, 1)[:h, :l]
    else:
        depart = np.full((h, l), np.nanmean(v) if connu.any() else 0, "f4")
    v = v.copy()
    v[vide] = depart[vide]
    _relaxer(v, vide, tours)
    return v


def combler(fin, grossier, zone, portee):
    """Trous de `fin` dans `zone` : source grossière + écart constaté au bord, éteint à `portee` noeuds."""
    trou = zone & np.isnan(fin)
    if not trou.any():
        return fin
    connu = zone & np.isfinite(fin) & np.isfinite(grossier)
    d = ndi.distance_transform_edt(~connu).astype("f4") if connu.any() else np.full(fin.shape, np.inf, "f4")
    ecart = np.full(fin.shape, np.nan, "f4")
    ecart[connu] = (fin - grossier)[connu]
    ecart[trou & (d >= portee)] = 0
    ecart = diffuser(ecart, trou & (d < portee))
    r = fin.copy()
    r[trou] = (grossier + ecart)[trou]
    return r


class Grille:
    def __init__(self, x0, y0, nx, ny, pas):
        self.forme = (ny + 1, nx + 1)
        self.T = from_origin(x0 - pas / 2, y0 + ny * pas + pas / 2, pas, pas)
        self.pas = pas

    def lire(self, source, src_transform=None, src_crs=None, nodata=None, methode=Resampling.bilinear):
        r = np.full(self.forme, np.nan, "f4")
        reproject(source, r, src_transform=src_transform, src_crs=src_crs, src_nodata=nodata,
                  dst_transform=self.T, dst_crs=CRS_TRAVAIL, dst_nodata=np.nan, resampling=methode,
                  num_threads=4, warp_mem_limit=512)
        return r

    def fichier(self, chemin, methode):
        with rasterio.open(chemin) as s:
            return self.lire(rasterio.band(s, 1), nodata=s.nodata, methode=methode)

    def masque(self, geoms):
        return rasterize([(g, 1) for g in geoms], self.forme, transform=self.T, dtype="uint8").astype(bool)

    def ecrire(self, nom, a, **options):
        PRODUITS.mkdir(parents=True, exist_ok=True)
        with rasterio.open(PRODUITS / nom, "w", driver="GTiff", height=a.shape[0], width=a.shape[1], count=1,
                           dtype=a.dtype, crs=CRS_TRAVAIL, transform=self.T, tiled=True, compress="deflate",
                           **options) as s:
            s.write(a, 1)


def lisser_2013():
    """Le MNT 2013 est au mètre entier : lissage sans jamais s'écarter de plus de 0,5 m de la valeur lue."""
    with rasterio.open(MNT_2013) as s:
        a = s.read(1).astype("f4")
        a[a == s.nodata] = np.nan
        T = s.transform
    ok = np.isfinite(a)
    n = ndi.gaussian_filter(ok.astype("f4"), 1.2)
    l = ndi.gaussian_filter(np.where(ok, a, 0), 1.2) / np.maximum(n, 1e-6)
    a = np.where(ok, np.clip(l, a - .5, a + .5), np.nan).astype("f4")
    return a, rasterio.Affine(T.a, T.b, T.c + CALAGE_2013[0], T.d, T.e, T.f + CALAGE_2013[1])


def points_cotes():
    """Points de photogrammétrie aérienne. Ceux tirés du LiDAR sont exclus. `controle` : 20 % jamais utilisés."""
    g = gpd.read_file(COUCHES, layer="points_cotes").to_crs(CRS_TRAVAIL)
    g = g[g.mode_acq == "PVA"]
    d = np.c_[g.geometry.x, g.geometry.y, g.altitude.astype(float), (g.id_source * 2654435761 % 2 ** 32) % 5 == 0]
    return d[d[:, 2] > 0.5]


def lire_en(a, T, x, y):
    c, l = ~T * (np.asarray(x), np.asarray(y))
    v = ndi.map_coordinates(np.where(np.isfinite(a), a, -1e6), [l - .5, c - .5], order=1, cval=-1e6)
    return np.where(v < -1e4, np.nan, v)


def corriger_2013(a, T):
    """Ajoute au 2013 les écarts constatés aux points cotés, étalés en cloche autour de chacun."""
    p = points_cotes()
    p = p[p[:, 3] == 0]
    c, l = (np.floor(v).astype(int) for v in ~T * (p[:, 0], p[:, 1]))
    dedans = (c >= 0) & (l >= 0) & (c < a.shape[1]) & (l < a.shape[0])
    p, c, l = p[dedans], c[dedans], l[dedans]
    a = a.copy()
    for portee, rappel in LISSAGES:
        e = p[:, 2] - lire_en(a, T, p[:, 0], p[:, 1])
        k = np.isfinite(e) & (np.abs(e) < 15)
        n, poids = np.zeros(a.shape, "f4"), np.zeros(a.shape, "f4")
        np.add.at(n, (l[k], c[k]), e[k])
        np.add.at(poids, (l[k], c[k]), 1)
        s = portee / T.a
        cloche = 2 * np.pi * s * s                      # un point isolé pèse 1 à son emplacement
        a += ndi.gaussian_filter(n, s, truncate=3) * cloche / (ndi.gaussian_filter(poids, s, truncate=3) * cloche + rappel)
    return a


def nettoyer(fin, ref, pas, seuil=1.0):
    """Retire les puits et pics aberrants du LiDAR, par comparaison avec un relief indépendant."""
    gy, gx = np.gradient(ref, pas)
    e = np.abs(fin - ref)
    lisiere = ndi.distance_transform_edt(np.isfinite(fin)) * pas < LISIERE
    faux = (e > ECART_SUR * seuil) | lisiere & (e > (ECART_BASE + ECART_PENTE * np.hypot(gx, gy)) * seuil)
    faux = ndi.binary_propagation(faux, mask=(e > ECART_SUITE * seuil) & (lisiere | (e > ECART_SUR * seuil / 2)))
    r = fin.copy()
    r[faux] = np.nan
    return r, int(faux.sum())


def bathymetrie(archive):
    with tempfile.TemporaryDirectory() as tmp:
        with py7zr.SevenZipFile(BRUT / "autres" / archive) as z:
            z.extract(tmp, [n for n in z.getnames() if n.endswith(".asc")])
        with rasterio.open(next(Path(tmp).rglob("*.asc"))) as s:
            a = s.read(1).astype("f4")
            a[a == s.nodata] = np.nan
            return a, s.transform


def iles():
    """Terre d'après le trait de côte de la BD carto (photogrammétrie aérienne)."""
    r = gpd.read_file(COUCHES, layer="rivage").to_crs(CRS_TRAVAIL)
    r = {i: shapely.polygonize([shapely.node(shapely.union_all(g.geometry.values))]) for i, g in r.groupby("id_ile")}
    return {i: list(p.geoms) for i, p in r.items()}     # 90 : Tahiti, 57 : Moorea


def boucher_bords(a, zone):
    """Prolonge une source grossière jusqu'au trait de côte (valeur la plus proche)."""
    vide = zone & np.isnan(a)
    if vide.any() and np.isfinite(a).any():
        i = ndi.distance_transform_edt(np.isnan(a), return_distances=False, return_indices=True)
        a = a.copy()
        a[vide] = a[tuple(k[vide] for k in i)]
    return a


def fonds():
    """Les deux cartes du SHOM, corrigées de leur biais, sans leur partie émergée."""
    cotier, Tc = bathymetrie("bathy_cotiere_20m_NM.7z")
    cotier -= BIAIS_COTIER
    cotier[cotier > -BIAIS_COTIER / 2] = np.nan         # terre, ou mélange terre et mer au rivage
    facade, Tf = bathymetrie("bathy_facade_100m_NM.7z")
    facade[facade > -.5] = np.nan
    sur_cotier = np.full(cotier.shape, np.nan, "f4")
    reproject(facade, sur_cotier, src_transform=Tf, src_crs="EPSG:4326", src_nodata=np.nan, dst_transform=Tc,
              dst_crs="EPSG:4326", dst_nodata=np.nan, resampling=Resampling.bilinear)
    e = (sur_cotier - cotier)[(cotier < -20) & np.isfinite(sur_cotier)]
    ecart = float(np.median(e))
    bilan["facade_moins_cotier_corrige"] = {"n": int(e.size), "mediane": round(ecart, 2),
                                            "nmad": round(float(1.4826 * np.median(np.abs(e - ecart))), 2)}
    return (cotier, Tc), (facade - ecart, Tf)


def fond_marin(g, mer, cotier, facade):
    """Carte côtière, puis façade au large. Renvoie le fond, et où la carte côtière existe."""
    proche = g.lire(*cotier, "EPSG:4326", np.nan, Resampling.cubic)
    loin = g.lire(*facade, "EPSG:4326", np.nan, Resampling.cubic)
    couvert = mer & (ndi.distance_transform_edt(np.isnan(loin)) * g.pas < 200) | mer & np.isfinite(proche)
    proche[~mer] = np.nan
    return combler(proche, boucher_bords(loin, couvert), couvert, 400 // g.pas), np.isfinite(proche), couvert


def cote(z, trou, terre):
    """Un noeud comblé ne passe pas de l'autre côté du trait de côte."""
    bas, haut = trou & terre & (z < BORD_TERRE), trou & ~terre & (z > BORD_MER)
    z[bas], z[haut] = BORD_TERRE, BORD_MER
    return {"terre_relevee": int(bas.sum()), "mer_abaissee": int(haut.sum())}


def routes(z, vu, sol13):
    """Hors du laser : chaussée à plat en travers, à l'altitude de l'axe. Là où le laser voit la route, les deux sont comparés, puis raccordés."""
    ici = lambda p, a, ordre=1: ndi.map_coordinates(a, [CARRE_Y0 + CARRE - p[:, 1], p[:, 0] - CARRE_X0], order=ordre, mode="nearest")
    ponts = importlib.import_module("84_ponts").PONTS
    lisse, pleine, tout, ecarts = np.where(vu, z, 0), vu.astype("f4"), [], []
    for _, _, q in importlib.import_module("36_sol").chaussees()[2]:
        p, h = q[:, :2], q[:, 4]
        if not np.isfinite(h).all():
            continue
        laser = ici(p, pleine) > .999
        e = ici(p, lisse) - h
        ecarts.append(e[laser])
        laser &= np.abs(e) < 2                                  # au-delà : un pont, ou deux routes l'une sur l'autre
        d = np.r_[0, np.cumsum(np.hypot(*np.diff(p, axis=0).T))]
        # Le laser ne voit parfois qu'un bord de la chaussée, pas son axe : sans raccord, il y restait une marche en travers de la rue
        t = np.gradient(p, axis=0)
        t /= np.maximum(np.hypot(*t.T), 1e-9)[:, None]
        n = np.c_[-t[:, 1], t[:, 0]]
        large = np.full((len(p), 13), np.nan)
        for k, f in enumerate(np.linspace(-1, 1, 13)):
            o = np.where(f < 0, f * q[:, 3], f * q[:, 2]) * .85
            x = p + n * o[:, None]
            large[:, k] = np.where(ici(x, pleine) > .999, ici(x, lisse) - h, np.nan)
        assez = ~laser & (np.isfinite(large).sum(1) > 2)
        bord = np.full(len(p), np.nan)
        bord[assez] = np.nanmedian(large[assez], 1)
        assez &= np.abs(np.nan_to_num(bord, nan=9.)) < 1
        e, laser = np.where(assez, bord, e), laser | assez
        if laser.any():                                         # raccord au laser, éteint en 40 m
            loin = np.abs(d[:, None] - d[laser]).min(1)
            h = h + np.interp(d, d[laser], e[laser]) * np.clip(1 - loin / 40, 0, 1)
        t = np.gradient(p, axis=0)
        t /= np.maximum(np.hypot(*t.T), 1e-9)[:, None]
        tout.append(np.c_[p, h, t, q[:, 2:4], np.gradient(h, np.maximum(d, np.arange(len(d)) * 1e-6)), np.abs(h - ici(p, sol13)) < 8])
    q, e = np.concatenate(tout), np.concatenate(ecarts)
    e = -e[np.abs(e) < 20]
    bilan["axe_des_routes_moins_laser"] = {"n": int(e.size), "biais": round(float(np.median(e)), 2), "rmse": round(float(np.sqrt((e ** 2).mean())), 2),
                                           "a_moins_50cm": round(float((np.abs(e) < .5).mean()), 3), "a_moins_1m": round(float((np.abs(e) < 1).mean()), 3)}
    q = q[q[:, 8] > 0]
    for _, est, nord, long in ponts:                            # un pont n'est pas une digue
        q = q[np.hypot(q[:, 0] - CARRE_X0 - est, q[:, 1] - CARRE_Y0 - nord) > long / 2 + 5]
    i, j = np.nonzero(~vu)
    x = np.c_[CARRE_X0 + j, CARRE_Y0 + CARRE - i].astype("f8")
    _, voisins = cKDTree(q[:, :2]).query(x, k=4, distance_upper_bound=12, workers=-1)
    somme, poids = np.zeros(len(x)), np.zeros(len(x))
    for k in voisins.T:                                         # au carrefour, moyenne des routes qui s'y croisent
        la = np.nonzero(k < len(q))[0]
        s = q[k[la]]
        d = x[la] - s[:, :2]
        long, travers = (d * s[:, 3:5]).sum(1), d[:, 1] * s[:, 3] - d[:, 0] * s[:, 4]
        bon = (np.abs(long) < 1.6) & (travers < s[:, 5] + ACCOTEMENT) & (travers > -s[:, 6] - ACCOTEMENT)
        la, s, long, travers = la[bon], s[bon], long[bon], travers[bon]
        w = 1 / (.3 + np.abs(long) + .3 * np.abs(travers))
        np.add.at(somme, la, w * (s[:, 2] + long * np.clip(s[:, 7], -.4, .4)))
        np.add.at(poids, la, w)
    r = np.full(z.shape, np.nan, "f4")
    bon = poids > 0
    r[i[bon], j[bon]] = (somme[bon] / poids[bon])
    n = np.isfinite(r).astype("f4")
    flou = ndi.gaussian_filter(np.where(n > 0, r, 0), 1.2) / np.maximum(ndi.gaussian_filter(n, 1.2), 1e-6)
    return np.where(n > 0, flou, np.nan).astype("f4")


def bosses(z, vu):
    """Chaussées vues au laser, petits trous compris : une bosse ou un creux de quelques mètres de long n'est pas la rue, mais une voiture, un muret ou un caniveau
    resté dans les points. La chaussée y reprend son profil en long, médiane sur 20 m. Les ponts sont laissés à 84_ponts.py."""
    ponts = importlib.import_module("84_ponts").PONTS
    lignes, n = [], 0
    for _, _, q in importlib.import_module("36_sol").chaussees()[2]:
        d = np.r_[0, np.cumsum(np.hypot(*np.diff(q[:, :2], axis=0).T))]
        u = np.arange(0, d[-1], .5)
        if len(u) < 2 * BOSSE_FENETRE:
            continue
        p = np.c_[np.interp(u, d, q[:, 0]) - CARRE_X0, CARRE_Y0 + CARRE - np.interp(u, d, q[:, 1])]          # colonne, ligne
        t = np.gradient(p, axis=0)
        t /= np.maximum(np.hypot(*t.T), 1e-9)[:, None]
        g, dr = np.interp(u, d, q[:, 2]), np.interp(u, d, q[:, 3])
        o = np.arange(-6, 6.01, .5)
        x = p[:, None] + np.c_[t[:, 1], -t[:, 0]][:, None] * o[None, :, None]
        dans = (o < g[:, None] - .2) & (o > -dr[:, None] + .2)
        c = [x[..., 1], x[..., 0]]
        h = ndi.map_coordinates(z, c, order=1, mode="nearest")
        dans &= ndi.map_coordinates(vu.astype("f4"), c, order=1, mode="constant") > .999
        for _, est, nord, long in ponts:
            dans &= np.hypot(x[..., 0] - est, CARRE - x[..., 1] - nord) > long / 2 + 5
        m = ndi.median_filter(h, size=(2 * BOSSE_FENETRE + 1, 1), mode="nearest")
        m = ndi.gaussian_filter1d(m, 3, axis=0, mode="nearest")
        e = h - m
        num, k = ndi.label((np.abs(e) > BOSSE) & dans)
        bon = np.r_[False, [s[0].stop - s[0].start <= 2 * BOSSE_LONG and np.abs(e[s][num[s] == i + 1]).max() > 1.25 * BOSSE for i, s in enumerate(ndi.find_objects(num))]].astype(bool)
        n += int(bon.sum())
        zone = ndi.binary_dilation(bon[num], iterations=3) & dans
        lignes.append(np.c_[x[zone], m[zone]])
    s = np.concatenate(lignes)
    i, j = np.nonzero(ndi.binary_dilation(np.isin(np.arange(z.size).reshape(z.shape), np.unique(np.rint(s[:, 1]).astype(int).clip(0, z.shape[0] - 1) * z.shape[1]
                                                                                             + np.rint(s[:, 0]).astype(int).clip(0, z.shape[1] - 1)))))
    d, k = cKDTree(s[:, :2]).query(np.c_[j, i], k=6, distance_upper_bound=.75, workers=-1)
    w = np.where(np.isfinite(d), 1 / (d + .1), 0)
    bon = w.sum(1) > 0
    r = z.copy()
    r[i[bon], j[bon]] = ((w * np.r_[s[:, 2], 0][k]).sum(1)[bon] / w.sum(1)[bon]).astype("f4")
    bouge = np.abs(r - z) > .05
    bilan["bosses_de_chaussee_retirees"] = {"nombre": n, "noeuds": int(bouge.sum())}
    ecart = np.where(bouge, r - z, np.where(ndi.binary_dilation(bouge, iterations=3), np.nan, 0)).astype("f4")     # raccord sur 3 m
    ecart = diffuser(ecart, np.isnan(ecart))
    return z + ecart, np.abs(ecart) > .05


def ouvrages(z):
    """Ducs-d'albe et coffres d'amarrage : une butte de moins de 100 m² hors de l'eau, au milieu de plus de 8 m de fond, n'est pas du relief.
    Le bloc lui-même vient du nuage de points (43_port.py)."""
    lab, _ = ndi.label(z > 0, np.ones((3, 3)))
    r = np.zeros(z.shape, bool)
    for k, f in enumerate(ndi.find_objects(lab), 1):
        f = tuple(slice(max(x.start - 6, 0), x.stop + 6) for x in f)
        m = lab[f] == k
        if m.sum() < 100 and np.median(z[f][ndi.binary_dilation(m, iterations=5) & ~ndi.binary_dilation(m, iterations=2)]) < -8:
            r[f] |= ndi.binary_dilation(m, iterations=4)
    return r


def pilote(a13, T13, cotier, facade, terres):
    g = Grille(CARRE_X0, CARRE_Y0, CARRE, CARRE, 1)
    lidar = g.fichier(MNT_2015, Resampling.nearest)     # noeuds et mailles coïncident : aucune interpolation
    sol13 = g.lire(a13, T13, CRS_TRAVAIL, np.nan)
    lidar, rejets = nettoyer(lidar, sol13, 1)
    vu = np.isfinite(lidar)
    terre = np.where(vu, lidar > 0, g.masque(sum(terres.values(), [])))
    src = np.where(vu, 1, 0).astype("u1")

    # Petits trous, à terre comme en mer : interpolation depuis les bords
    d = ndi.distance_transform_edt(~vu)
    num, n = ndi.label(~vu)
    petit = np.r_[False, ndi.maximum(d, num, range(1, n + 1)) <= PETIT_TROU][num]
    # Terre ou mer : comme ses voisins s'ils sont d'accord. Le fond d'une trémie est sous le niveau de la mer.
    a_terre, en_mer = (ndi.binary_dilation(vu & c, iterations=2) for c in (terre, ~terre))
    terre = np.where(petit & (a_terre != en_mer), a_terre, terre)
    z = lidar.copy()
    for zone in (terre, ~terre):
        v = np.where(vu & zone, lidar, np.nan).astype("f4")
        z = np.where(petit & zone, diffuser(v, petit & zone), z)
    src[petit] = 2

    # Grands trous
    z = combler(z, boucher_bords(sol13, terre), terre, FONDU_TERRE)
    src[(src == 0) & terre] = 3
    route = routes(lidar, vu, z)
    pose = np.isfinite(route) & terre & (route > BORD_TERRE)
    ecart = np.where(pose, route - z, np.where(vu | ~terre | (ndi.distance_transform_edt(~pose) > TALUS), 0, np.nan)).astype("f4")
    z += diffuser(ecart, np.isnan(ecart))
    src[pose] = 7
    z, bouge = bosses(z, vu | petit)
    src[bouge] = 2
    fond, proche, _ = fond_marin(g, ~terre, cotier, facade)
    z = combler(z, boucher_bords(fond, ~terre), ~terre, FONDU_MER)
    src[(src == 0) & proche] = 4
    src[src == 0] = 5
    butte = ouvrages(z)
    z = np.where(butte, diffuser(np.where(butte, np.nan, z).astype("f4"), butte), z)
    terre, vu, src = terre & ~butte, vu & ~butte, np.where(butte, 2, src)
    bilan["pilote"] = {"noeuds": z.size, "noeuds_d_ouvrages_en_mer_retires": int(butte.sum()), "noeuds_lidar_aberrants_retires": rejets, "terre": int(terre.sum()), "sans_valeur": int(np.isnan(z).sum()),
                       "bornes": [round(float(z.min()), 2), round(float(z.max()), 2)],
                       "part_par_source": {int(k): round(float((src == k).mean()), 4) for k in np.unique(src)},
                       "part_par_source_a_terre": {int(k): round(float((src[terre] == k).mean()), 4) for k in np.unique(src)},
                       "corriges_au_rivage": cote(z, ~vu, terre)}
    g.ecrire("relief_pilote.tif", z.astype("f4"), predictor=3)
    g.ecrire("relief_pilote_source.tif", src)
    return z.astype("f4"), src


def horizon(a13, T13, cotier, facade, terres, zp, sp):
    g = Grille(HORIZON_X0, HORIZON_Y0, HORIZON_NX, HORIZON_NY, PAS_H)
    z = g.fichier(MNT_2015, Resampling.average)
    sol13 = g.lire(a13, T13, CRS_TRAVAIL, np.nan, Resampling.average)
    z, bilan["noeuds_lidar_aberrants_retires_horizon"] = nettoyer(z, sol13, PAS_H)
    m = g.fichier(MNT_MOOREA, Resampling.average)
    z[np.isnan(z)] = m[np.isnan(z)]
    vu = np.isfinite(z)
    tahiti, moorea = g.masque(terres[90]), g.masque(terres[57])
    terre = np.where(vu, z > 0, tahiti | moorea)
    src = np.where(vu, 1, 0).astype("u1")
    fondu = lambda metres: metres // PAS_H

    c = boucher_bords(sol13, tahiti)
    zone = terre & tahiti
    z = combler(z, c, zone, fondu(FONDU_TERRE))
    src[(src == 0) & zone] = 3

    c = np.full(g.forme, np.nan, "f4")
    for f in sorted((BRUT / "autres").glob("copernicus_*.tif")):
        a = g.fichier(f, Resampling.bilinear)
        c[np.isnan(c)] = a[np.isnan(c)]
    zone = terre & ~tahiti
    e = (c - m)[zone & np.isfinite(m) & (m > 2)]
    ecart = float(np.median(e))
    bilan["copernicus_moins_lidar_moorea"] = {"n": int(e.size), "mediane": round(ecart, 2),
                                              "nmad": round(float(1.4826 * np.median(np.abs(e - ecart))), 2)}
    z = combler(z, c - ecart, zone, fondu(200))
    src[(src == 0) & zone] = 6

    fond, proche, couvert = fond_marin(g, ~terre, cotier, facade)
    src[(src == 0) & proche] = 4
    src[(src == 0) & couvert] = 5
    z = combler(z, fond, couvert, fondu(FONDU_MER))
    bilan["corriges_au_rivage_horizon"] = cote(z, ~vu, terre)

    # Le carré du pilote, vu de loin : mêmes altitudes que la version à 1 m
    i0, j0 = g.forme[0] - 1 - (CARRE_Y0 - HORIZON_Y0 + CARRE) // PAS_H, (CARRE_X0 - HORIZON_X0) // PAS_H
    k = CARRE // PAS_H + 1
    z[i0:i0 + k, j0:j0 + k], src[i0:i0 + k, j0:j0 + k] = zp[::PAS_H, ::PAS_H], sp[::PAS_H, ::PAS_H]
    bilan["horizon"] = {"noeuds": z.size, "sans_valeur_hors_couverture": int(np.isnan(z).sum()),
                        "terre_sans_valeur": int((np.isnan(z) & terre).sum()),
                        "km2_par_source": {int(s): round(float((src == s).sum() * PAS_H ** 2 / 1e6), 1) for s in np.unique(src)},
                        "bornes": [round(float(np.nanmin(z)), 1), round(float(np.nanmax(z)), 1)]}
    g.ecrire("relief_horizon.tif", z.astype("f4"), predictor=3, nodata=np.nan)
    g.ecrire("relief_horizon_source.tif", src)


def main():
    a13, T13 = lisser_2013()
    a13 = corriger_2013(a13, T13)
    cotier, facade = fonds()
    terres = iles()
    zp, sp = pilote(a13, T13, cotier, facade, terres)
    print(json.dumps(bilan, ensure_ascii=False), flush=True)
    horizon(a13, T13, cotier, facade, terres, zp, sp)
    (RAPPORTS / "relief_assemble.json").write_text(json.dumps(bilan, indent=1, ensure_ascii=False), encoding="utf-8")
    print(json.dumps(bilan, indent=1, ensure_ascii=False))


if __name__ == "__main__":
    main()
