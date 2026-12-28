"""Écarte les arbres des murs, des balcons, des auvents et des voitures garées, sans déplacer ce qui est mesuré.

Le laser voit la couronne d'un arbre, jamais son pied : 76_planter.py déduit où il touche terre. Ici, le pied, l'inclinaison, l'orientation et le modèle changent
jusqu'à ce que le tronc ne coupe plus rien ; la couronne, elle, reste où elle a été mesurée, à la même hauteur et à la même largeur. Un arbre relevé par la BD carto garde son pied et penche. Seul un arbre
semé (là où aucune mesure n'existe) peut être retiré. Puis chaque plante tourne, ou se taille jusqu'à sa largeur mesurée, pour entrer le moins possible dans les murs.
Obstacles : les triangles affichés des bâtiments, balcons, auvents, enseignes, monuments et équipements de façade ; les voitures, le mobilier, les clôtures
et la chaussée. Ce qui se pose après (passants, petit mobilier, linge, jardins) évite les arbres à son tour.
Entrées et sorties : unreal/Content/Donnees/instances_arbres.bin (version 2 : l'inclinaison), produits/unreal/arbres_poses.npy, docs/rapports/degager.json
Usage : python scripts/76b_degager.py [degager] [controler]       après 76, 81, 87, 89, 79 et 83. Toujours relancer 76 avant. Cinq à dix minutes
"""
import importlib
import json
import os
import struct
import sys

import geopandas as gpd
import numba
import numpy as np
import shapely
from rasterio.features import rasterize
from scipy import ndimage as ndi
from scipy.sparse import coo_matrix
from scipy.sparse.csgraph import connected_components

from commun import CARRE, CARRE_X0, CARRE_Y0, ORIGINE, PRODUITS, RAPPORTS, en_metres
from maillage import Sol, _ranger, lire_glb

P = importlib.import_module("76_planter")
M = importlib.import_module("75_arbres_tahiti")
S = importlib.import_module("36_sol")
V = importlib.import_module("88_vie")

COIN = np.array([CARRE_X0, CARRE_Y0], "f8")
POSES = PRODUITS / "unreal" / "arbres_poses.npy"
GENRES = ("volumes", "auvents", "enseignes", "monuments", "bati")
MARGE = .10                       # m d'air entre l'écorce et le mur quand on choisit une place ; 0 quand on compte
MAILLE = 1.                       # m, rangement des triangles
TAILLES = (1., .9, .8, .7)
PENCHE_MAX = (.32, .42)           # tangente de l'inclinaison d'un gros arbre, au premier puis au second essai ; un cocotier va jusqu'à .45, puis .6
VOITURE = 1.75                    # m au-dessus du sol : aucune feuille plus bas sur une voiture garée


def fils():
    """numba relit NUMBA_NUM_THREADS à chaque compilation et s'arrête si la valeur a changé depuis le premier calcul en parallèle."""
    os.environ["NUMBA_NUM_THREADS"] = str(numba.config.NUMBA_NUM_THREADS)


# ---------------------------------------------------------------- modèles
def modele(nom):
    """Axe du tronc (x, z, hauteur, rayon) tous les 40 cm environ, et 360 points du feuillage et des branches, pour une plante de taille 1."""
    g = M.lire(nom)
    e = g["Ecorce"]
    p, t = e["POSITION"].astype("f8"), e["I"]
    _, lot = connected_components(coo_matrix((np.ones(2 * len(t)), (np.r_[t[:, 0], t[:, 1]], np.r_[t[:, 1], t[:, 2]])), (len(p),) * 2), directed=False)
    tronc, axe = p[lot == lot[0]], []
    for h in np.arange(.40, tronc[:, 1].max(), .45):
        k = np.abs(tronc[:, 1] - h) < .30
        if k.sum() > 6:
            c = (tronc[k].min(0) + tronc[k].max(0)) / 2
            axe.append((c[0], c[2], h, np.percentile(np.hypot(*(tronc[k][:, [0, 2]] - c[[0, 2]]).T), 60)))
    f, rng = g["Feuillage"], np.random.default_rng(7)
    c = f["POSITION"][f["I"]].astype("f8")
    aire = np.linalg.norm(np.cross(c[:, 1] - c[:, 0], c[:, 2] - c[:, 0]), axis=1)
    q = c.mean(1)[rng.choice(len(c), 360, p=aire / aire.sum())]
    return np.array(axe).reshape(-1, 4), q[:, [0, 2, 1]]


# ---------------------------------------------------------------- géométrie
@numba.njit(cache=True, inline="always")
def _p(a, b):
    return a[0] * b[0] + a[1] * b[1] + a[2] * b[2]


@numba.njit(cache=True)
def _x(a, b):
    return np.array([a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0]])


@numba.njit(cache=True, fastmath=True)
def _point_triangle(p, a, b, c):
    """Carré de la distance d'un point à un triangle (Ericson, Real-Time Collision Detection)."""
    ab, ac, ap = b - a, c - a, p - a
    d1, d2 = _p(ab, ap), _p(ac, ap)
    if d1 <= 0 and d2 <= 0:
        return _p(ap, ap)
    bp = p - b
    d3, d4 = _p(ab, bp), _p(ac, bp)
    if d3 >= 0 and d4 <= d3:
        return _p(bp, bp)
    vc = d1 * d4 - d3 * d2
    if vc <= 0 and d1 >= 0 and d3 <= 0:
        q = ap - ab * (d1 / (d1 - d3))
        return _p(q, q)
    cp = p - c
    d5, d6 = _p(ab, cp), _p(ac, cp)
    if d6 >= 0 and d5 <= d6:
        return _p(cp, cp)
    vb = d5 * d2 - d1 * d6
    if vb <= 0 and d2 >= 0 and d6 <= 0:
        q = ap - ac * (d2 / (d2 - d6))
        return _p(q, q)
    va = d3 * d6 - d5 * d4
    if va <= 0 and d4 - d3 >= 0 and d5 - d6 >= 0:
        q = bp - (c - b) * ((d4 - d3) / ((d4 - d3) + (d5 - d6)))
        return _p(q, q)
    s = va + vb + vc
    if abs(s) < 1e-14:
        return min(_p(ap, ap), _p(bp, bp), _p(cp, cp))
    q = ap - ab * (vb / s) - ac * (vc / s)
    return _p(q, q)


@numba.njit(cache=True, fastmath=True)
def _deux_segments(p1, q1, p2, q2):
    d1, d2, r = q1 - p1, q2 - p2, p1 - p2
    a, e, f = _p(d1, d1), _p(d2, d2), _p(d2, r)
    c, b = _p(d1, r), _p(d1, d2)
    if e < 1e-12:
        t = 0.
        s = min(max(-c / max(a, 1e-12), 0.), 1.)
    else:
        n = a * e - b * b
        s = min(max((b * f - c * e) / n, 0.), 1.) if n > 1e-12 else 0.
        t = (b * s + f) / e
        if t < 0:
            t, s = 0., min(max(-c / max(a, 1e-12), 0.), 1.)
        elif t > 1:
            t, s = 1., min(max((b - c) / max(a, 1e-12), 0.), 1.)
    v = r + d1 * s - d2 * t
    return _p(v, v)


@numba.njit(cache=True, fastmath=True)
def _segment_triangle(p, q, a, b, c):
    n = _x(b - a, c - a)
    u, v = _p(p - a, n), _p(q - a, n)
    if u * v < 0:                                                    # le segment traverse le plan : dedans ?
        x = p + (q - p) * (u / (u - v))
        if _p(_x(b - a, x - a), n) >= 0 and _p(_x(c - b, x - b), n) >= 0 and _p(_x(a - c, x - c), n) >= 0:
            return 0.
    return min(_point_triangle(p, a, b, c), _point_triangle(q, a, b, c), _deux_segments(p, q, a, b), _deux_segments(p, q, b, c), _deux_segments(p, q, c, a))


@numba.njit(parallel=True, cache=True)
def percer(axes, longs, genres, t, debut, rang, n, marge):
    """Pour chaque tronc (axes : est, nord, altitude, rayon, depuis le coin du carré), le genre du premier triangle touché, ou -1."""
    r = np.full(len(axes), -1)
    for i in numba.prange(len(axes)):
        for k in range(longs[i] - 1):
            p, q = axes[i, k, :3], axes[i, k + 1, :3]
            e = max(axes[i, k, 3], axes[i, k + 1, 3]) + marge
            x0, x1, y0, y1 = min(p[0], q[0]) - e, max(p[0], q[0]) + e, min(p[1], q[1]) - e, max(p[1], q[1]) + e
            z0, z1 = min(p[2], q[2]) - e, max(p[2], q[2]) + e
            for v in range(max(int(y0 // MAILLE), 0), min(int(y1 // MAILLE), n - 1) + 1):
                for u in range(max(int(x0 // MAILLE), 0), min(int(x1 // MAILLE), n - 1) + 1):
                    for j in range(debut[v * n + u], debut[v * n + u + 1]):
                        w = rang[j]
                        a, b, c = t[w, 0], t[w, 1], t[w, 2]
                        if min(a[0], b[0], c[0]) > x1 or max(a[0], b[0], c[0]) < x0 or min(a[1], b[1], c[1]) > y1 or max(a[1], b[1], c[1]) < y0 or min(a[2], b[2], c[2]) > z1 or max(a[2], b[2], c[2]) < z0:
                            continue
                        if _segment_triangle(p, q, a, b, c) < e * e:
                            r[i] = genres[w]
                            break
                    if r[i] >= 0:
                        break
                if r[i] >= 0:
                    break
            if r[i] >= 0:
                break
    return r


@numba.njit(parallel=True, cache=True)
def feuilles_dedans(pts, lot, p, z, lacet, large, haut, pente, lieu, dessus, choix):
    """Points du feuillage à l'intérieur d'un volume (bâtiment, ou voiture) : lieu, numéro du volume par maille de 50 cm ; dessus, son altitude haute."""
    n, r = len(lieu), np.zeros(len(choix), np.int32)
    for w in numba.prange(len(choix)):
        i = choix[w]
        c, s = np.cos(np.radians(lacet[w])), np.sin(np.radians(lacet[w]))
        for q in pts[lot[w]]:
            h = q[2] * haut[w]
            x = p[w, 0] + (c * q[0] - s * q[1]) * large[w] - pente[w, 0] * h
            y = p[w, 1] - (s * q[0] + c * q[1]) * large[w] + pente[w, 1] * h
            a, b = int((CARRE - y) * 2), int(x * 2)
            if 0 <= a < n and 0 <= b < n:
                k = lieu[a, b]
                if k and z[w] + h < dessus[k]:
                    r[w] += 1
    return r


class Ville:
    """Ce qu'un arbre ne doit pas toucher."""

    def __init__(self, t, noms):
        self.modeles = [modele(n) for n in noms]
        self.fiches = {x["nom"]: x for x in json.loads(P.MODELES.read_text(encoding="utf-8"))["arbres"]}
        self.rayon = np.array([self.fiches[n]["rayon_m"] for n in noms])
        self.pied = np.array([self.fiches[n]["pied_m"] for n in noms])
        self.haut = np.array([self.fiches[n]["hauteur_m"] for n in noms])
        self.centre = np.array([self.fiches[n]["centre_xz_m"] for n in noms])
        self.libre = np.array([self.fiches[n]["libre_m"] for n in noms])
        self.fourche = np.array([m[0][-1, 2] if len(m[0]) else 0. for m in self.modeles]) / self.haut     # haut du tronc, en part de la hauteur
        self.genre = np.array([next(g for g in P.FAMILLES if n.startswith(g)) for n in noms])
        self.palme = self.genre == "cocotier"
        self.bas = np.isin(self.genre, ("fourre", "haie", "bananier"))       # sans tronc
        self.points = np.stack([m[1] for m in self.modeles])
        self.m = max(len(m[0]) for m in self.modeles)
        b = gpd.read_file(PRODUITS / "batiments.gpkg", columns=["z_rive", "z_toit"])
        self.murs = shapely.force_2d(b.geometry.values)
        self.dessus = np.r_[-99., np.where(np.isfinite(b.z_rive), b.z_rive, b.z_toit) - .15]
        self.lieu = rasterize(((g, i + 1) for i, g in enumerate(self.murs)), (S.N, S.N), transform=S.CADRE, dtype="int32")
        self.loin = ndi.distance_transform_edt(self.lieu == 0).astype("f4") * S.PAS
        self.arbre_murs = shapely.STRtree(self.murs)
        self.ranger(en_metres(t) - COIN, t["modele"])
        self.gene = self.autres()

    def ranger(self, p, m):
        """Triangles à moins de 6 m d'un tronc, rangés par maille."""
        n = self.n = int(CARRE / MAILLE)
        i = np.clip((p / MAILLE).astype(int), 0, n - 1)
        utile = np.zeros((n, n), bool)
        k = ~self.bas[m]
        utile[i[k, 1], i[k, 0]] = True
        utile = ndi.binary_dilation(utile, np.ones((3, 3), bool), iterations=6)
        T, G = [], []
        for g, liste in enumerate((("batiments", PRODUITS / "gltf" / "batiments.json"), *((x, PRODUITS / "gltf" / f"habillage_{x}.json") for x in GENRES))):
            for x in json.loads(liste[1].read_text(encoding="utf-8"))["tuiles"] if liste[1].exists() else []:
                q = lire_glb(PRODUITS / "gltf" / x["fichier"]) + np.array([x["est"] - COIN[0], x["nord"] - COIN[1], 0.])
                a = np.clip((q[:, :, :2].min(1) / MAILLE).astype(int), 0, n - 1)
                b = np.clip((q[:, :, :2].max(1) / MAILLE).astype(int), 0, n - 1)
                c = (a + b) // 2
                petit = (b - a).max(1) <= 3
                bon = np.where(petit, utile[a[:, 1], a[:, 0]] | utile[b[:, 1], b[:, 0]] | utile[c[:, 1], c[:, 0]], True)
                T.append(q[bon].astype("f4"))
                G.append(np.full(int(bon.sum()), g, "i1"))
        self.t, self.genres = np.concatenate(T).astype("f8"), np.concatenate(G)
        case = lambda a: np.clip(a // MAILLE, 0, n - 1).astype(np.int64)
        self.rangees = _ranger(case(self.t[:, :, :2].min(1)), case(self.t[:, :, :2].max(1)), n, n)

    def autres(self):
        """Contours à éviter au sol, chacun avec son écart : chaussée, terrains de sport, voitures, clôtures, mobilier."""
        chaussee = shapely.from_wkb((importlib.import_module("78_rues").S.SORTIE / "chaussee.wkb").read_bytes())
        shapely.prepare(chaussee)
        self.chaussee = chaussee
        r = {"sport": (shapely.STRtree(P.terrains_de_sport()), .2)}
        g = S.couche("constructions_lineaires")
        r["murs_pleins"] = shapely.STRtree(g.geometry[g.sous_categorie.isin(["MUR", "MUR_SOUTENEMENT"])].values), 0.
        r["murs"] = shapely.STRtree(g.geometry[g.sous_categorie.isin(["MUR", "CLOTURE", "MUR_SOUTENEMENT"])].values), .15
        objets = []
        self.voitures, self.sur_voiture = np.zeros((S.N, S.N), "int32"), np.array([-99.])
        for f in ("mobilier", "osm"):                     # ce qui se pose ensuite évite les arbres : 88, 91, 92b, 93, 94b
            chemin = V.DONNEES_UE / f"instances_{f}.bin"
            if not chemin.exists():
                continue
            modeles, t = lire(f)
            n = np.array([x.split("SM_")[-1] for x, _ in modeles])[t["modele"]]
            auto = np.isin(n, list(V.VEHICULES))
            objets.append(shapely.points(en_metres(t[~auto])))
            if auto.any():
                b = shapely.transform(V.boites(t[auto], n[auto])[2], lambda c: c + V.COIN)
                r["voitures"] = shapely.STRtree(b), .35
                self.voitures = rasterize(((x, i + 1) for i, x in enumerate(b)), (S.N, S.N), transform=S.CADRE, dtype="int32")
                self.sur_voiture = np.r_[-99., t["z"][auto] / 100. + VOITURE]
        r["objets"] = shapely.STRtree(np.concatenate(objets)) if objets else shapely.STRtree([]), .45
        return r

    # ---- mesures
    def axes(self, m, p, z, lacet, large, haut, pente):
        """Troncs dans la ville : (n, longueur, est nord altitude rayon), et leur nombre de points. p depuis le coin du carré."""
        r, longs = np.zeros((len(m), self.m, 4)), np.zeros(len(m), int)
        c, s = np.cos(np.radians(lacet)), np.sin(np.radians(lacet))
        for k in np.unique(m):
            q, a = np.flatnonzero(m == k), self.modeles[k][0]
            if not len(a) or self.bas[k]:
                continue
            h = a[None, :, 2] * haut[q, None]
            r[q, :len(a), 0] = p[q, 0, None] + (c[q, None] * a[:, 0] - s[q, None] * a[:, 1]) * large[q, None] - pente[q, 0, None] * h
            r[q, :len(a), 1] = p[q, 1, None] - (s[q, None] * a[:, 0] + c[q, None] * a[:, 1]) * large[q, None] + pente[q, 1, None] * h
            r[q, :len(a), 2] = z[q, None] + h
            r[q, :len(a), 3] = a[:, 3] * large[q, None]
            longs[q] = len(a)
        return r, longs

    def coupes(self, m, p, z, lacet, large, haut, pente, marge=0.):
        """Genre de ce que le tronc coupe : 0 bâtiment, 1 volumes de façade (balcons, avancées de toit), 2 auvent, ... ; 9 : tout entier dans un bâtiment ; -1 : rien."""
        fils()
        r = percer(*self.axes(m, p, z, lacet, large, haut, pente), self.genres, self.t, *self.rangees, self.n, marge)
        i, j = (np.clip(v, 0, S.N - 1).astype(int) for v in ((CARRE - p[:, 1]) * 2, p[:, 0] * 2))
        k = np.flatnonzero((self.lieu[i, j] > 0) & (r < 0))
        a, b = self.arbre_murs.query(shapely.points(p[k] + COIN), "intersects")
        r[k[a]] = 9
        return r

    def au_sol(self, m, p, large, sauf=()):
        """Vrai si le pied gêne ou est gêné : chaussée, sport, voitures, clôtures, mobilier."""
        q, r = shapely.points(p + COIN), np.zeros(len(p), bool)
        tronc = np.where(self.palme[m], .22, .62 * self.pied[m] * large)
        r |= shapely.dwithin(self.chaussee, q, tronc + .25)
        for nom, (arbre, ecart) in self.gene.items():
            if nom not in sauf and len(arbre):
                a, _ = arbre.query(q, "dwithin", ecart + tronc)
                r[a] = True
        return r

    def dans_les_murs(self, m, *a, voitures=False):
        """Nombre de points du feuillage, sur 360, dans un bâtiment ou dans une voiture garée. a : place, altitude, lacet, large, haut, pente."""
        fils()
        a = [np.ascontiguousarray(x, "f8") for x in a]
        return feuilles_dedans(self.points, np.ascontiguousarray(m, "i8"), *a, *((self.voitures, self.sur_voiture) if voitures else (self.lieu, self.dessus)), np.arange(len(m)))


def lire(nom="arbres"):
    """Modèles et lignes d'un fichier d'instances, en version 1 ou 2."""
    f = P.DONNEES_UE / f"instances_{nom}.bin"
    d = f.read_bytes()
    version, n = struct.unpack_from("<II", d, 4)
    modeles = [struct.unpack_from("<64sf", d, 12 + 68 * k) for k in range(n)]
    plus = [("vers_est", "<f4"), ("vers_sud", "<f4")]
    t = np.frombuffer(d, np.dtype(P.T_INSTANCE.descr + (plus if version == 2 else [])), offset=16 + 68 * n)
    r = np.zeros(len(t), P.T_INSTANCE.descr + plus)
    for k in t.dtype.names:
        r[k] = t[k]
    return [(m.rstrip(b"\0").decode("ascii"), x) for m, x in modeles], r


def compter(ville, t):
    """Les défauts, tels qu'ils sont dans le fichier."""
    p, pente = en_metres(t) - COIN, np.c_[t["vers_est"], t["vers_sud"]].astype("f8")
    a = [t["modele"], p, t["z"] / 100., t["lacet"].astype("f8"), t["large"].astype("f8"), t["haut"].astype("f8"), pente]
    r = ville.coupes(*a)
    haut = ~ville.bas[t["modele"]]
    nom = ("un_mur_ou_un_toit", "un_balcon_ou_une_avancee", "un_auvent", "une_enseigne", "un_monument", "un_equipement_de_facade")
    b = {"troncs_qui_coupent": {"total": int(((r >= 0) & haut).sum()), **{x: int(((r == k) & haut).sum()) for k, x in enumerate(nom)}, "pied_dans_un_batiment": int(((r == 9) & haut).sum())},
         "par_espece": {str(g): int(((r >= 0) & (ville.genre[t["modele"]] == g)).sum()) for g in np.unique(ville.genre[~ville.bas])},
         "sans_tronc_pied_dans_un_batiment": int(((r == 9) & ~haut).sum())}
    i, j = (np.clip(v, 0, S.N - 1).astype(int) for v in ((CARRE - p[:, 1]) * 2, p[:, 0] * 2))
    k = np.flatnonzero(ville.loin[i, j] < ville.rayon[t["modele"]] * a[4] + 1.5)
    d = ville.dans_les_murs(*(x[k] for x in a))
    b["plantes_au_moins_5_pour_100_de_feuilles_dans_les_murs"] = int((d > 18).sum())
    b["feuillage_dans_les_murs_en_plantes_entieres"] = round(float(d.sum() / ville.points.shape[1]), 1)
    d = ville.dans_les_murs(*a, voitures=True)
    v = d > 0
    b["plantes_sur_une_voiture_garee"] = int(v.sum())
    b["dont_au_moins_une_feuille_sur_cinquante"] = int((d > 7).sum())
    q = shapely.points(p + COIN)
    b["pieds_sur_la_chaussee"] = int(shapely.contains(ville.chaussee, q).sum())
    return b, r


# ---------------------------------------------------------------- corrections
def essais(ville, t, i, fiche, tour):
    """Autres façons de planter l'arbre i, de la plus discrète à la plus forte : lignes (modèle, est, nord, lacet, large, haut, pente est, pente sud, prix).
    La couronne ne bouge pas. Tour 0 : le même modèle, ou un autre cocotier. Tour 1 : une espèce de même taille à fourche basse, plus d'inclinaison."""
    m, large, haut, lacet = int(t["modele"][i]), float(t["large"][i]), float(t["haut"][i]), float(t["lacet"][i])
    p = np.array(en_metres(t[i:i + 1])[0] - COIN)
    pente = np.array([t["vers_est"][i], t["vers_sud"][i]], "f8")
    H, R = ville.haut[m] * haut, ville.rayon[m] * large
    r = []
    if ville.palme[m]:
        tourne = lambda k, a: np.stack([np.cos(np.radians(a)) * ville.centre[k, 0] - np.sin(np.radians(a)) * ville.centre[k, 1], -(np.sin(np.radians(a)) * ville.centre[k, 0] + np.cos(np.radians(a)) * ville.centre[k, 1])], -1) * large
        cime = lambda k: (ville.haut[k] - 1.6)
        c = p + tourne(m, lacet) + np.array([-pente[0], pente[1]]) * cime(m) * haut                         # centre de la couronne, mesuré
        a = lacet + np.arange(24) * 15.
        for k in np.flatnonzero(ville.palme):
            h = H / ville.haut[k]
            if k != m and not .62 < h < 1.45:
                continue
            for penche in ((0, .12, .22, .33, .45), (.52, .6))[tour]:
                for d in ((0.,) if not penche else np.arange(12) * 30.):
                    v = penche * np.array([np.cos(np.radians(d)), np.sin(np.radians(d))])                     # la tête part vers v
                    q = c - tourne(k, a) - v * cime(k) * h
                    r.append(np.c_[np.full(24, k), q, a % 360, np.full(24, large), np.full(24, h), np.full(24, -v[0]), np.full(24, v[1]), .6 * (k != m) + 6 * penche + .15 * np.hypot(*(q - p).T)])
    else:
        cime, sur_place = .62 * H, fiche is not None and fiche["source"] == 2
        loin = np.abs(np.log(H / ville.haut)) + np.abs(np.log(R / ville.rayon))
        for k in [m] if not tour else np.flatnonzero(~ville.bas & ~ville.palme & (ville.fourche < .52) & (loin < 1.) | (np.arange(len(loin)) == m)):
            for g in (R / ville.rayon[k], .92 * R / ville.rayon[k]):
                for ecart in (0, .4, .7, 1., 1.4, 1.8, 2.3, 2.8, 3.4)[:9 if tour else 7]:
                    penche = ecart / cime
                    if penche > PENCHE_MAX[tour] or ecart > .75 * R + .4:
                        break
                    for d in ((0.,) if not ecart else np.arange(16) * 22.5):
                        v = penche * np.array([np.cos(np.radians(d)), np.sin(np.radians(d))])
                        a = lacet + np.arange(4) * 90.
                        q = np.tile(p if sur_place else p - v * cime, (4, 1))
                        r.append(np.c_[np.full(4, k), q, a % 360, np.full(4, g), np.full(4, H / ville.haut[k]), np.full(4, pente[0] - v[0]), np.full(4, pente[1] + v[1]),
                                       ecart + 2. * (g * ville.rayon[k] < R) + .1 * (a != lacet) + (.8 + loin[k]) * (k != m)])
    r = np.concatenate(r)
    return r[np.argsort(r[:, 8], kind="stable")]


def replanter(ville, sol, t, i, fiche):
    """Écrit la première façon de planter l'arbre i qui ne touche rien. Faux s'il n'y en a pas."""
    cime = t["z"][i] / 100. + t["haut"][i] * ville.haut[t["modele"][i]]
    for tour in (0, 1):
        e = essais(ville, t, i, fiche, tour)
        for passe in (0, 1):                                   # d'abord sans rien gêner au sol ; à défaut, on s'accommode d'une clôture ou d'un objet, et l'écorce frôle le mur
            q = e[~ville.au_sol(e[:, 0].astype(int), e[:, 1:3], e[:, 4], sauf=("murs", "objets") if passe else ())]
            for q in np.split(q, range(600, len(q), 600)):
                if not len(q):
                    continue
                z = P.ancrer(sol, q[:, 1:3] + COIN, ville.pied[q[:, 0].astype(int)] * q[:, 4], np.full(len(q), np.inf))
                ok = np.isfinite(z) & (np.abs(z - t["z"][i] / 100.) < 2.5) & (z > .2)
                q, z = q[ok], z[ok]
                if not len(q):
                    continue
                h = np.clip((cime - z) / ville.haut[q[:, 0].astype(int)], .9 * q[:, 5], 1.1 * q[:, 5])                  # la cime reste où le laser l'a vue
                libre = ville.coupes(q[:, 0].astype(int), q[:, 1:3], z, q[:, 3], q[:, 4], h, q[:, 6:8], marge=(MARGE, .02)[passe]) < 0
                if libre.any():
                    q, z, h = q[libre][:60], z[libre][:60], h[libre][:60]
                    murs = ville.dans_les_murs(q[:, 0].astype(int), q[:, 1:3], z, q[:, 3], q[:, 4], h, q[:, 6:8])
                    b = int((q[:, 8] + murs / 24.).argmin())
                    lieu = q[b, 1:3] + COIN
                    t["modele"][i], t["lacet"][i], t["large"][i], t["haut"][i], t["vers_est"][i], t["vers_sud"][i] = q[b, 0], q[b, 3], q[b, 4], h[b], q[b, 6], q[b, 7]
                    t["x"][i], t["y"][i], t["z"][i] = 100 * (lieu[0] - ORIGINE[0]), 100 * (ORIGINE[1] - lieu[1]), 100 * z[b]
                    return True
    return False


def ecarter_les_basses(ville, sol, t, garde, tout):
    """Plantes basses : 60 cm de jeu, moins que la maille de 2 m où elles sont semées ou que la largeur du buisson que le laser a vu. Rend celles qui gênent encore, et celles qu'on a poussées.
    Un pied dans l'emprise d'une voiture : le laser a vu la voiture, pas un buisson."""
    b = np.flatnonzero(garde & ville.bas[t["modele"]])
    p = en_metres(t[b]) - COIN
    pleins, _ = ville.gene.get("murs_pleins", (None, 0))
    rayon = np.minimum(.6 * ville.rayon[t["modele"][b]] * t["large"][b], 1.2)

    def au_mur(k, q):
        """Un feuillage ne sort pas d'un mur de clôture : de 0, assez loin, à 30, contre le mur."""
        r = np.zeros(len(k))
        if pleins is not None:
            s = shapely.points(q + COIN)
            i, j = pleins.query_nearest(s, max_distance=1.2, all_matches=False)
            r[i] = 30 * np.clip(1 - shapely.distance(s[i], pleins.geometries[j]) / rayon[k[i]], 0, 1)
        return r

    def note(k, q):
        """Prix d'une place : 100 si le pied est dans un mur, ou sur la chaussée ; sinon les feuilles entrées dans une voiture."""
        s = shapely.points(q + COIN)
        r = 100. * (shapely.contains(ville.chaussee, s) | shapely.dwithin(ville.chaussee, s, .1))
        r[ville.arbre_murs.query(s, "dwithin", .15)[0]] = 100.
        a = list(tout(b[k]))
        a[1] = q
        return r + ville.dans_les_murs(*a, voitures=True)

    def passe_un_mur(k, q):
        """On ne pousse pas une plante chez le voisin."""
        r = np.zeros(len(k), bool)
        if pleins is not None:
            r[pleins.query(shapely.linestrings(np.stack([p[k] + COIN, q + COIN], 1)), "intersects")[0]] = True
        return r

    n = note(np.arange(len(b)), p)
    dans = np.zeros(len(b), bool)
    if "voitures" in ville.gene:
        dans[ville.gene["voitures"][0].query(shapely.points(p + COIN), "dwithin", .1)[0]] = True
    contre = au_mur(np.arange(len(b)), p)
    k = np.flatnonzero(((n > 3) | (contre > 3)) & ~dans)
    meilleur, lieu = (n + contre)[k], p[k].copy()
    for ecart in (.2, .4, .6, .9, 1.2):
        for d in np.radians(np.arange(12) * 30.):
            q = p[k] + ecart * np.array([np.cos(d), np.sin(d)])
            x = note(k, q) + au_mur(k, q) + 4 * ecart + 100 * passe_un_mur(k, q)
            mieux = x < meilleur - 2
            meilleur, lieu = np.where(mieux, x, meilleur), np.where(mieux[:, None], q, lieu)
    va = (lieu != p[k]).any(1)
    z = P.ancrer(sol, lieu + COIN, ville.pied[t["modele"][b[k]]] * t["large"][b[k]], np.full(len(k), np.inf))
    va &= np.isfinite(z) & (np.abs(z - t["z"][b[k]] / 100.) < .8)
    q, w = lieu[va] + COIN, b[k[va]]
    t["x"][w], t["y"][w], t["z"][w] = 100 * (q[:, 0] - ORIGINE[0]), 100 * (ORIGINE[1] - q[:, 1]), 100 * z[va]
    n[k[va]] = note(k[va], lieu[va])                          # contre un mur, une plante gêne sans qu'on la retire
    return b[(n > 8) | dans], int(va.sum())


def degager():
    modeles, t = lire()
    noms = [x.split("SM_")[-1] for x, _ in modeles]
    fiches = np.load(POSES)                         # les arbres viennent d'abord, puis le sous-bois et les massifs
    ville = Ville(t, noms)
    avant, r = compter(ville, t)
    print("avant :", json.dumps(avant, ensure_ascii=False), flush=True)
    sol, garde, bilan = Sol(), np.ones(len(t), bool), {"cocotiers_replantes": 0, "arbres_penches_ou_decales": 0, "changes_d_espece": 0, "semes_retires": 0, "changes_pour_une_voiture": 0, "sans_solution": []}
    p = en_metres(t) - COIN
    # Un tronc à moins de MARGE d'un mur, ou planté dans une voiture ou un objet
    haut = np.flatnonzero(~ville.bas[t["modele"]])
    tout = lambda k: (t["modele"][k], p[k], t["z"][k] / 100., t["lacet"][k].astype("f8"), t["large"][k].astype("f8"), t["haut"][k].astype("f8"), np.c_[t["vers_est"][k], t["vers_sud"][k]].astype("f8"))
    serre = ville.coupes(*tout(haut), marge=MARGE * .5) >= 0
    mal = serre | shapely.contains(ville.chaussee, shapely.points(p[haut] + COIN))
    for x, jeu in (("voitures", .05), ("objets", .35), ("murs", .08)):            # un tronc ne se confond pas avec le mât d'à côté, et ne pousse pas dans une clôture
        if x in ville.gene:
            arbre, e = ville.gene[x]
            a, _ = arbre.query(shapely.points(p[haut] + COIN), "dwithin", np.where(ville.palme[t["modele"][haut]], .17, .45 * ville.pied[t["modele"][haut]] * t["large"][haut]) + jeu)
            mal[a] = True
    print(f"{int(mal.sum())} arbres à revoir", flush=True)
    for i in haut[mal]:
        f, avait = fiches[i] if i < len(fiches) else None, t["modele"][i]
        if replanter(ville, sol, t, i, f):
            bilan["cocotiers_replantes" if ville.palme[avait] else "arbres_penches_ou_decales"] += 1
            bilan["changes_d_espece"] += int(not ville.palme[avait] and t["modele"][i] != avait)
        elif f is not None and f["source"] == 3:
            garde[i] = False
            bilan["semes_retires"] += 1
        else:
            bilan["sans_solution"].append([str(noms[t["modele"][i]]), *np.round(p[i] + COIN, 1).tolist()])
    bilan["sans_solution_total"] = len(bilan["sans_solution"])
    p = en_metres(t) - COIN
    # Feuillage : chaque plante proche d'un mur tourne, puis se taille, jamais sous la largeur mesurée
    i, j = (np.clip(v, 0, S.N - 1).astype(int) for v in ((CARRE - p[:, 1]) * 2, p[:, 0] * 2))
    loin = ville.loin[i, j]
    pres = np.flatnonzero(garde & ((loin < ville.rayon[t["modele"]] * t["large"] + 1.5)))
    a = tout(pres)
    d0, v0 = ville.dans_les_murs(*a), ville.dans_les_murs(*a, voitures=True)
    hors = np.flatnonzero(garde & (ville.dans_les_murs(*tout(np.arange(len(t))), voitures=True) > 0))
    pres = np.union1d(pres[d0 > 3], hors)
    a = tout(pres)
    bas, palme = ville.bas[a[0]], ville.palme[a[0]]
    plancher = np.where(bas, .55, np.where(palme, .8, .72)) * a[4]
    f = pres < len(fiches)
    aire = np.sqrt(np.array([ville.fiches[n]["aire_m2"] for n in noms]) / np.pi)[a[0]]
    plancher[f] = np.maximum(plancher, np.minimum(a[4], fiches["r"][np.minimum(pres, len(fiches) - 1)] / aire))[f]
    sain = ville.coupes(*a) < 0
    note = lambda x: ville.dans_les_murs(*x) + 6. * ville.dans_les_murs(*x, voitures=True)
    meilleur, tour, taille = note(a), a[3].copy(), a[4].copy()
    for g in TAILLES:
        for s in np.arange(12) * 30.:
            x = list(a)
            x[3], x[4] = (a[3] + s) % 360, np.maximum(g * a[4], plancher)
            if s:                                             # un cocotier penché ne tourne pas : son pied et sa couronne sont fixés
                x[3] = np.where(palme, a[3], x[3])
            n = note(x) + 9. * (1 - x[4] / a[4]) + .5 * (s != 0)
            k = n < meilleur - 1.5
            q = np.flatnonzero(k & ~bas & sain)                    # la largeur déplace aussi le tronc
            k[q] = ville.coupes(*(y[q] for y in x), marge=.01) < 0
            meilleur, tour, taille = np.where(k, n, meilleur), np.where(k, x[3], tour), np.where(k, x[4], taille)
    bilan["tournes_ou_tailles"] = int(((tour != a[3]) | (taille != a[4])).sum())
    bilan["taille_mediane_des_tailles"] = round(float(np.median((taille / a[4])[taille < a[4]])), 2) if (taille < a[4]).any() else None
    t["lacet"][pres], t["large"][pres] = tour, taille
    # Un arbre dont les branches basses couvrent une voiture : une espèce de même taille à couronne plus haute
    hauts = np.flatnonzero(garde & ~ville.bas[t["modele"]] & ~ville.palme[t["modele"]])
    d = ville.dans_les_murs(*tout(hauts), voitures=True)
    for i in hauts[d > 3]:
        m = int(t["modele"][i])
        H, R = ville.haut[m] * t["haut"][i], ville.rayon[m] * t["large"][i]
        loin = np.abs(np.log(H / ville.haut)) + np.abs(np.log(R / ville.rayon))
        k = np.flatnonzero(~ville.bas & ~ville.palme & (loin < 1.2) & (ville.libre / ville.haut * H > 1.25 * ville.libre[m] * t["haut"][i]))
        if not len(k):
            continue
        x = [np.repeat(v, len(k), 0) for v in tout(np.array([i]))]
        x[0], x[4], x[5] = k, R / ville.rayon[k], H / ville.haut[k]
        v = ville.dans_les_murs(*x, voitures=True) + 3 * loin[k] + 99 * (ville.coupes(*x) >= 0)
        if v.min() < ville.dans_les_murs(*tout(np.array([i])), voitures=True)[0] - 3:
            b = int(v.argmin())
            t["modele"][i], t["large"][i], t["haut"][i] = k[b], x[4][b], x[5][b]
            bilan["changes_pour_une_voiture"] += 1
    genantes, bilan["plantes_basses_poussees"] = ecarter_les_basses(ville, sol, t, garde, tout)
    garde[genantes] = False
    bilan["plantes_basses_retirees"] = {"en_tout": len(genantes), "vues_au_laser": int((genantes < len(fiches)).sum())}
    np.save(POSES, fiches[garde[:len(fiches)]])
    t = t[garde]
    P.ecrire_instances("arbres", modeles, t[list(P.T_INSTANCE.names)], np.c_[t["vers_est"], t["vers_sud"]])
    apres, r = compter(ville, t)
    bilan = {"avant": avant, "apres": apres, **bilan, "instances": len(t)}
    (RAPPORTS / "degager.json").write_text(json.dumps(bilan, indent=1, ensure_ascii=False), encoding="utf-8")
    print(json.dumps(bilan, ensure_ascii=False))


def controler():
    modeles, t = lire()
    print(json.dumps(compter(Ville(t, [x.split("SM_")[-1] for x, _ in modeles]), t)[0], ensure_ascii=False))


if __name__ == "__main__":
    for etape in sys.argv[1:] or ["degager"]:
        globals()[etape]()
