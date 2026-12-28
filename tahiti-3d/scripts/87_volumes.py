"""Volume des façades : avancées de toit, gouttières, balcons, nez de dalle, appuis, grilles, climatiseurs, bandeaux de boutique unis.

Tout est déduit : aucun de ces éléments n'est relevé. Leur forme et leur fréquence viennent des vues de rue libres de Papeete (docs/sources.md). Ils se
posent sur les murs et les toits mesurés sans les déplacer, travée par travée, là où la matière des murs (ue/bati.py) dessine ses fenêtres : `travees`
refait le même calcul. Rien n'entre dans le bâtiment voisin ni au-dessus d'une chaussée.
Sorties : produits/gltf/habillage/SM_volumes_*.glb, produits/gltf/habillage_volumes.json, docs/rapports/volumes.json
Usage : python scripts/87_volumes.py            après 33_batiments.py et 81_auvents.py ; quelques minutes
"""
import importlib
import json
import struct
import sys
from collections import Counter, defaultdict

import geopandas as gpd
import numpy as np
import shapely
from scipy.sparse import coo_matrix
from scipy.sparse.csgraph import connected_components

from commun import CARRE_X0, CARRE_Y0, PRODUITS, RAPPORTS

R = importlib.import_module("78_rues")
LUES = dict(enumerate(json.loads((PRODUITS / "facades.json").read_text(encoding="utf-8")), 1))
STYLES = {k: f["style"] for k, f in LUES.items()}
RDC = {k: f.get("rdc", 0) for k, f in LUES.items()}                                         # 0 au hasard, 1 commerce, 2 rideau, 3 comme les étages, 4 ouvert
BALCON = 1.15                                   # m, avancée d'un balcon : la même que dans 33_batiments.py, qui décide quels murs en ont
SUR_BALCON = .9                             # m de mur au-dessus d'un balcon : sans lui, la dalle flotterait
# Couleurs : part de lumière renvoyée, sur 255. Parts d'après les vues de rue
RIVES = [((156, 153, 145), 9), ((128, 118, 96), 3), ((44, 26, 14), 3), ((18, 50, 34), 2), ((22, 38, 62), 1), ((92, 90, 86), 2), ((74, 18, 12), 1)]
BLANC, BETON, ALU, ZINC, SOMBRE = (156, 154, 148), (128, 125, 117), (120, 122, 122), (104, 106, 106), (20, 21, 22)
BANDEAUX = [(150, 148, 142), (138, 132, 118), (74, 16, 13), (16, 30, 62), (20, 46, 32), (24, 24, 26), (92, 90, 86), (120, 108, 82)]
BACHES = [(30, 52, 42), (38, 52, 70), (110, 98, 74), (120, 118, 110)]


def matiere(rvb):
    """Le béton nu garde l'enduit coulé des murs. Bois, métal et maçonnerie peinte prennent la peinture unie de 93_bati.py : pas de joints de coffrage sur un volet."""
    return "Muret" if tuple(rvb) == BETON else "Bati"


def tirer(choix, h):
    """L'élément de `choix` ((valeur, poids), ...) où tombe h, entre 0 et 1."""
    c = np.cumsum([p for _, p in choix])
    return choix[int(np.searchsorted(c, h * c[-1], "right").clip(0, len(choix) - 1))][0]


def hasard(x, y, teinte):
    """HASARD de ue/bati.py, au bit près."""
    m = 0xFFFFFFFF
    h = (int(np.floor(x * 16 + .5)) * 374761393 + int(np.floor(y * 16 + .5)) * 668265263 + teinte * 2246822519) & m
    return ((((h ^ (h >> 13)) * 1274126177) & m) >> 16) / 65536


def lire(chemin):
    """Les parties d'une tuile de 33_batiments.py, dans le repère local (est, nord, altitude)."""
    b = chemin.read_bytes()
    n = struct.unpack("<I", b[12:16])[0]
    g, d, r = json.loads(b[20:20 + n]), b[28 + n:], {}
    types, tailles = {5126: "<f4", 5125: "<u4", 5123: "<u2", 5121: "u1"}, {"SCALAR": 1, "VEC2": 2, "VEC3": 3, "VEC4": 4}

    def acces(i):
        a = g["accessors"][i]
        k = tailles[a["type"]]
        return np.frombuffer(d, types[a["componentType"]], a["count"] * k, g["bufferViews"][a["bufferView"]]["byteOffset"]).reshape(-1, k)
    for p in g["meshes"][0]["primitives"]:
        x = {k: acces(i) for k, i in p["attributes"].items()}
        x["I"] = acces(p["indices"]).astype(int).reshape(-1, 3)
        for k in ("POSITION", "NORMAL"):
            x[k] = np.stack([x[k][:, 0], -x[k][:, 2], x[k][:, 1]], 1).astype("f8")
        r[g["materials"][p["material"]]["name"]] = x
    return r


class Volumes:
    """Boîtes et facettes, gardées en vrac puis rangées par tuile."""
    def __init__(self):
        self.boites, self.faces, self.compte = [], defaultdict(list), Counter()
        self.tuyaux = []

    def boite(self, mur, u0, u1, v0, v1, w0, w1, rvb, fin=False):
        """Boîte devant un mur : u le long, v au-dessus du sol du bâtiment, w vers la rue. fin : le devant et les deux côtés suffisent."""
        if u1 - u0 > .01 and v1 - v0 > .005:
            self.boites.append((*mur["a"], *mur["t"], mur["z0"], u0, u1, v0, v1, w0, w1, *rvb, fin))

    def face(self, points, rvb, nom=None, alpha=255, deux=False, uv=None):
        """uv : repères de la matière à chaque sommet, quand ils continuent ceux d'une autre surface."""
        nom = nom or matiere(rvb)
        p = np.asarray(points, "f8")
        n = np.cross(p[1] - p[0], p[2] - p[0])
        l = np.linalg.norm(n)
        if l < 1e-7 and len(p) > 3:
            n = np.cross(p[2] - p[0], p[3] - p[0])
            l = np.linalg.norm(n)
        if l < 1e-7:
            return
        self.faces[nom].append((p, n / l, (*rvb, alpha), uv))
        if deux:
            self.faces[nom].append((p[::-1], -n / l, (*rvb, alpha), uv and uv[::-1]))

    def tige(self, a, b, r, rvb):
        """Barre carrée entre deux points."""
        a, b = np.asarray(a, "f8"), np.asarray(b, "f8")
        d = (b - a) / max(np.linalg.norm(b - a), 1e-6)
        s = np.cross(d, [0, 0, 1.]) if abs(d[2]) < .9 else np.cross(d, [1., 0, 0])
        s *= r / np.linalg.norm(s)
        h = np.cross(s, d)
        c = [s + h, h - s, -s - h, s - h]
        for i in range(4):
            j = (i + 1) % 4
            self.face([a + c[j], a + c[i], b + c[i], b + c[j]], rvb)

    def tuyau(self, a, b, r, rvb):
        """Tube à huit pans entre deux points."""
        a, b = np.asarray(a, "f8"), np.asarray(b, "f8")
        d = (b - a) / max(np.linalg.norm(b - a), 1e-6)
        s = np.cross(d, [0, 0, 1.]) if abs(d[2]) < .9 else np.cross(d, [1., 0, 0])
        s /= np.linalg.norm(s)
        h = np.cross(s, d)
        c = [r * (s * np.cos(q) - h * np.sin(q)) for q in np.arange(8) * np.pi / 4]
        for i in range(8):
            j = (i + 1) % 8
            self.face([a + c[j], a + c[i], b + c[i], b + c[j]], rvb)

    def pluvial(self, m, u, w, haut, bas, r, rvb):
        """Descente d'eau le long d'un mur : tube, un collier scellé tous les 1,50 m environ, un coude qui rejette au pied. Hauteurs au-dessus du sol du bâtiment."""
        p = lambda v, w: np.r_[m["a"] + m["t"] * u + m["n"] * w, m["z0"] + v]
        self.tuyau(p(haut, w), p(bas + .16, w), r, rvb)
        self.tuyau(p(bas + .16, w), p(bas + .06, w + .09), r, rvb)
        k = max(int(round((haut - bas - .6) / 1.5)), 1)
        for i in range(k):
            v = bas + .45 + (haut - bas - .75) * i / max(k - 1, 1)
            self.boite(m, u - r - .014, u + r + .014, v, v + .032, 0, w + r + .008, ZINC, True)
        self.compte["colliers"] += k
        self.tuyaux.append([round(float(x), 2) for x in p(0, w)[:2]])

    def ecrire(self, tas):
        b = np.array(self.boites, "f8")
        a, t, z0, (u0, u1, v0, v1, w0, w1), rvb = b[:, :2], b[:, 2:4], b[:, 4], b[:, 5:11].T, b[:, 11:14].round().astype("u1")
        gros = b[:, 14] < .5
        n = np.c_[t[:, 1], -t[:, 0]]
        coin = lambda u, v, w: np.c_[a + t * u[:, None] + n * w[:, None], z0 + v]
        T, N, H = np.c_[t, 0 * z0], np.c_[n, 0 * z0], np.tile([0, 0, 1.], (len(b), 1))
        P, Q, C, UV = [], [], [], []
        for coins, sens, garde in (
                (((u0, v0, w1), (u1, v0, w1), (u1, v1, w1), (u0, v1, w1)), N, None), (((u0, v1, w1), (u1, v1, w1), (u1, v1, w0), (u0, v1, w0)), H, gros),
                (((u0, v0, w0), (u1, v0, w0), (u1, v0, w1), (u0, v0, w1)), -H, gros), (((u1, v0, w1), (u1, v0, w0), (u1, v1, w0), (u1, v1, w1)), T, None),
                (((u0, v0, w0), (u0, v0, w1), (u0, v1, w1), (u0, v1, w0)), -T, None), (((u1, v0, w0), (u0, v0, w0), (u0, v1, w0), (u1, v1, w0)), -N, gros & (w0 > .05))):
            k = np.ones(len(b), bool) if garde is None else garde
            p = np.stack([coin(*c) for c in coins], 1)[k]
            P.append(p)
            Q.append(np.repeat(sens[k][:, None], 4, 1))
            C.append(np.repeat(np.c_[rvb, np.full(len(b), 255, "u1")][k][:, None], 4, 1))
            UV.append(np.stack([np.stack([c[0], c[1] - v0 + 1.], 1) if abs(sens[0, 2]) < .5 else np.stack([c[0], c[2] + 1.], 1) for c in coins], 1)[k])
        P, Q, C, UV = (np.concatenate(x) for x in (P, Q, C, UV))
        # Chaque face regarde du côté de sa normale
        envers = (np.cross(P[:, 1] - P[:, 0], P[:, 2] - P[:, 0]) * Q[:, 0]).sum(1) < 0
        for x in (P, C, UV):
            x[envers] = x[envers][:, ::-1]
        nu = (C[:, 0, :3] == BETON).all(1)
        for nom, k in (("Muret", nu), ("Bati", ~nu)):
            if k.any():
                self.verser(tas, nom, P[k].reshape(-1, 3), Q[k].reshape(-1, 3), C[k].reshape(-1, 4), UV[k].reshape(-1, 2), np.full(k.sum(), 4))
        for m, l in self.faces.items():
            k = np.array([len(x[0]) for x in l])
            P = np.concatenate([x[0] for x in l])
            N = np.repeat([x[1] for x in l], k, 0)
            long = np.cross([0, 0, 1.], N)
            long = np.where(np.abs(N[:, 2:]) > .98, [1., 0, 0], long)
            long /= np.linalg.norm(long, axis=1)[:, None]
            haut = np.cross(N, long)
            debut = np.repeat(np.r_[0, np.cumsum(k)[:-1]], k)
            UV = np.c_[((P - P[debut]) * long).sum(1), ((P - P[debut]) * haut).sum(1) + 2.]
            d = np.r_[0, np.cumsum(k)]
            for i, x in enumerate(l):
                if x[3] is not None:
                    UV[d[i]:d[i + 1]] = x[3]
            self.verser(tas, m, P, N, np.repeat(np.array([x[2] for x in l], "u1"), k, 0), UV, k)

    @staticmethod
    def verser(tas, matiere, P, N, C, UV, k):
        """Faces convexes de k sommets, rangées par tuile."""
        debut = np.r_[0, np.cumsum(k)[:-1]]
        c = np.floor((P[debut, :2] - (CARRE_X0, CARRE_Y0)) / R.TUILE).astype(int)
        for i, j in np.unique(c, axis=0):
            q = np.flatnonzero((c == (i, j)).all(1))
            sommets = np.concatenate([np.arange(debut[x], debut[x] + k[x]) for x in q])
            neuf = np.r_[0, np.cumsum(k[q])[:-1]]
            tri = np.concatenate([np.stack([neuf[k[q] > m + 1], neuf[k[q] > m + 1] + m, neuf[k[q] > m + 1] + m + 1], 1) for m in range(1, k[q].max() - 1)])
            tas.d.setdefault((int(i), int(j)), {}).setdefault(matiere, []).append((P[sommets], tri, N[sommets], UV[sommets], C[sommets]))


def murs(x, centre):
    """Chaque mur d'une tuile : son repère, sa façade et les bords hauts de son contour."""
    P, I = x["POSITION"] + centre, x["I"]
    n = len(P)
    _, qui = connected_components(coo_matrix((np.ones(2 * len(I)), (np.r_[I[:, 0], I[:, 1]], np.r_[I[:, 1], I[:, 2]])), (n, n)), directed=False)
    ordre = np.argsort(qui[I[:, 0]], kind="stable")
    I = I[ordre]
    for T in np.split(I, np.flatnonzero(np.diff(qui[I[:, 0]])) + 1):
        k = T[0, 0]
        nor = x["NORMAL"][k, :2]
        vraie = np.cross(P[T[:, 1]] - P[T[:, 0]], P[T[:, 2]] - P[T[:, 0]]).sum(0)
        vraie = vraie[:2] / np.linalg.norm(vraie)
        if nor @ vraie < .9999:                                 # sur une cuve, la normale écrite part de l'axe : le mur garde la sienne
            nor = vraie
        l = np.hypot(*nor)
        if l < .9:
            continue
        nor = nor / l
        t = np.array([-nor[1], nor[0]])
        s = np.unique(T)
        u, v = x["TEXCOORD_0"][s].T
        d = s[u.argmin()]
        a = P[d, :2] - t * x["TEXCOORD_0"][d, 0]
        z0 = float(P[d, 2] - x["TEXCOORD_0"][d, 1])
        c = x["COLOR_0"][k]
        genre, reste = divmod(int(c[3]), 60)
        bords = Counter()
        for i, j, m in T:
            for p, q, r in ((i, j, m), (j, m, i), (m, i, j)):
                bords[min(p, q), max(p, q)] += 1
                bords[min(p, q), max(p, q), "tiers"] = r
        haut = []
        for e, nb in bords.items():
            if len(e) == 2 and nb == 1:
                A, B = (x["TEXCOORD_0"][i].astype("f8") for i in e)
                if abs(A[0] - B[0]) < .05:
                    continue
                r = x["TEXCOORD_0"][bords[(*e, "tiers")]]
                if r[1] < A[1] + (B[1] - A[1]) * (r[0] - A[0]) / (B[0] - A[0]):
                    haut.append((A, B) if A[0] < B[0] else (B, A))
        yield {"a": a, "t": t, "n": nor, "z0": z0, "L": float(x["TEXCOORD_1"][k, 0]), "rive": float(x["TEXCOORD_1"][k, 1]), "pied": x["TEXCOORD_2"][k].astype("f8"),
               "bas": float(v.min()), "teinte": int(c[1]), "etages": max(int(c[2]), 1), "genre": genre, "fiche": int(c[1]) if reste & 1 else 0, "balcon": bool(reste & 2), "haut": haut}


def profil(m):
    """Le haut du mur, morceau par morceau : (de, à, hauteur, hauteur). Un toit à plusieurs niveaux le fait descendre par endroits ; `rive` n'en garde que le plus haut."""
    if "profil" not in m:
        x = np.unique(np.clip([0., m["L"], *(q[0] for e in m["haut"] for q in e)], 0, m["L"]))
        r = []
        for a, b in zip(x[:-1], x[1:]):
            ici = [(A, B) for A, B in m["haut"] if A[0] <= (a + b) / 2 <= B[0]]
            z = [[A[1] + (B[1] - A[1]) * (u - A[0]) / (B[0] - A[0]) for u in (a, b)] for A, B in ici]
            r.append((a, b, *(max(z, key=sum) if z else (m["rive"], m["rive"]))))
        m["profil"] = r
    return m["profil"]


def sommet(m, u0, u1):
    """Hauteur du mur à son point le plus bas entre u0 et u1."""
    r = [np.interp((max(a, u0), min(b, u1)), (a, b), (za, zb)).min() for a, b, za, zb in profil(m) if b > u0 + .005 and a < u1 - .005]
    return float(min(r)) if r else m["rive"]


def plafond(m, u0, u1, w):
    """Sous-face du toit entre u0 et u1, à w du mur : un pan qui descend en débordant y passe plus bas que le haut du mur. Le pan est prolongé au-delà de son bord, sinon
    ce qui le dépasse d'en dessous paraît le traverser. Rend cette hauteur (infinie sans toit au bord) et l'avancée du toit à cet endroit."""
    z, avance = np.inf, 0.
    for a, b, za, zb, pente, d in m.get("debords", ()):
        if b > u0 + .005 and a < u1 - .005:
            z, avance = min(z, np.interp((max(a, u0), min(b, u1)), (a, b), (za, zb)).min() + min(0., pente * w)), max(avance, d)
    return float(z), avance


def pied_de_tuyau(V, m, u, w):
    """Où s'arrête une descente d'eau : au sol juste devant le mur, ou au toit d'en dessous. Rien si le mur ne va pas jusque-là, ou si la chaussée le touche."""
    p = m["a"] + m["t"] * u + m["n"] * (w + .06)
    if len(V.rue.query(shapely.Point(p), predicate="dwithin", distance=.05)):
        return None
    if len(V.toits.query(shapely.Point(p), predicate="intersects")):
        return float(np.interp(u, (0, m["L"]), m["pied"]))
    z = float(V.sol(p[None])[0] - m["z0"])
    return z if z > m["bas"] else None                          # faux aussi hors du relief


def tenue(m, z, mini=.3):
    """Les parts du mur qui montent jusqu'à z : rien ne s'accroche là où il n'y a pas de mur."""
    r = []
    for a, b, za, zb in profil(m):
        if max(za, zb) < z:
            continue
        if min(za, zb) < z:
            c = a + (b - a) * (z - za) / (zb - za)
            a, b = (a, c) if za > zb else (c, b)
        if r and a - r[-1][1] < .01:
            r[-1][1] = b
        else:
            r.append([a, b])
    return [(a, b) for a, b in r if b - a > mini]


def travees(m):
    """Les ouvertures d'un mur, comme les dessine ue/bati.py : (colonne, étage, nature, gauche, largeur, allège, hauteur)."""
    f = np.float32
    T, L, rive, genre = f(m["teinte"] / 255), m["L"], m["rive"], m["genre"]
    frac = lambda x: float(x - np.floor(x))
    r2, r3 = frac(f(T * f(97.3)) + f(.31)), frac(f(T * f(61.1)) + f(.67))
    style = STYLES.get(m["fiche"], 0)
    if m["fiche"]:
        r2, r3 = .2 if style == 1 else .95 if style == 4 else .55, .2 if style == 2 else .8
    hf = rive / m["etages"]
    pas = 6.5 if genre == 2 else 2.9 + 1.3 * r2 if genre == 1 else 2.8 + r2
    nb = max(1, int(np.floor(L / pas + .5)))
    wb = L / nb
    m |= {"hf": hf, "wb": wb, "nb": nb, "r2": r2, "r3": r3, "style": style}
    r = []
    if L <= 2.5 or hf <= 2.1 or style in (5, 6, 8):
        return r
    for i in range(nb):
        pied = m["pied"][0] + (m["pied"][1] - m["pied"][0]) * (i + .5) * wb / max(L, .01)
        niveau = int(np.ceil((pied - .6) / hf))
        ecart0 = pied - niveau * hf
        for e in range(max(niveau, 0), m["etages"]):
            rdc = e == niveau
            seuil, ecart = rdc and ecart0 > -.3, max(ecart0, 0)
            h1, h2, hb = hasard(i + .5, e + .5, m["teinte"]), hasard(i * 1.7 + 3.1, e * 1.7 + 3.1, m["teinte"]), hasard(i, 7., m["teinte"])
            entree = hasard(L, 19., m["teinte"]) < .55
            nature = large = allege = haut = 0
            porte = np.floor(r3 * nb)
            if genre == 0 or (genre == 1 and r2 < .35):
                nature, large, allege = 1, min(1.1 + .8 * h1 if genre == 0 else 1.5, wb - .6), .92
                haut = min(1.25, hf - allege - .3)
                if seuil and i == porte and entree:
                    nature, large, allege = 2, .95, ecart + .02
                    haut = min(2.1, hf - allege - .2)
                elif h2 < .18:
                    nature = 0
            elif genre == 1:
                if r2 < .72:
                    nature, large, allege, haut = 3, wb - .36, 0, hf - .38
                else:
                    nature, large, allege, haut = 1, wb - .16, .95, hf - .95 - .55
            elif genre == 2:
                if seuil and hb < .42 and wb > 4:
                    nature, large, allege, haut = 5, min(4.2, wb - 1), ecart, min(4.2, rive - pied - .7)
            elif seuil and i == porte and entree:
                nature, large, allege = 2, .9, ecart + .02
                haut = min(2., hf - allege - .15)
            bas = RDC.get(m["fiche"], 0)
            if genre in (1, 2) and seuil and bas == 4:
                nature, large, allege = 3, wb - .5, ecart
                haut = min(3.2, hf - .45) - allege
            elif genre == 1 and seuil and (rive > 5 or bas) and bas < 3:
                nature = 5 if bas == 2 or (not bas and hb < .38) else 4
                large, allege = wb - .34, ecart + (.16 if nature == 4 else 0)
                haut = min(2.75, hf - .35) - allege
            if large >= .4 and haut >= .4 and nature and sommet(m, i * wb + (wb - large) / 2, i * wb + (wb + large) / 2) > e * hf + allege + haut - .05:
                r.append((i, e, nature, i * wb + (wb - large) / 2, large, e * hf + allege, haut))
    return r


def avancees(V, liste, toit, centre, autres):
    """Le toit déborde du mur en gardant sa pente, avec sa planche de rive, sa sous-face et sa gouttière."""
    P, I = toit["POSITION"] + centre, toit["I"]
    tri = P[I]
    N = np.cross(tri[:, 1] - tri[:, 0], tri[:, 2] - tri[:, 0])
    vu = np.abs(N[:, 2]) > 1e-3                                  # ni triangle vide, ni marche verticale
    I, tri, N = I[vu], tri[vu], N[vu]
    G = -N[:, :2] / N[:, 2:]
    arbre = shapely.STRtree(shapely.polygons(tri[:, [0, 1, 2, 0], :2]))
    UV = toit["TEXCOORD_0"].astype("f8")[I]                       # les tôles de l'avancée continuent celles du pan : même repère (ue/sol.py)

    def repere(k, p):
        a, b, c = tri[k, :, :2]
        q = np.linalg.solve(np.stack([b - a, c - a], 1), (np.asarray(p)[:, :2] - a).T)
        return (UV[k, 0] + q[0][:, None] * (UV[k, 1] - UV[k, 0]) + q[1][:, None] * (UV[k, 2] - UV[k, 0])).tolist()
    bords = []
    for m in liste:
        for A, B in m["haut"]:
            a, b = (np.r_[m["a"] + m["t"] * q[0], m["z0"] + q[1]] for q in (A, B))
            c = (a + b) / 2
            k = arbre.query(shapely.Point(c[:2] - m["n"] * .06), predicate="intersects")
            if not len(k):
                continue
            z = tri[k, 0, 2] + (G[k] * (c[:2] - tri[k, 0, :2])).sum(1)
            k = k[np.abs(z - c[2]).argmin()]
            if np.abs(z - c[2]).min() > .3 or np.hypot(*G[k]) > 1.4:
                continue
            # Marche entre deux pans : si elle est très basse, ou courte et basse, un débord y serait une baguette plantée dans le toit
            d = arbre.query(shapely.Point(c[:2] + m["n"] * .15), predicate="intersects")
            z = c[2] - (tri[d, 0, 2] + (G[d] * (c[:2] + m["n"] * .15 - tri[d, 0, :2])).sum(1))
            if len(d) and np.min(z, where=z > -.05, initial=99.) < (1.5 if np.hypot(*(b - a)[:2]) < 2 else .5):
                V.compte["marches_sans_debord"] += 1
                continue
            bords.append({"a": a, "b": b, "g": G[k], "n": m["n"], "m": m, "k": k, "couleur": toit["COLOR_0"][I[k, 0]], "plat": np.hypot(*G[k]) < .06})
    coins = defaultdict(list)
    for e in bords:
        m, h = e["m"], hasard(3., 11., e["m"]["teinte"])
        genre, sens = m["genre"], e["g"] @ e["n"]
        d = {0: .45 + .45 * h, 1: .30 + .5 * h, 2: .30 + .25 * h, 3: .30}[genre]
        if e["plat"]:
            d = .55 + .25 * h if genre == 1 and hasard(5., 11., m["teinte"]) < .5 else .10
        elif abs(sens) < .5 * np.hypot(*e["g"]):                # pignon
            d *= .7
        if m["balcon"]:
            d = max(d, BALCON + .25)
        if m["bas"] > .6 + min(m["pied"]) or m["style"] == 8:                          # joue entre deux toits
            d = min(d, .25 if m["style"] != 8 else 0)            # une cuve n'a pas d'avant-toit ; sa cornière vient de 97_port.py
        if sens > .1 or np.hypot(*e["g"]) > .9:                 # un pan qui monte vers le vide, ou presque un mur : prolongé, il finirait en pointe dressée
            d = min(d, .35 if max(sens, np.hypot(*e["g"]) / 2) < .5 else 0)
        trait = shapely.LineString([e["a"][:2] + e["n"] * .05, e["b"][:2] + e["n"] * .05])
        e["d"] = min(d, autres(trait, m, e["a"][2]) - .05)
        ep = .18 if e["plat"] else .15
        m.setdefault("debords", []).append(((e["a"][:2] - m["a"]) @ m["t"], (e["b"][:2] - m["a"]) @ m["t"], e["a"][2] - m["z0"] - ep, e["b"][2] - m["z0"] - ep, sens, e["d"] if e["d"] >= .08 else 0.))      # pour `plafond`
        for x in (e["a"], e["b"]):
            coins[tuple(np.round(x * 10).astype(int))].append(e)
    for e in bords:
        d = e["d"]
        if d < .08:
            continue
        bouts, libre = [], []
        for x in (e["a"], e["b"]):
            v, seul = e["n"] * d, True
            voisins = [o for cle in {tuple(np.floor(x * 10 + s).astype(int)) for s in (0, .5, 1)} | {tuple(np.round(x * 10).astype(int))} for o in coins.get(cle, ()) if o is not e and o["d"] >= .08]
            if voisins:
                o = min(voisins, key=lambda o: abs(o["n"] @ e["n"]))
                det = e["n"][0] * o["n"][1] - e["n"][1] * o["n"][0]
                seul = abs(d - o["d"]) > .05
                if abs(det) > .25:
                    coin = np.array([d * o["n"][1] - o["d"] * e["n"][1], e["n"][0] * o["d"] - o["n"][0] * d]) / det
                    seul = np.hypot(*coin) > 1.9 * max(d, o["d"])            # angle aigu, ou deux débords trop différents : coupé droit, pas de pointe
                    v = v if seul else coin
                    V.compte["coins_coupes_droit"] += int(seul)
            bouts.append(np.r_[x[:2] + v, x[2] + e["g"] @ v])
            libre.append(seul)
        a, b, A, B = e["a"], e["b"], *bouts
        if (B - A)[:2] @ e["m"]["t"] < .05:
            continue
        m = e["m"]
        beton = e["plat"]
        rive = BETON if beton else tirer(RIVES, hasard(1., 13., m["teinte"]))
        ep = np.array([0, 0, .18 if beton else .15])
        dessous, nom = tuple(int(c * .9) for c in rive), matiere(rive)
        V.face([a, A, B, b], e["couleur"][:3], "Toit", int(e["couleur"][3]), uv=repere(e["k"], [a, A, B, b]))
        V.face([A, A - ep, B - ep, B], rive)
        V.face([a - ep, b - ep, B - ep, A - ep], dessous, nom)
        if libre[0]:
            V.face([a, a - ep, A - ep, A], rive)
        if libre[1]:
            V.face([b, B, B - ep, b - ep], rive)
        V.compte["avancees_m"] += float(np.hypot(*(b - a)[:2]))
        sens = e["g"] @ e["n"]
        L = np.hypot(*(b - a)[:2])
        if sens < -.05 and abs(a[2] - b[2]) < .06 and L > 2.5 and d > .2 and m["genre"] != 3 and hasard(7., 13., m["teinte"]) < .75:
            # Gouttière : fond, devant, et l'intérieur sombre ; une descente à un bout
            n, bas = np.r_[e["n"], 0], np.array([0, 0, .11])
            g0, g1 = A + n * .005 - [0, 0, .02], B + n * .005 - [0, 0, .02]
            h0, h1 = g0 + n * .12, g1 + n * .12
            couleur = tirer(((BLANC, 5), (ZINC, 3), (rive, 2)), hasard(9., 13., m["teinte"]))
            V.face([h0, h0 - bas, h1 - bas, h1], couleur)
            V.face([g0 - bas, g1 - bas, h1 - bas, h0 - bas], couleur)
            V.face([g0 - bas * .4, h0 - bas * .4, h1 - bas * .4, g1 - bas * .4], SOMBRE)
            V.face([g0, g0 - bas, h0 - bas, h0], couleur)
            V.face([g1, h1, h1 - bas, g1 - bas], couleur)
            V.compte["gouttieres_m"] += L
            if m["bas"] < .6 + min(m["pied"]) and not m["balcon"]:
                bouts_ = [(x[:2] - m["a"]) @ m["t"] for x in (a, b)]
                u = descente(m, *bouts_, hasard(np.round(a[0]), np.round(a[1]), 1) < .5)
                if u is None:
                    V.compte["descentes_sans_place"] += 1
                    continue
                x = a + np.r_[m["t"], 0] * (u - bouts_[0])
                sol = pied_de_tuyau(V, m, u, .06)
                if sol is None:
                    V.compte["descentes_sans_place"] += 1
                    continue
                sol, haut = m["z0"] + sol, x[2] - .62
                mur_, bord = np.r_[x[:2] + e["n"] * .06, haut], x + n * (d + .06) + [0, 0, e["g"] @ e["n"] * d - .12]
                if haut - sol > 1.2:
                    V.tuyau(bord, mur_, .04, couleur)
                    V.pluvial(m, u, .06, haut - m["z0"], sol - m["z0"], .04, couleur)
                    V.compte["descentes"] += 1


def volets(m, baie):
    """Place que prend un battant ouvert à côté d'une fenêtre, 0 si elle n'a pas de volets."""
    _, e, nature, _, large, _, _ = baie
    tire = lambda k: hasard(k, 21., m["teinte"])
    if nature != 1 or m["genre"] or tire(6.) >= .16 or m["wb"] - large <= .9 or (tire(5.) < .26 and e <= int(np.ceil((m["pied"].max() - .6) / m["hf"])) + 1):
        return 0.
    return min(large / 2, (m["wb"] - large) / 2 - .05) + .02


def descente(m, u0, u1, premier):
    """Où descendre le tuyau de la gouttière, entre u0 et u1 : au plus près d'un bout, devant ni ouverture, ni volet, ni coffret. None s'il n'y a pas la place."""
    baies, wb, genre = travees(m), m["wb"], m["genre"]
    if hasard(7.5, 260.5, (m["teinte"] * 9 + int(m["a"][0] * 7 + m["a"][1] * 13) % 251) % 251) < .22:           # 93_bati.py peut mettre son coffret au premier bout
        premier = False
    marquise = genre == 0 and hasard(7., 21., m["teinte"]) < .16
    pris = []
    for baie in baies:
        i, _, nature, u, large, _, _ = baie
        g = d = {1: .15, 2: .22, 3: .06}.get(nature, .22)
        if nature == 1:
            g = d = max(g, .22 * marquise, volets(m, baie) + .06)
        elif nature == 2:                                   # coffret d'un côté, hublot et boîtes aux lettres de l'autre
            g, d = .58, .98 if genre == 1 else .44
        elif nature in (4, 5) and genre == 1:               # bandeau ou enseigne, de deux travées en deux travées
            g, d = u - i * wb - (.06 if i % 2 == 0 else -.06), (i + 1) * wb - u - large - (.06 if i % 2 else -.06)
        pris.append((u - g, u + large + d))
    x = np.r_[u0 + .22, u1 - .22, np.arange(u0 + .12, u1 - .12, .03)]
    x = x[(x > u0 + .1) & (x < u1 - .1) & np.all([(x <= a) | (x >= b) for a, b in pris] or [np.ones(len(x), bool)], axis=0)]
    if not len(x):
        return None
    bouts = [x[np.abs(x - v).argmin()] for v in (u0 + .22, u1 - .22)]
    ecarts = [abs(bouts[0] - u0), abs(bouts[1] - u1)]
    k = 1 - premier
    return float(bouts[k if ecarts[k] < 1.2 else int(ecarts[1] < ecarts[0])])


def battant(V, m, a, l, v0, v1, rvb):
    """Un battant ouvert contre le mur : cadre, traverse, et lames inclinées dont le dessous reste dans l'ombre."""
    if l < .22:
        V.boite(m, a, a + l, v0, v1, .02, .06, rvb)
        return
    for u in (a, a + l - .055):
        V.boite(m, u, u + .055, v0, v1, .01, .06, rvb)
    milieu = (v0 + v1) / 2
    for v in (v0, milieu - .035, v1 - .07):
        V.boite(m, a + .055, a + l - .055, v, v + .07, .01, .055, rvb, True)
    p = lambda u, v, w: np.r_[m["a"] + m["t"] * u + m["n"] * w, m["z0"] + v]
    ombre = tuple(int(c * .4) for c in rvb)
    for bas, haut in ((v0 + .07, milieu - .035), (milieu + .035, v1 - .07)):
        n = max(int(round((haut - bas) / .085)), 1)
        h = (haut - bas) / n
        for k in range(n):
            y = bas + k * h
            q0, q1 = a + .055, a + l - .055
            V.face([p(q0, y, .05), p(q1, y, .05), p(q1, y + h, .022), p(q0, y + h, .022)], rvb)
            V.face([p(q0, y, .022), p(q1, y, .022), p(q1, y, .05), p(q0, y, .05)], ombre)


def climatiseur(V, m, u, v, w=.0, support=True):
    """Groupe extérieur : caisson, grille ronde sombre, deux équerres."""
    V.boite(m, u, u + .80, v, v + .55, w + .10, w + .40, (142, 142, 136))
    c, r = np.r_[m["a"] + m["t"] * (u + .30) + m["n"] * (w + .405), m["z0"] + v + .275], .21
    t, n = np.r_[m["t"], 0], np.r_[m["n"], 0]
    rond = lambda r, w, q=np.arange(17) * np.pi / 8: c + n * w + t * (r * np.cos(q))[:, None] + [[0, 0, 1]] * (r * np.sin(q))[:, None]
    V.face(rond(r, 0)[:-1], SOMBRE)
    for k in range(3):                                             # pales, puis la grille devant : trois cercles, deux barres, un moyeu
        A = rond(.18, .006, np.array([0, .45, .9]) + k * 2.094)
        V.face([c + n * .006, *A], (58, 58, 58))
    for a, b in ((.075, .085), (.140, .150), (.200, .225)):
        A, B = rond(a, .012), rond(b, .012)
        for i in range(16):
            V.face([A[i], B[i], B[i + 1], A[i + 1]], (118, 118, 113))
    for d in (t, np.array([0, 0, 1.])):
        e = np.cross(n, d)
        V.face([c + n * .013 + d * x + e * y for x, y in ((-.21, -.005), (.21, -.005), (.21, .005), (-.21, .005))], (118, 118, 113))
    V.face(rond(.04, .014)[:-1:2], (118, 118, 113))
    if support:
        for x in (.12, .64):
            V.boite(m, u + x, u + x + .04, v - .05, v, w, w + .38, ZINC)
    V.compte["climatiseurs"] += 1


def facade(V, m, libre, auvent):
    """Tout ce qui dépasse d'un mur : `libre(mur, avancée)` dit si la place est libre devant."""
    if m["style"] == 8 or m["L"] < .1 or m["rive"] < 1.5:
        return
    T, genre, baies = m["teinte"], m["genre"], travees(m)
    h = lambda k: hasard(k, 21., T)
    hf, wb, L = m["hf"], m["wb"], m["L"]
    pied = m["pied"].max()
    debout = m["bas"] < .6 + m["pied"].min()
    immeuble = genre == 1 and m["rive"] > 5 and m["style"] not in (5, 6)
    niveau = int(np.ceil((pied - .6) / hf))
    if immeuble:
        for k in range(max(niveau, 0) + 1, m["etages"]):         # nez de dalle
            if k * hf > m["bas"] + .3:
                for a, b in tenue(m, k * hf + .12):
                    V.boite(m, a, b, k * hf - .10, k * hf + .08, 0, .07, BETON)
                    V.compte["nez_de_dalle_m"] += b - a
    if L < 1.2:                                                   # un petit pan entre deux décrochés : la dalle y passe, rien d'autre
        return
    if m["balcon"]:
        plein, peinture = m["r3"] < .45, tirer(((BLANC, 6), (BETON, 2), ((134, 122, 98), 2)), h(1.))
        poteaux = h(2.) < .45 and debout
        rampe, dalles = tirer(((BLANC, 5), (ALU, 3), (SOMBRE, 2)), h(3.)), []
        for k in range(max(niveau, 0) + 1, m["etages"]):
            z = k * hf
            if z - pied < 2.3 or z < m["bas"] + .3:
                continue
            parts = tenue(m, z + SUR_BALCON, 1.)
            dalles += [(a, b, z - .16) for a, b in parts]
            for a, b in parts:
                V.boite(m, a, b, z - .16, z + .02, 0, BALCON, BETON)
                V.compte["balcons_m"] += b - a
                if plein:
                    for w0, w1, u0, u1 in ((BALCON - .10, BALCON, a, b), (0, BALCON - .10, a, a + .10), (0, BALCON - .10, b - .10, b)):
                        V.boite(m, u0, u1, z + .02, z + .92, w0, w1, peinture)
                    V.boite(m, a, b, z + .92, z + .98, BALCON - .13, BALCON + .03, BLANC)
                    continue
                V.boite(m, a, b, z + .96, z + 1.02, BALCON - .08, BALCON - .02, rampe)
                V.boite(m, a, b, z + .10, z + .14, BALCON - .065, BALCON - .035, rampe)
                for u in np.arange(a + .07, b, .13):
                    V.boite(m, u - .01, u + .01, z + .14, z + .96, BALCON - .06, BALCON - .04, rampe, True)
                for u in (a + .03, b - .03):
                    V.boite(m, u - .02, u + .02, z + .96, z + 1.02, 0, BALCON - .05, rampe)
                    for w in np.arange(.13, BALCON - .1, .13):
                        V.boite(m, u - .01, u + .01, z + .02, z + .96, w - .01, w + .01, rampe, True)
            for i in range(m["nb"]):
                if sommet(m, i * wb, (i + 1) * wb) < z + SUR_BALCON:
                    continue
                x = hasard(i + .5, k + 40.5, T)
                if 0 < i and h(4.) < .7:                          # séparation entre deux logements
                    haut = min(z + hf - .16, plafond(m, i * wb - .05, i * wb + .05, BALCON - .12)[0])
                    if haut > z + 1.05:
                        V.boite(m, i * wb - .05, i * wb + .05, z + .02, haut, 0, BALCON - .12, peinture)
                if x < .10 and not plein:                         # toile tendue contre le regard
                    V.boite(m, i * wb + .15, (i + 1) * wb - .15, z + .12, z + .95, BALCON - .035, BALCON - .025, BACHES[int(x * 400) % 4])
                    V.compte["toiles_de_balcon"] += 1
                elif x > .72:
                    climatiseur(V, m, i * wb + .25, z + .06, .02, False)
        if poteaux:
            for i in range(0, m["nb"] + 1, 2 if m["nb"] > 3 else 1):
                u = np.clip(i * wb, .10, L - .10)
                cime = min(m["rive"], sommet(m, u - .09, u + .09))
                if cime - pied < 2.3:
                    continue
                haut, avance = plafond(m, u - .09, u + .09, BALCON - .01)
                if avance < BALCON - .19:                              # le toit n'arrive pas jusque-là : le poteau s'arrête sous le dernier balcon
                    haut = max((z for a, b, z in dalles if a <= u <= b), default=0)
                if min(cime - .15, haut) - pied < 2.:
                    continue
                V.boite(m, u - .09, u + .09, m["pied"][0] + (m["pied"][1] - m["pied"][0]) * u / L - .3, min(cime - .15, haut), BALCON - .19, BALCON - .01, peinture)
                V.compte["poteaux"] += 1
    grille, marquise, brise = genre == 0 and h(5.) < .26, h(7.) < .16 and genre == 0, genre == 1 and h(8.) < .45
    if immeuble and debout and not m["balcon"] and not auvent and h(11.) < .6:
        # Toit plat : la pluie descend en façade, entre deux paires de travées, là où ni bandeau ni enseigne ne passent
        teinte = tirer(((BLANC, 5), (ZINC, 3), (BETON, 2)), h(12.))
        for i in range(2, m["nb"], 4):
            u = i * wb
            cime, sol = sommet(m, u - .15, u + .15) - .30, pied_de_tuyau(V, m, u, .125)
            if sol is not None and cime - sol > 4 and all(x + large < u - .07 or x > u + .07 for _, _, _, x, large, _, _ in baies):
                V.pluvial(m, u, .125, cime, sol, .045, teinte)
                V.boite(m, u - .11, u + .11, cime - .02, cime + .24, .0, .20, teinte)                     # boîte à eau
                V.compte["descentes_immeubles"] += 1
    metal = tirer(((BLANC, 5), (SOMBRE, 2), ((18, 50, 34), 1)), h(9.))
    bois = tirer((((44, 26, 14), 3), ((18, 52, 36), 3), ((20, 46, 84), 2), (BLANC, 3)), h(10.))
    bandeaux = m["style"] == 4 or (genre == 1 and m["r2"] >= .72)
    for baie in baies:
        i, e, nature, u, large, v, haut = baie
        if v < m["bas"] + .05:
            continue
        x = hasard(i + .5, e + 60.5, T)
        if nature == 1:
            V.boite(m, u - .08, u + large + .08, v - .07, v, 0, .11, BETON if genre else BLANC)
            V.compte["fenetres"] += 1
            if not bandeaux:
                for u0, u1, v0, v1 in ((u - .07, u, v, v + haut), (u + large, u + large + .07, v, v + haut), (u - .07, u + large + .07, v + haut, v + haut + .07)):
                    V.boite(m, u0, u1, v0, v1, 0, .035, BLANC, True)
            if grille and e <= niveau + 1:
                n = max(int(large / .13), 2)
                for k in range(n + 1):
                    V.boite(m, u + large * k / n - .007, u + large * k / n + .007, v + .01, v + haut - .01, .05, .064, metal, True)
                for z in (v + .12, v + haut - .12):
                    V.boite(m, u - .04, u + large + .04, z, z + .025, .045, .07, metal, True)
                V.compte["grilles"] += 1
            elif volets(m, baie):
                l = volets(m, baie) - .02
                for a in (u - .02 - l, u + large + .02):
                    battant(V, m, a, l, v - .02, v + haut + .02, bois)
                V.compte["volets"] += 1
            if marquise or (brise and bandeaux):
                d = .45 if marquise else .60
                A, B = (np.r_[m["a"] + m["t"] * q, m["z0"] + v + haut + .16] for q in (u - .15, u + large + .15))
                n = np.r_[m["n"], 0]
                if marquise:
                    V.face([A, A + n * d - [0, 0, .20], B + n * d - [0, 0, .20], B], bois, deux=True)
                else:
                    V.boite(m, u - .1, u + large + .1, v + haut + .10, v + haut + .20, 0, d, BETON)
                V.compte["marquises"] += 1
            if x < (.10 if genre == 0 else .22) and v - .75 > m["bas"] + .2 and large > .9:
                climatiseur(V, m, u + large / 2 - .4, v - .78)
        elif nature == 2 and debout:
            V.boite(m, u - .15, u + large + .15, v + haut + .14, v + haut + .22, 0, .85, BLANC if genre == 0 else BETON)
            coins = np.array([m["a"] + m["t"] * x + m["n"] * y for x in np.linspace(u - .15, u + large + .15, 3) for y in (.02, .5, .95)])
            sous = V.sol(coins) - m["z0"]                          # la dalle repose partout, et le terrain ne la perce nulle part
            haut_dalle = max(v - .02, np.nanmax(sous) + .02) if np.isfinite(sous).any() else v - .02
            if haut_dalle < v + .12:
                V.boite(m, u - .15, u + large + .15, min(v - .45, np.nanmin(sous) - .10) if np.isfinite(sous).any() else v - .45, haut_dalle, 0, .95, BETON)
            for u0, u1 in ((u - .07, u), (u + large, u + large + .07)):
                V.boite(m, u0, u1, v, v + haut + .07, 0, .035, BLANC)
            V.compte["portes"] += 1
            haute = v - .02 - np.interp(u + large / 2, (0, L), m["pied"])                                                # plus d'une marche à monter : une autre devant
            if haute > .19 and libre(m, u + large / 2, 1.25, 1.2):                                                       # 1,2 m restent pour passer
                V.boite(m, u - .15, u + large + .15, v - .45, v - .02 - haute / 2, .95, 1.25, BETON)
                V.compte["marches"] += 1
        elif nature == 5 and genre == 2:
            V.boite(m, u - .15, u + large + .15, v + haut, v + haut + .35, 0, .28, ALU)                                 # coffre du rideau
            for u0, u1 in ((u - .10, u), (u + large, u + large + .10)):
                V.boite(m, u0, u1, v, v + haut, 0, .10, ALU)
        elif nature == 5 and genre == 1:
            # Rideau de fer : la tôle s'enroule dans un coffre et glisse entre deux coulisses
            teinte = tirer(((ALU, 5), (ZINC, 4), (BLANC, 2)), hasard(i + .5, 82.5, T))
            V.boite(m, u - .02, u + large + .02, v + haut - .26, v + haut, 0, .21, teinte)
            for a in (u - .02, u + large - .05):
                V.boite(m, a, a + .07, v, v + haut - .26, 0, .055, teinte, True)
            V.compte["rideaux"] += 1
        elif nature == 4:
            V.boite(m, u - .03, u + large + .03, v - .06, v, 0, .06, BETON)                                             # appui de la vitrine
            V.compte["vitrines"] += 1
        if nature in (4, 5) and genre == 1 and not auvent and hasard(i // 2 + .5, 80.5, T) < .45 and hf > 2.9:
            c = BANDEAUX[int(hasard(i // 2 + .5, 81.5, T) * len(BANDEAUX))]
            V.boite(m, i * wb + (.12 if i % 2 == 0 else 0), (i + 1) * wb - (.12 if i % 2 else 0), v + haut + .06, min(v + haut + .66, (e + 1) * hf - .12), 0, .14, c)
            V.compte["bandeaux_unis"] += 1


def main():
    g = gpd.read_file(PRODUITS / "batiments.gpkg")
    formes, hauts = g.geometry.values, g.z_toit.values
    arbre = shapely.STRtree(formes)
    rue = shapely.from_wkb((R.S.SORTIE / "chaussee.wkb").read_bytes())
    rues = shapely.get_parts(rue)
    arbre_rue = shapely.STRtree(rues)
    B = importlib.import_module("33_batiments")
    monument = g.id_bati.isin(importlib.import_module("80_monuments").SANS_AJOUT).values
    auvents = json.loads((PRODUITS / "gltf" / "habillage_auvents.json").read_text(encoding="utf-8"))["tuiles"]
    dalles = []
    from maillage import Sol, lire_glb
    for t in auvents:
        q = lire_glb(PRODUITS / "gltf" / t["fichier"])[..., :2] + (t["est"], t["nord"])
        dalles.append(shapely.polygons(q[:, [0, 1, 2, 0]]))
    dalles = np.concatenate(dalles)
    dalles = shapely.STRtree(dalles[shapely.area(dalles) > .2])

    def libre(m, u, w, marge=.60):
        """La place est-elle libre à w du mur, sans mordre sur la chaussée ni sur un voisin ?"""
        p = shapely.Point(m["a"] + m["t"] * u + m["n"] * w)
        return not len(arbre_rue.query(p, predicate="dwithin", distance=marge)) and not len(arbre.query(p, predicate="intersects"))
    V = Volumes()
    V.sol = Sol()
    V.rue, V.toits = arbre_rue, arbre
    seules = set(sys.argv[1:])
    for t in json.loads((PRODUITS / "gltf" / "batiments.json").read_text(encoding="utf-8"))["tuiles"]:
        if seules and t["fichier"].split("SM_")[1][:-4] not in seules:
            continue
        x, centre = lire(PRODUITS / "gltf" / t["fichier"]), np.array([t["est"], t["nord"], 0.])
        if "Mur" not in x or "Toit" not in x:
            continue
        liste = list(murs(x["Mur"], centre))
        dedans = shapely.points(np.array([m["a"] + m["t"] * m["L"] / 2 - m["n"] * .12 for m in liste]))
        qui = np.full(len(liste), -1)
        i, j = arbre.query(dedans, predicate="intersects")
        qui[i] = j
        garde = []
        for m, k in zip(liste, qui):
            if k >= 0 and not monument[k]:
                m["bati"] = k
                m["style"] = STYLES.get(m["fiche"], 0)
                garde.append(m)

        def autres(trait, m, z):
            """Distance au bâtiment voisin le plus proche qui monte jusque-là."""
            k = arbre.query(trait, predicate="dwithin", distance=2.)
            k = k[(k != m["bati"]) & (hauts[k] > z - .5)]
            return float(shapely.distance(trait, formes[k]).min()) if len(k) else 9.
        for m in garde:
            dessus = shapely.LineString([m["a"] + m["t"] * .3 + m["n"] * .5, m["a"] + m["t"] * max(m["L"] - .3, .31) + m["n"] * .5])
            colle = arbre.query(dessus, predicate="intersects")
            colle = colle[(colle != m["bati"])]
            m["cache"] = len(colle) and shapely.length(shapely.intersection(dessus, shapely.union_all(formes[colle]))) > .4 * m["L"] and hauts[colle].max() > m["z0"] + m["rive"] - 1.5
            m["dans"] = shapely.length(shapely.intersection(dessus, formes[m["bati"]])) > .3 * m["L"]
        avancees(V, garde, x["Toit"], centre, autres)
        for m in garde:
            if m["cache"] or m["dans"]:
                continue
            facade(V, m, libre, bool(len(dalles.query(shapely.Point(m["a"] + m["t"] * m["L"] / 2 + m["n"] * .5), predicate="intersects"))))
    tas = R.Tas("volumes")
    V.ecrire(tas)
    (PRODUITS / "descentes.json").write_text(json.dumps(V.tuyaux), encoding="utf-8")          # 89_enseignes.py les évite
    bilan = {k: round(v) for k, v in sorted(V.compte.items())} | {"triangles": int(tas.ecrire())}
    if not seules:
        (RAPPORTS / "volumes.json").write_text(json.dumps(bilan, indent=1, ensure_ascii=False), encoding="utf-8")
    print(json.dumps(bilan, ensure_ascii=False))


if __name__ == "__main__":
    main()
