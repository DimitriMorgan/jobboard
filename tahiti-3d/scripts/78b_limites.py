"""Murs, clôtures et soutènements des parcelles : ce que 78_rues.py appelle pour les limites venues de la BD carto.

Mesuré, et jamais déplacé : le tracé de chaque limite, son genre (mur, clôture, haie, soutènement), sa hauteur quand le laser l'a touchée.
Pas dessiné : ce qui longe un bâtiment à moins de 60 cm, et un passage en face des portes sur rue et des boutiques enfermées (traces()).
Déduit : la construction (enduit peint, parpaings bruts, pierre de basalte, béton banché), le couronnement, les piliers, le modèle de clôture, la patine.
Les parts viennent de 42 limites comptées à l'œil sur les vues de rue libres de 2019 et 2025 : trois murs sur quatre sont noircis en haut, un sur cinq
est en pierre de basalte, un sur huit en parpaings laissés bruts.
Sorties : modeles/clotures/*.glb, unreal/matieres/T_Moellon_{D,N}.png, unreal/limites.npz (tracé dessiné et bouts libres, pour 94a_abords.py),
          Donnees/instances_limites.bin
Usage : appelé par 78_rues.py murs ; python scripts/78b_limites.py modeles image   pour ne refaire que les modèles et l'image de la pierre
"""
import importlib
import json
import sys

import geopandas as gpd
import numpy as np
import shapely
import shapely.ops
from scipy import ndimage as ndi
from scipy.ndimage import gaussian_filter1d, maximum_filter1d, minimum_filter1d, uniform_filter1d
from scipy.spatial import cKDTree

from commun import ORIGINE, PRODUITS
from maillage import ecrire_glb, vers_gltf

R = importlib.import_module("78_rues")
S, P = R.S, R.P
MURS = [((.62, .59, .53), 5), ((.55, .50, .41), 3), ((.36, .35, .33), 4), ((.66, .65, .62), 4), ((.52, .43, .28), 1), ((.42, .27, .20), 1), ((.36, .42, .33), 1)]
HAUTEUR = {"MUR": 1.8, "CLOTURE": 1.6, "HAIE": 1.7}       # faute de mesure
PANNEAU = 2.0
ENDUIT, PARPAING, PIERRE, BANCHE = range(4)                # lu par la matière dans l'alpha du sommet : sorte x 64 + hasard du mur
EPAIS = {ENDUIT: .16, PARPAING: .16, PIERRE: .24, BANCHE: .24}
BRUT = {PARPAING: (.30, .29, .27), PIERRE: (.42, .42, .42), BANCHE: (.33, .32, .29)}       # l'enduit prend une teinte de MURS
CIMENT = (.34, .33, .30)
# Modèle : (hauteur dessinée, m). Tous font 1 m de haut dans leur fichier : la table les étire à la hauteur voulue, et les mailles retrouvent leur forme
CLOTURES = {"grillage": 1.6, "barreaux": 1.5, "tole": 1.6, "grillage_fil": 1.6, "grillage_bas": 1., "soude": 1.6, "soude_bas": 1., "voile": 1.6, "barreaux_bas": .9}


# ---------------------------------------------------------------- murs
def alpha(sorte, alea):
    return int(sorte) * 64 + int(alea * 63.99)


def teinte(rvb, sorte, alea):
    return np.array([*(np.array(rvb) * 255).round().astype(int), alpha(sorte, alea)])


def bande(tas, a, b, nor, ua, ub, c, libre=None):
    """Bande de quadrilatères entre deux lignes de points (n x 3). ua, ub : n x 4, (le long, hauteur du rang) puis (sous le sommet, au-dessus du sol)."""
    k, i = len(a), np.arange(len(a) - 1)
    i = i if libre is None else i[libre]
    if not len(i):
        return
    xyz, nor = np.concatenate([a, b]), np.broadcast_to(nor, (k, 3))
    tri = np.concatenate([np.c_[i, i + 1, i + k], np.c_[i + 1, i + k + 1, i + k]])
    f = np.cross(xyz[tri[:, 1]] - xyz[tri[:, 0]], xyz[tri[:, 2]] - xyz[tri[:, 0]])
    n2 = np.concatenate([nor, nor])
    tri = np.where(((f * n2[tri[:, 0]]).sum(1) < 0)[:, None], tri[:, ::-1], tri)
    tri = tri[np.linalg.norm(f, axis=1) > 1e-7]
    if len(tri):
        tas.ajouter("MurCloture", xyz, tri, n2, np.concatenate([ua, ub]), c)


def carres(tas, q, nor, uv, c):
    """Quadrilatères isolés : q (n x 4 x 3), nor (n x 3), uv (n x 4 x 4), c (n x 4 couleurs, ou une seule)."""
    if not len(q):
        return
    envers = (np.cross(q[:, 1] - q[:, 0], q[:, 2] - q[:, 0]) * nor).sum(1) < 0
    q, uv = np.where(envers[:, None, None], q[:, ::-1], q), np.where(envers[:, None, None], uv[:, ::-1], uv)
    i = 4 * np.arange(len(q))[:, None]
    tas.ajouter("MurCloture", q.reshape(-1, 3), np.concatenate([i + (0, 1, 2), i + (0, 2, 3)]), np.repeat(nor, 4, 0), uv.reshape(-1, 4), np.repeat(np.broadcast_to(c, (len(q), 4)), 4, 0))


def blocs(tas, p, t, a, b, z0, z1, zsol, c, dessous=False):
    """Pavés droits : centre p (n x 2), direction t (n x 2), demi-longueur a, demi-largeur b, de z0 à z1. zsol : le sol au pied."""
    n = len(p)
    if not n:
        return
    a, b, z0, z1, zsol = (np.broadcast_to(np.asarray(x, "f8"), n) for x in (a, b, z0, z1, zsol))
    g, zr = np.c_[-t[:, 1], t[:, 0]], np.floor(z0)
    for d, l, o, r in ((t, a, g, b), (-t, a, -g, b), (g, b, -t, a), (-g, b, t, a)):
        m, w = p + d * l[:, None], o * r[:, None]
        q = np.stack([np.c_[m - w, z0], np.c_[m + w, z0], np.c_[m + w, z1], np.c_[m - w, z1]], 1)
        h = z1 - z0
        uv = np.stack([np.c_[.5 - r, z0 - zr, h, z0 - zsol], np.c_[.5 + r, z0 - zr, h, z0 - zsol], np.c_[.5 + r, z1 - zr, 0 * h, z1 - zsol], np.c_[.5 - r, z1 - zr, 0 * h, z1 - zsol]], 1)
        carres(tas, q, np.c_[d, 0 * h], uv, c)
    for z, s in ((z1, 1.), (z0, -1.)) if dessous else ((z1, 1.),):
        u, w = t * a[:, None], g * b[:, None]
        q = np.stack([np.c_[p - u - w, z], np.c_[p + u - w, z], np.c_[p + u + w, z], np.c_[p - u + w, z]], 1)
        o = np.zeros(n)
        uv = np.stack([np.c_[.5 + i * a, .5 + j * b, o, z - zsol] for i, j in ((-1, -1), (1, -1), (1, 1), (-1, 1))], 1)
        carres(tas, q, np.tile([0., 0, s], (n, 1)), uv, c)


def piliers(tas, p, t, cote, z0, z1, zsol, c, chapeau=True):
    """Pilier carré et son chapeau débordant."""
    blocs(tas, p, t, cote / 2, cote / 2, z0, z1, zsol, c)
    if chapeau:
        blocs(tas, p, t, cote / 2 + .035, cote / 2 + .035, z1, np.asarray(z1) + .05, zsol, c, True)


def mur(tas, sol, p, h, rvb, sorte, alea, chape=1, pas=2, rampant=False, pilastres=0):
    """Mur plein, posé 20 cm sous le sol. rampant : son sommet suit la pente. Sinon il monte par paliers de « pas » points, de niveau, comme une maçonnerie.
    chape : 0 rien, 1 dalle débordante, 2 chaperon à deux pentes. pilastres : un pilier tous les « pilastres » points, et à chaque palier. Rend le sommet aux deux bouts."""
    e, c = EPAIS[sorte], teinte(rvb, sorte, alea)
    _, n = R.normales(p)
    z = np.maximum(sol(p + n * e / 2), sol(p - n * e / 2))
    debuts = np.arange(0, len(p) - 1, pas)
    hauts = np.array([z[i:i + pas + 1].max() for i in debuts])
    paliers = not rampant and (pas == 1 or max(np.ptp(z[i:i + pas + 1]) for i in debuts) > .15)
    if paliers:                                             # chaque joint compte deux fois : le haut d'un palier, puis celui du suivant
        k = np.concatenate([np.arange(i, min(i + pas, len(p) - 1) + 1) for i in debuts])
        niveau = np.concatenate([np.full(min(i + pas, len(p) - 1) + 1 - i, x) for i, x in zip(debuts, hauts)])
        p, n = p[k], n[k]
    u = R.longueurs(p)
    g, d, n3 = p + n * e / 2, p - n * e / 2, np.c_[n, 0 * u]
    zg, zd = sol(g), sol(d)
    zs = np.maximum(zg, zd)
    bas, haut = minimum_filter1d(np.minimum(zg, zd), 5, mode="nearest") - .2, (niveau if paliers else uniform_filter1d(zs, 3, mode="nearest")) + h
    zr = np.floor(bas.min()) if np.isfinite(bas).all() else 0.
    marche = np.hypot(*np.diff(p, axis=0).T) < 1e-6
    for b, s, zb in ((g, 1, zg), (d, -1, zd)):
        bande(tas, np.c_[b, bas], np.c_[b, haut], n3 * s, np.c_[u, bas - zr, haut - bas, bas - zb], np.c_[u, haut - zr, 0 * u, haut - zb], c, ~marche)
    # Couronnement : dalle ou chaperon, avec son dessous, visible quand il passe au-dessus des yeux
    cc, r, y0, y1, faite = c, e / 2, haut, haut, haut
    if chape:
        cc, r = teinte(CIMENT if sorte != ENDUIT or alea > .45 else rvb, ENDUIT, alea), e / 2 + .03
        y1, faite = haut + (.05 if chape == 1 else .035), haut + (.05 if chape == 1 else .08)
        for s in (1, -1):
            b, w = p + n * r * s, p + n * e / 2 * s
            bande(tas, np.c_[b, y0], np.c_[b, y1], n3 * s, np.c_[u, 0 * u, y1 - y0, haut - zs], np.c_[u, y1 - y0, 0 * u, haut - zs], cc, ~marche)
            bande(tas, np.c_[w, y0], np.c_[b, y0], -R.HAUT, np.c_[u, 0 * u, 0 * u + .05, haut - zs], np.c_[u, 0 * u + .03, 0 * u + .05, haut - zs], cc, ~marche)
    for s in (1, -1):
        pente = np.c_[n * s * (.05 / r if chape == 2 else 0), 0 * u + 1]
        bande(tas, np.c_[p, faite], np.c_[p + n * r * s, y1], pente / np.linalg.norm(pente, axis=1)[:, None], np.c_[u, 0 * u, 0 * u, haut - zs], np.c_[u, 0 * u + r, 0 * u, haut - zs], cc, ~marche)
    # Tranches : aux deux bouts, et à chaque palier
    i = np.r_[0, len(p) - 1, np.flatnonzero(marche & (np.abs(np.diff(haut)) > .01))]
    bout = np.arange(len(i)) < 2
    suivant = np.where(bout, i, np.minimum(i + 1, len(p) - 1))
    monte = haut[suivant] > haut[i]
    v = np.where(monte, suivant, i)                         # le plus haut des deux côtés de la marche
    sens = np.where(bout, np.where(i == 0, -1, 1), np.where(monte, -1, 1))[:, None]
    t = np.c_[n[i, 1], -n[i, 0]] * sens
    pied = np.where(bout, bas[i], np.minimum(haut[i], haut[suivant]))
    for w, z0, z1, q in ((e / 2, pied, haut[v], c),) + (((r, y0[v], y1[v], cc),) if chape else ()):
        o = n[i] * w
        a = np.stack([np.c_[p[i] - o, z0], np.c_[p[i] + o, z0], np.c_[p[i] + o, z1], np.c_[p[i] - o, z1]], 1)
        x = np.full(len(i), w)
        uv = np.stack([np.c_[l, y - zr, haut[v] - y if w == e / 2 else 0 * y, y - zs[i]] for l, y in ((.5 - x, z0), (.5 + x, z0), (.5 + x, z1), (.5 - x, z1))], 1)
        carres(tas, a, np.c_[t, 0 * x], uv, q)
    if pilastres:
        k = np.unique(np.r_[np.arange(pilastres, len(p) - 1, pilastres), np.flatnonzero(marche & (np.abs(np.diff(haut)) > .08))]).astype(int)
        k = k[(k > 1) & (k < len(p) - 2)]
        if len(k):
            y = np.maximum(faite[k], faite[np.minimum(k + 1, len(p) - 1)])
            piliers(tas, p[k], np.c_[n[k, 1], -n[k, 0]], e + .08, bas[k], y + .06, zs[k], c)
    return faite[0], faite[-1]


def soutenement(tas, sol, p, sorte, alea):
    """Le relief donne le haut et le bas : le mur remplit la marche. Sa crête est tendue : le relief au mètre la faisait onduler."""
    _, n = R.normales(p)
    z = np.array([sol(p + n * o) for o in (-1.2, -.6, .6, 1.2)])
    haut = np.maximum(gaussian_filter1d(maximum_filter1d(z.max(0), 7, mode="nearest"), 3.5, mode="nearest"), z.max(0) - .05) + .12
    bas = z.min(0) - .3
    if np.median(haut - bas) < .9:
        return False
    u, n3, c, e = R.longueurs(p), np.c_[n, np.zeros(len(n))], teinte(BRUT[sorte], sorte, alea), .15
    zr = np.floor(bas.min()) if np.isfinite(bas).all() else 0.
    cc = teinte(CIMENT, ENDUIT, alea)
    for s, k in ((1, (2, 3)), (-1, (0, 1))):
        b, zb = p + n * e * s, z[list(k)].min(0)
        bande(tas, np.c_[b, bas], np.c_[b, haut], n3 * s, np.c_[u, bas - zr, haut - bas, bas - zb], np.c_[u, haut - zr, 0 * u, haut - zb], c)
        w = p + n * (e + .04) * s
        bande(tas, np.c_[w, haut], np.c_[w, haut + .09], n3 * s, np.c_[u, 0 * u, 0 * u + .09, haut - zb], np.c_[u, 0 * u + .09, 0 * u, haut - zb], cc)
        bande(tas, np.c_[b, haut], np.c_[w, haut], -R.HAUT, np.c_[u, 0 * u, 0 * u + .09, haut - zb], np.c_[u, 0 * u + .04, 0 * u + .09, haut - zb], cc)
    bande(tas, np.c_[p + n * (e + .04), haut + .09], np.c_[p - n * (e + .04), haut + .09], R.HAUT, np.c_[u, 0 * u, 0 * u, haut - bas], np.c_[u, 0 * u + .38, 0 * u, haut - bas], cc)
    i = np.array([0, len(p) - 1])
    t, o = np.c_[n[i, 1], -n[i, 0]] * [[-1], [1]], n[i] * e
    a = np.stack([np.c_[p[i] - o, bas[i]], np.c_[p[i] + o, bas[i]], np.c_[p[i] + o, haut[i] + .09], np.c_[p[i] - o, haut[i] + .09]], 1)
    l, x = haut[i] - bas[i], np.zeros(2)
    carres(tas, a, np.c_[t, x], np.stack([np.c_[x + .35, bas[i] - zr, l, x], np.c_[x + .65, bas[i] - zr, l, x], np.c_[x + .65, haut[i] - zr, x, l], np.c_[x + .35, haut[i] - zr, x, l]], 1), c)
    return True


# ---------------------------------------------------------------- modèles de clôtures
class Modele:
    """Pièces d'un panneau, en mètres vrais, Z vers le haut. Sommet : R ton, G part de rouille, B terre au pied ; A prend la peinture de l'instance (Cloture) ou le motif (Maille)."""
    def __init__(self):
        self.d = {}

    def ajouter(self, nom, s, tri, nor, uv, c):
        self.d.setdefault(nom, []).append((np.asarray(s, "f8"), np.asarray(tri), np.asarray(nor, "f8"), np.asarray(uv, "f8"), np.broadcast_to(np.asarray(c, "f8"), (len(s), 4))))

    def barre(self, a, b, l, e=None, ton=1., rouille=.35, peint=1., pointe=0.):
        """Barreau à quatre faces, fermé en haut ; pointe : longueur de la pointe."""
        a, b = np.array(a, "f8"), np.array(b, "f8")
        t = (b - a) / np.linalg.norm(b - a)
        x = np.cross(t, [0, 0, 1.]) if abs(t[2]) < .9 else np.array([1., 0, 0])
        x /= np.linalg.norm(x)
        y, e = np.cross(t, x), e or l
        coins = [x * l / 2 * i + y * e / 2 * j for i, j in ((-1, -1), (1, -1), (1, 1), (-1, 1))]
        for k in range(4):
            p, q = coins[k], coins[(k + 1) % 4]
            n = (p + q) / np.linalg.norm(p + q)
            self.face([a + p, a + q, b + q, b + p], n, ton, rouille, peint)
            if pointe:
                m = n * pointe + t * l / 2
                self.face([b + p, b + q, b + t * pointe], m / np.linalg.norm(m), ton, rouille, peint)
        if not pointe:
            self.face([b + q for q in coins], t, ton, rouille, peint)

    def face(self, q, n, ton=1., rouille=.35, peint=1., nom="Cloture", uv=None):
        q = np.array(q, "f8")
        i = np.array([[0, k, k + 1] for k in range(1, len(q) - 1)])
        i = i if np.cross(q[1] - q[0], q[2] - q[0]) @ n > 0 else i[:, ::-1]
        terre = np.clip(1 - q[:, 2] / .45, 0, 1)
        self.ajouter(nom, q, i, np.tile(n, (len(q), 1)), np.zeros((len(q), 2)) if uv is None else uv, np.c_[np.full(len(q), ton), np.full(len(q), rouille), terre, np.full(len(q), peint)])

    def tube(self, a, b, r, cotes=8, ton=1., rouille=.35, peint=0., bouchon=True):
        a, b = np.array(a, "f8"), np.array(b, "f8")
        t = (b - a) / np.linalg.norm(b - a)
        x = np.cross(t, [0, 0, 1.]) if abs(t[2]) < .9 else np.array([1., 0, 0])
        x /= np.linalg.norm(x)
        y, w = np.cross(t, x), np.arange(cotes + 1) * 2 * np.pi / cotes
        n = np.cos(w)[:, None] * x + np.sin(w)[:, None] * y
        s = np.concatenate([a + n * r, b + n * r])
        i, k = np.arange(cotes), cotes + 1
        tri = np.concatenate([np.c_[i, i + 1, i + k], np.c_[i + 1, i + k + 1, i + k]])
        if np.cross(s[1] - s[0], s[k] - s[0]) @ n[0] < 0:
            tri = tri[:, ::-1]
        terre = np.clip(1 - s[:, 2] / .45, 0, 1)
        self.ajouter("Cloture", s, tri, np.concatenate([n, n]), np.zeros((len(s), 2)), np.c_[np.full(len(s), ton), np.full(len(s), rouille), terre, np.full(len(s), peint)])
        if bouchon:                                         # capuchon bombé
            h = b + t * r * .5
            s = np.concatenate([b + n[:-1] * r, [h]])
            tri = np.c_[i, (i + 1) % cotes, np.full(cotes, cotes)]
            tri = tri if np.cross(s[1] - s[0], s[-1] - s[0]) @ t > 0 else tri[:, ::-1]
            m = np.concatenate([n[:-1] + t, [t * 1.4142]]) / 1.4142
            self.ajouter("Cloture", s, tri, m, np.zeros((len(s), 2)), np.tile([ton, rouille, 0, peint], (len(s), 1)))

    def maille(self, motif, x0, x1, ligne, rouille=.3, n=1, creux=None):
        """Nappe ajourée : ligne, le profil (y, z) du bas vers le haut ; motif : 0 losange, 1 treillis soudé, 2 toile d'ombrage. creux(x, z) : flèche de la toile."""
        x, (y, z) = np.linspace(x0, x1, n + 1), np.array(ligne, "f8").T
        v = np.r_[0, np.cumsum(np.hypot(np.diff(y), np.diff(z)))]
        X, Z, Y, V = np.repeat(x, len(z)), np.tile(z, n + 1), np.tile(y, n + 1), np.tile(v, n + 1)
        if creux:
            Y = Y + creux(X, Z)
        s = np.c_[X, Y, Z]
        i = (np.arange(n)[:, None] * len(z) + np.arange(len(z) - 1)).ravel()
        tri = np.concatenate([np.c_[i, i + len(z), i + 1], np.c_[i + 1, i + len(z), i + len(z) + 1]])
        f = np.cross(s[tri[:, 1]] - s[tri[:, 0]], s[tri[:, 2]] - s[tri[:, 0]])
        nor = np.zeros_like(s)
        for k in range(3):
            np.add.at(nor, tri[:, k], f)
        nor /= np.linalg.norm(nor, axis=1)[:, None]
        self.ajouter("Maille", s, tri, nor, np.c_[X, V], np.c_[np.ones(len(s)), np.full(len(s), rouille), np.clip(1 - Z / .4, 0, 1), np.full(len(s), motif / 2)])

    def ecrire(self, nom, haut):
        """Ramené à 1 m de haut : la table rend au panneau sa vraie hauteur, et à ses mailles leur vraie forme."""
        parts = []
        for m, l in self.d.items():
            debut = np.cumsum([0] + [len(x[0]) for x in l[:-1]])
            s, n = np.concatenate([x[0] for x in l]) / [1, 1, haut], np.concatenate([x[2] for x in l]) * [1, 1, haut]
            parts.append({"nom": m, "sommets": vers_gltf(s), "triangles": np.concatenate([x[1] + k for x, k in zip(l, debut)]), "normales": vers_gltf(n / np.linalg.norm(n, axis=1)[:, None]),
                          "uv": np.concatenate([x[3] for x in l]), "couleurs": (np.concatenate([x[4] for x in l]) * 255).round().astype("u1")})
        ecrire_glb(PRODUITS / "modeles" / "clotures" / f"{nom}.glb", parts)
        return sum(len(p["triangles"]) for p in parts)


def nervures(m, x0, x1, z0, z1, pas=.19, creux=.024, ton=1., rouille=.5):
    """Bac acier : nervures en trapèze, une peau de chaque côté."""
    c, x = [], x0
    while x < x1 - 1e-6:
        for d, y in ((0, 0), (.095, 0), (.115, creux), (.170, creux), (.19, 0)):
            c.append((min(x + d * pas / .19, x1), y))
        x += pas
    c = np.array(c)
    for (a, ya), (b, yb) in zip(c[:-1], c[1:]):
        if b - a < 1e-4:
            continue
        n = np.array([-(yb - ya), b - a, 0]) / np.hypot(b - a, yb - ya)
        for s, o in ((1, .001), (-1, -.001)):
            m.face([(a, ya + o, z0), (b, yb + o, z0), (b, yb + o, z1), (a, ya + o, z1)], n * s, ton * (1. if ya == yb else .92), rouille)


def modeles():
    L, r = PANNEAU / 2, {}
    for nom, H in CLOTURES.items():
        m = Modele()
        if nom.startswith("grillage") or nom == "voile":
            m.tube((-L, 0, 0), (-L, 0, H + .03), .024, rouille=.45)
            if nom != "grillage_fil":
                m.tube((-L, 0, H - .03), (L, 0, H - .03), .019, bouchon=False, rouille=.35)
            if nom == "voile":                              # toile d'ombrage tendue devant, attachée en haut, un peu creusée entre les poteaux
                m.maille(2, -L, L, [(.028, z) for z in (.05, H * .35, H * .7, H - .02)], n=8, creux=lambda x, z: .022 * np.cos(x * np.pi / 2) * np.sin(z / H * np.pi) + .007 * np.sin(x * 11 + z * 3))
            else:
                m.maille(0, -L, L, [(.026, .03), (.026, H - .02)])
        elif nom.startswith("soude"):                       # treillis soudé rigide : plis horizontaux, poteaux carrés à capuchon
            m.barre((-L, 0, 0), (-L, 0, H + .05), .05, .05, ton=.95, rouille=.2, pointe=.012)
            plis = [.12, H - .14] if H < 1.2 else [.14, H * .5, H - .16]
            c = [(.032, .04)]
            for z in plis:
                c += [(.032, z - .05), (.062, z), (.032, z + .05)]
            m.maille(1, -L, L, c + [(.032, H)], rouille=.15)
            for z in (.2, H - .2):
                m.barre((-L - .03, .034, z), (-L + .03, .034, z), .025, .012, ton=.8)
        elif nom == "barreaux":
            m.barre((-L, 0, 0), (-L, 0, H + .02), .05, pointe=.05)
            for z in (.10, H - .22):
                m.barre((-L, 0, z), (L, 0, z), .035, .02, rouille=.5)
            for x in np.arange(-L + .11, L - .01, .11):
                m.barre((x, 0, .03), (x, 0, H - .05), .014, rouille=.35, pointe=.05)
        elif nom == "barreaux_bas":                         # tubes ronds entre deux lisses
            m.tube((-L, 0, 0), (-L, 0, H), .024, peint=1.)
            m.tube((-L, 0, H - .02), (L, 0, H - .02), .021, peint=1., bouchon=False)
            m.barre((-L, 0, .09), (L, 0, .09), .03, .02, rouille=.55)
            for x in np.arange(-L + .12, L - .01, .12):
                m.tube((x, 0, .09), (x, 0, H - .03), .008, 6, peint=1., bouchon=False)
        else:                                               # tôle nervurée devant deux lisses
            m.barre((-L, -.045, 0), (-L, -.045, H - .04), .05, peint=0., rouille=.6)
            for z in (.25, H - .18):
                m.barre((-L, -.02, z), (L, -.02, z), .04, .03, peint=0., rouille=.7)
            for a, b, dz in ((-L, -.02, .012), (-.02, L, 0.)):
                nervures(m, a, b, .02 + dz, H + dz - .01)
        r[nom] = m.ecrire(nom, H)
    print("clôtures, triangles :", r, flush=True)
    return r


# ---------------------------------------------------------------- pierre de basalte
def image(n=1024, metres=2.4):
    """Moellons de basalte jointoyés, raccordés sur les bords. D : couleur x 2 ; N : relief. Le sens de l'image est celui du mur : la ligne 0 est en bas."""
    from PIL import Image
    al = np.random.default_rng(7821)
    f = np.hypot(*np.meshgrid(np.fft.fftfreq(n) * n, np.fft.fftfreq(n) * n))
    f[0, 0] = 1

    def bruit(pente, graine):
        x = np.fft.ifft2(np.fft.fft2(np.random.default_rng(graine).normal(size=(n, n))) / f ** pente).real
        return (x - x.mean()) / x.std()
    rangs, cols = 9, 7                                      # moellons d'environ 34 x 27 cm, plus larges que hauts
    c = np.array([((j + .5 * (i % 2) + al.uniform(-.30, .30)) / cols, (i + al.uniform(-.30, .30)) / rangs) for i in range(rangs) for j in range(cols)]) % 1
    k = np.floor(al.uniform(0, 1, len(c)) + .16).astype(bool)
    c = np.concatenate([c, (c[k] + al.uniform(-.045, .045, (k.sum(), 2))) % 1])                 # quelques cales entre les grosses
    tuiles = np.concatenate([c + (i, j) for i in (-1, 0, 1) for j in (-1, 0, 1)])
    Y, X = np.mgrid[:n, :n] / n
    q = np.stack([X + .012 * bruit(1.6, 1), Y + .012 * bruit(1.6, 2)], -1).reshape(-1, 2)
    e = np.array([1., 1.3])
    a = cKDTree(tuiles * e)
    v = a.query(q * e, k=6)[1]
    p0, bord = tuiles[v[:, 0]] * e, np.full(len(q), 9.)
    for j in range(1, 6):                                   # distance au plus proche des côtés
        d = tuiles[v[:, j]] * e - p0
        L = np.linalg.norm(d, axis=1)
        bord = np.minimum(bord, (((p0 + tuiles[v[:, j]] * e) / 2 - q * e) * d).sum(1) / L)
    bord, qui = (bord * metres).reshape(n, n), (v[:, 0] % len(c)).reshape(n, n)
    al2 = np.random.default_rng(7822)
    pli, ton, large = al2.normal(0, .16, (len(c), 2)), al2.uniform(.6, 1.5, len(c)), al2.uniform(.007, .016, len(c))
    centre = ((q * e - p0) * metres).reshape(n, n, 2)
    b1, b2, b3 = bruit(1.3, 3), bruit(.9, 4), bruit(1.9, 5)
    joint = np.clip((large[qui] + .003 * b1 - bord) / .006, 0, 1)
    dome = .030 * (1 - np.exp(-np.maximum(bord - .010, 0) / .028)) + (centre * pli[qui]).sum(-1) * .35 + .0035 * b1 + .0012 * b2
    h = np.where(joint > .5, .004 + .0016 * b2 + .0010 * b1, np.maximum(dome, .001))
    h = ndi.gaussian_filter(h, .8, mode="wrap")
    pas = metres / n
    gx, gy = ((np.roll(h, -1, x) - np.roll(h, 1, x)) / (2 * pas) for x in (1, 0))
    N = np.stack([-gx, -gy, np.ones_like(h)], -1)
    N /= np.linalg.norm(N, axis=-1)[..., None]
    roux = al2.uniform(0, 1, len(c)) ** 3
    pierre = np.array([.105, .098, .090]) * (ton[qui] * np.exp(.20 * b2 + .16 * b1))[..., None]
    pierre = pierre * (1 - .32 * roux[qui][..., None]) + np.array([.17, .098, .055]) * (.32 * roux[qui] * ton[qui])[..., None]
    lichen = np.clip(b3 * .6 + b2 * .35 - .55, 0, 1)[..., None] * .55
    pierre = pierre * (1 - lichen) + .24 * lichen
    mortier = np.array([.27, .255, .225]) * np.exp(.12 * b2 + .14 * b3)[..., None]
    creux = np.clip(.45 + bord / .03, .45, 1)[..., None]                                       # l'ombre au bord de la pierre
    D = pierre * creux * (1 - joint[..., None]) + mortier * joint[..., None]
    d = PRODUITS / "unreal" / "matieres"
    for nom, x in (("D", np.clip(D * 2, 0, 1)), ("N", N * .5 + .5)):
        im = Image.fromarray((x * 255).round().astype("u1"))
        im.save(d / f"T_Moellon_{nom}.png")
    print("T_Moellon : médiane", np.median(D, (0, 1)).round(3), "pente p95", np.percentile(np.hypot(gx, gy), 95).round(2), flush=True)


# ---------------------------------------------------------------- toutes les limites
def hauteurs(p, laser, genre):
    """Hauteur au-dessus du sol lue par le laser le long de la ligne, si assez de points l'ont touchée. Un arbre qui dépasse
    fausserait la moyenne : on prend le tiers bas des hauteurs plausibles."""
    v = R.lire(laser, p[:, 0], p[:, 1], 0)
    k = v[(v > .5) & (v < 3.)]
    if len(k) >= 4 and len(k) > .35 * len(v):
        return float(np.clip(np.percentile(k, 35), .8, 2.6)), True
    return HAUTEUR[genre], False


def seuils():
    """Portes, vitrines et rideaux de fer du rez-de-chaussée que dessinent ue/bati.py et 87_volumes.py : milieu, direction du dehors, largeur, boutique ou non.
    Bâtiments de la BD carto seulement : une ouverture dans une de ses clôtures ne doit rien à OpenStreetMap."""
    V, r = importlib.import_module("87_volumes"), []
    for t in json.loads((PRODUITS / "gltf" / "batiments.json").read_text(encoding="utf-8"))["tuiles"]:
        if "osm" in t["fichier"]:
            continue
        x = V.lire(PRODUITS / "gltf" / t["fichier"])
        for m in V.murs(x["Mur"], np.array([t["est"], t["nord"], 0.])) if "Mur" in x else ():
            for _, _, nature, u, large, v, _ in V.travees(m):
                if nature in (2, 4, 5) and v >= m["bas"] + .05:
                    r.append((*(m["a"] + m["t"] * (u + large / 2))[:2], *m["n"][:2], large, nature != 2))
    return np.array(r)


def garder(l, coupes, mini=.5):
    """Ce qui reste d'une ligne une fois ôtés des intervalles (début, fin), en mètres le long d'elle : [(ligne, début, fin)]."""
    r, x = [], 0.
    for a, b in sorted(coupes) + [(l.length, l.length)]:
        if a - x > mini:
            r.append((shapely.ops.substring(l, x, a), x, a))
        x = max(x, b)
    return r


def cotes(lignes):
    """Les segments droits d'une liste de lignes, points répétés ôtés : (n, 2, 2)."""
    c, k = shapely.get_coordinates(lignes, return_index=True)
    k = np.flatnonzero(k[1:] == k[:-1])
    return np.stack([c[k], c[k + 1]], 1)[np.hypot(*(c[k + 1] - c[k]).T) > .02]


def traces(sol):
    """Le tracé dessiné : celui de la BD carto, moins deux choses.
    1. Là où un mur ou une clôture longe un bâtiment à moins de 60 cm, c'est le bâtiment qui ferme la cour : le tronçon n'est pas dessiné, et un retour le raccorde au mur.
    2. En face d'une porte sur rue ou d'une boutique enfermée derrière une limite, un passage. Déduit : la BD carto ne dit rien des portillons.
    Rend [(genre, ligne d'origine, morceaux, coupes)] et les comptes."""
    g = S.couche("constructions_lineaires")
    # La largeur des rues est déduite, la clôture est relevée : là où la chaussée déborde dessus, un trait en pleine rue serait pire que rien
    chaussee = shapely.from_wkb((S.SORTIE / "chaussee.wkb").read_bytes())
    vide = shapely.union(R.SANS_MUR, shapely.buffer(chaussee, -.5))
    shapely.prepare(vide)

    def hors(l):                                             # une ligne sur vingt touche la chaussée : ne couper que celles-là, chaque coupe coûte 27 ms
        k = shapely.intersects(vide, l)
        l[k] = shapely.difference(l[k], vide)
        return l
    lignes = [(genre, l) for genre in ("MUR", "CLOTURE", "HAIE", "MUR_SOUTENEMENT")
              for l in shapely.get_parts(hors(shapely.intersection(g[g.sous_categorie == genre].geometry.values, S.CARRE_BOITE.buffer(-.5)))) if l.length >= 1.5 and S.CARRE_BOITE.contains(l)]
    bati = shapely.buffer(shapely.make_valid(shapely.force_2d(gpd.read_file(PRODUITS / "batiments.gpkg", columns=[]).geometry.values)), 0)
    bati = shapely.get_parts(bati)
    bati = bati[(shapely.area(bati) > 2) & shapely.intersects(bati, S.CARRE_BOITE)]
    plein, bords = shapely.STRtree(bati), shapely.boundary(bati)
    c = cotes(bords)
    sens = (c[:, 1] - c[:, 0]) / np.hypot(*(c[:, 1] - c[:, 0]).T)[:, None]
    aretes = shapely.STRtree(shapely.linestrings(c))
    coupes, n = [[] for _ in lignes], {"km_colles_a_un_batiment_non_dessines": 0., "retours_vers_une_facade": 0, "passages_devant_une_boutique": 0, "passages_devant_une_porte": 0}
    pas = .25
    for i, (genre, l) in enumerate(lignes):
        if genre not in ("MUR", "CLOTURE") or not len(plein.query(l, predicate="dwithin", distance=.6)):
            continue
        s = np.linspace(0, l.length, max(int(l.length / pas), 2) + 1)
        p = shapely.get_coordinates(shapely.line_interpolate_point(l, s))
        t, colle, q = R.normales(p)[0], np.zeros(len(p), bool), shapely.points(p)
        colle[plein.query(q, predicate="intersects")[0]] = True
        j, a = aretes.query(q, predicate="dwithin", distance=.6)
        colle[j[np.abs((t[j] * sens[a]).sum(1)) > .85]] = True
        colle = ndi.binary_opening(ndi.binary_closing(np.pad(colle, 6, mode="edge"), iterations=2), iterations=3)[6:-6]
        lab, _ = ndi.label(colle)
        for x in ndi.find_objects(lab):
            a, b = s[x[0].start], s[x[0].stop - 1]
            a, b = 0. if x[0].start < 2 else a, l.length if x[0].stop > len(s) - 2 else b
            coupes[i].append((a, b, "bati"))
            n["km_colles_a_un_batiment_non_dessines"] += (b - a) / 1000
    longe = [shapely.ops.substring(l, a, b) for (_, l), c in zip(lignes, coupes) for a, b, _ in c if b - a > .1]
    # Passages : du seuil vers la rue, la première limite rencontrée, si la chaussée est à moins de 14 m (25 m pour une boutique) et si aucun bâtiment n'est entre les deux
    parts = shapely.STRtree(shapely.linestrings(cotes(shapely.boundary(shapely.get_parts(chaussee)))))
    d = seuils()
    loin = np.where(d[:, 5] > 0, 25., 14.)
    rayon = lambda q, l_: shapely.linestrings(np.stack([d[q, :2] + d[q, 2:4] * .25, d[q, :2] + d[q, 2:4] * l_[:, None]], 1))
    tous, pieds_ = np.arange(len(d)), shapely.points(d[:, :2])
    j, a = parts.query(rayon(tous, loin), predicate="intersects")
    rue = np.full(len(d), 99.)
    np.minimum.at(rue, j, shapely.distance(pieds_[j], shapely.intersection(rayon(tous, loin)[j], parts.geometries[a])))
    k = np.flatnonzero(rue < loin)
    r = rayon(k, rue[k])
    libre = np.ones(len(k), bool)
    libre[plein.query(r, predicate="intersects")[0]] = False
    k, r = k[libre], r[libre]
    limites_ = shapely.STRtree(np.array([l for _, l in lignes], object))
    j, a = limites_.query(r, predicate="intersects")
    libres = bouts_libres([l for genre, l in lignes if genre != "HAIE"])
    entrees = [q for q, seul in zip(np.concatenate([shapely.get_coordinates(l)[[0, -1]] for genre, l in lignes if genre != "HAIE"]), libres.ravel()) if seul]
    entrees, faits = cKDTree(entrees), []
    ordre = np.lexsort((np.arange(len(j)), ~d[k[j], 5].astype(bool)))                                        # les boutiques d'abord
    for w in ordre:
        i, q = a[w], k[j[w]]
        genre, l = lignes[i]
        boutique, large = bool(d[q, 5]), float(min(d[q, 4], 2.6) if d[q, 5] else 1.15)
        x = shapely.get_coordinates(shapely.intersection(r[j[w]], l))
        x = x[np.argmin(np.hypot(*(x - d[q, :2]).T))]
        devant = np.hypot(*(x - d[q, :2]))
        s = l.project(shapely.Point(x))
        if genre == "MUR_SOUTENEMENT" or any(u - .3 < s < v + .3 for u, v, _ in coupes[i]):                 # un passage est déjà là
            continue
        ecart = min(6 + devant, 20.) if boutique else 10.
        if entrees.query(x)[0] < 3.5 or (faits and np.hypot(*(np.array(faits) - x).T).min() < ecart):                     # une entrée est tout près
            continue
        z = sol(np.array([x + d[q, 2:4] * .6, x - d[q, 2:4] * .6]))
        if not np.isfinite(z).all() or abs(z[0] - z[1]) > .45:                                              # une marche : il faudrait un escalier
            continue
        coupes[i].append((max(s - large / 2, 0), min(s + large / 2, l.length), "porte"))
        faits.append(x)
        n["passages_devant_une_boutique" if boutique else "passages_devant_une_porte"] += 1
    r, longe = [], shapely.STRtree(longe)
    for (genre, l), c in zip(lignes, coupes):
        morceaux = [m for m, _, _ in garder(l, [(u, v) for u, v, _ in c])] if c else [l]
        if genre != "HAIE":
            for i, m in enumerate(morceaux):                 # le retour vers la façade : un bout qui touchait un tronçon ôté, de la même ligne ou d'une autre
                q = shapely.get_coordinates(m)
                for b in (0, -1):
                    x = shapely.Point(q[b])
                    w = plein.query_nearest(x, max_distance=.8) if len(longe.query(x, predicate="dwithin", distance=.15)) else ()
                    if len(w):
                        y = shapely.get_coordinates(shapely.shortest_line(x, bords[w[0]]))[1]
                        if .06 < np.hypot(*(y - q[b])) < .8:
                            q = np.concatenate([[y], q] if b == 0 else [q, [y]])
                            n["retours_vers_une_facade"] += 1
                morceaux[i] = shapely.LineString(q)
        r.append((genre, l, morceaux, [(u, v) for u, v, _ in c]))
    pres = lambda l_: round(float(shapely.length(shapely.intersection(l_[(k := plein.query(l_, predicate="dwithin", distance=.6))[0]], shapely.buffer(bati[k[1]], .6))).sum()) / 1000, 1)
    dur = ("MUR", "CLOTURE")
    n["km_a_moins_de_60_cm_d_un_batiment"] = {"bd_carto": pres(np.array([l for g_, l in lignes if g_ in dur], object)), "dessines": pres(np.array([m for g_, _, ms, _ in r for m in ms if g_ in dur], object))}
    n["km_colles_a_un_batiment_non_dessines"] = round(float(n["km_colles_a_un_batiment_non_dessines"]), 1)
    return r, n


def emballer(formes):
    """Une liste de contours en un seul bloc d'octets : numpy n'écrit pas les listes d'objets."""
    return np.frombuffer(shapely.to_wkb(shapely.geometrycollections(np.array(formes, object))), "u1")


def deballer(octets):
    return shapely.get_parts(shapely.from_wkb(octets.tobytes()))


def lire_traces(genres=("MUR", "CLOTURE", "HAIE", "MUR_SOUTENEMENT")):
    """Les limites telles que dessinées : pour 92b_poser_rue.py et 94a_abords.py."""
    d = np.load(PRODUITS / "unreal" / "limites.npz")
    return deballer(d["lignes"])[np.isin(d["genres"], genres)]


def bouts_libres(lignes):
    """Pour chaque ligne, ses deux bouts : vrai si aucune autre limite n'y touche et s'il n'est pas collé à un bâtiment."""
    c = np.array([shapely.get_coordinates(l)[[0, -1], :2] for l in lignes]).reshape(-1, 2)
    points, arbre = shapely.points(c), shapely.STRtree(lignes)
    i, j = arbre.query(points, predicate="dwithin", distance=.35)
    pris = np.zeros(len(c), bool)
    pris[i[j != i // 2]] = True
    i, j = ((R.CARRE_Y0 + R.CARRE - c[:, 1]) / S.PAS).astype(int), ((c[:, 0] - R.CARRE_X0) / S.PAS).astype(int)
    return ~(pris | ndi.binary_dilation(np.asarray(S.lire("bati")) > 0)[i, j]).reshape(-1, 2)


def pieds(sol, q, demi, n=5):
    """Le sol le plus bas sous chaque panneau, lu en n points, et le plus haut de ses deux bouts. q : milieux ; demi : du milieu vers un bout."""
    z = np.stack([sol(q + demi * k) for k in np.linspace(-1, 1, n)])
    return z.min(0), z[[0, -1]].max(0)


def limites(tas, sol):
    modeles()
    image()
    for k, nom in enumerate("abc"):
        ecrire_glb(PRODUITS / "modeles" / "clotures" / f"rocher_{nom}.glb", [R.roche(k)])
    laser = np.nan_to_num(np.array(S.lire("hauteur")))
    laser = ndi.maximum_filter(np.where(laser < 3, laser, 0), 3)
    modele = list(CLOTURES)
    noms = [f"clotures/SM_{n}" for n in modele] + ["Arbres/SM_haie_rouge", "Arbres/SM_haie_rose", "Arbres/SM_haie_verte", "clotures/SM_rocher_a", "clotures/SM_rocher_b", "clotures/SM_rocher_c"]
    HAIE0, ROCHE0 = len(modele), len(modele) + 3
    table, km, mesure, poids = [], {}, {}, np.array([p for _, p in MURS], "f8")
    lignes, ouvert = traces(sol)
    bord = shapely.boundary(shapely.from_wkb((S.SORTIE / "chaussee.wkb").read_bytes()))
    shapely.prepare(bord)
    dessine = [(genre, m) for genre, _, morceaux, _ in lignes for m in morceaux]
    libres = iter(bouts_libres([m for genre, m in dessine if genre != "HAIE"]))
    bouts, sortes, jours = [], {}, []
    for genre, l, morceaux, coupes in lignes:                # un tirage propre à chaque ligne, d'après ses deux bouts : ses morceaux se ressemblent, et une ligne changée ailleurs n'y touche pas
        lieu = np.round(shapely.get_coordinates(l)[[0, -1], :2] - (R.CARRE_X0, R.CARRE_Y0)).clip(0).astype(int).ravel()
        rng, al = (np.random.default_rng([k, *lieu]) for k in (78, 7802))
        libre = [next(libres) for _ in morceaux] if genre != "HAIE" else []
        km[genre] = km.get(genre, 0) + l.length / 1000
        alea = al.uniform()
        if genre == "MUR_SOUTENEMENT":
            sorte = int(al.choice([BANCHE, PIERRE, PARPAING], p=[.42, .40, .18]))
            for m in morceaux:
                for p in R.couper(R.points(m, 1.)):
                    soutenement(tas, sol, p, sorte, alea)
            continue
        h, vu = hauteurs(R.points(l, .5), laser, genre)
        mesure[genre] = mesure.get(genre, 0) + vu * l.length / 1000
        rvb = MURS[rng.choice(len(MURS), p=poids / poids.sum())][0]
        if genre == "HAIE":
            p = R.points(l, .95)
            k = np.where(rng.uniform(size=len(p)) < .12, rng.integers(3, 5, len(p)), 5)          # surtout des haies taillées, quelques pieds fleuris
            if rng.uniform() < .16:
                k[:] = rng.integers(3, 5)
            z = sol(p) - .05
            serre = np.where(shapely.dwithin(bord, shapely.points(p), 1.2), .6, 1.)          # au bord de la rue, une haie est taillée à l'aplomb : le trottoir reste libre
            plants = [(HAIE0 + m - 3, *q, a, rng.uniform(0, 360), s_ * rng.uniform(.75, 1.), h / {3: 1.6, 4: 2.3, 5: 1.7}[m] * rng.uniform(.9, 1.1), rng.uniform()) for m, q, a, s_ in zip(k, p, z, serre)]
            s = np.linspace(0, l.length, len(p))
            table += [x for x, v in zip(plants, s) if not any(a - .45 < v < b + .45 for a, b in coupes)]
            continue
        sorte = int(al.choice([ENDUIT, PARPAING, PIERRE], p=[.68, .13, .19]))
        rvb = rvb if sorte == ENDUIT else BRUT[sorte]
        contours = [shapely.get_coordinates(m) for m in morceaux]
        vers_dedans = [np.array([c[1] - c[0], c[-2] - c[-1]]) / np.hypot(*np.array([c[1] - c[0], c[-2] - c[-1]]).T)[:, None] for c in contours]       # du bout vers l'intérieur
        compter = lambda quoi: sortes.__setitem__(quoi, sortes.get(quoi, 0) + l.length / 1000)
        construction = ("enduit", "parpaing", "pierre")[sorte]
        if genre == "MUR":
            compter(f"mur {construction}")
            chape = int(al.choice([0, 1, 2], p={ENDUIT: [.30, .45, .25], PARPAING: [.75, .25, 0], PIERRE: [.15, .60, .25]}[sorte]))
            rampant = sorte == PIERRE or sorte == ENDUIT and al.random() < .5
            pilastres = int(al.choice([0, 3, 4], p=[.62, .14, .24])) if sorte == ENDUIT and h > 1.1 else 0
            for m, c, sens, seul in zip(morceaux, contours, vers_dedans, libre):
                hauts = [mur(tas, sol, p, h, rvb, sorte, alea, chape, 2, rampant, pilastres) for p in R.couper(R.points(m, 1.5))]
                for b, z in ((0, hauts[0][0]), (1, hauts[-1][1])):
                    if seul[b]:
                        bouts.append((*c[-b], *sens[b], 0, h, z, 0., -1, -1., *rvb, sorte, alea))
            continue
        m = int(rng.choice(3, p=[.5, .32, .18]))
        pied = .0 if m == 2 else float(rng.choice([0, .4, .6], p=[.4, .35, .25]))      # soubassement maçonné
        pied = min(pied, h - .7)
        pied = pied if pied > .2 else 0
        couleur = rng.uniform()
        basse = h - pied < 1.2
        m = {0: (["grillage_bas", "soude_bas"], [.62, .38]) if basse else (["grillage", "grillage_fil", "soude", "voile"], [.36, .24, .24, .16]),
             1: (["barreaux", "barreaux_bas"], [.25, .75] if basse else [.6, .4]), 2: (["tole"], [1.])}[m]
        m = modele.index(al.choice(m[0], p=m[1]))
        compter(f"clôture {modele[m]}")
        if pied:
            compter(f"soubassement {construction}")
        for a, b in (x for c in contours for x in zip(c[:-1], c[1:])):             # panneaux droits entre deux sommets
            L = np.hypot(*(b - a))
            if L < .3:
                continue
            n = max(1, round(L / PANNEAU))
            q = a + (b - a) * ((np.arange(n) + .5) / n)[:, None]
            if pied:                                # un palier par panneau : le grillage s'y pose sans jour
                for p in R.couper(a + (b - a) * (np.arange(n + 1) / n)[:, None]):
                    mur(tas, sol, p, pied, rvb, sorte, alea, 0, 1)
            demi, large = (b - a) / n / 2, np.full(n, L / n)
            bas, haut = pieds(sol, q, demi)
            if not pied:                            # à même le sol : calé sur son bout le plus bas, et plus haut d'autant. Coupé en deux là où il y a plus de 50 cm d'écart
                raide = np.repeat(haut - bas > .5, 1 + (haut - bas > .5))
                decale = np.concatenate([(-.5, .5) if r else (0.,) for r in haut - bas > .5])
                q, demi = np.repeat(q, 1 + (haut - bas > .5), 0) + decale[:, None] * demi, np.where(raide[:, None], demi / 2, demi)
                large = np.where(raide, L / n / 2, L / n)
                bas, haut = pieds(sol, q, demi)
                jours.append(bas - .03 - pieds(sol, q, demi, 21)[0])
            z, plus = (haut + pied, 0 * haut) if pied else (bas, haut - bas)
            lacet = -np.degrees(np.arctan2(b[1] - a[1], b[0] - a[0]))
            table += [(m, *x, y - .03, lacet, l_ / PANNEAU, h - pied + e, couleur) for x, y, l_, e in zip(q, z, large, plus)]
        for c, sens, seul in zip(contours, vers_dedans, libre):
            for b in (0, 1):
                if seul[b]:
                    bouts.append((*c[-b], *sens[b], 1, h, np.nan, pied, m, couleur, *rvb, sorte, alea))
    b = np.array(bouts, "f8")
    z = sol(b[:, :2] + b[:, 2:4] * .15)
    b[:, 6] = np.where(np.isfinite(b[:, 6]), b[:, 6], z + b[:, 5])
    b = b[np.isfinite(b).all(1)]
    # Un pilier au bout libre de chaque mur, et de chaque soubassement qui porte une clôture
    k = (b[:, 4] == 0) | (b[:, 7] > 0)
    q, s = b[k], b[k, 13].astype(int)
    cote = np.array([EPAIS[x] for x in s]) + .10
    p, zs = q[:, :2] + q[:, 2:4] * (cote / 2 - .03)[:, None], sol(q[:, :2])
    c = np.array([teinte(x[10:13], x[13], x[14]) for x in q])
    for x in np.unique(np.floor((p - (R.CARRE_X0, R.CARRE_Y0)) / R.TUILE) @ [1000, 1]):
        w = np.floor((p - (R.CARRE_X0, R.CARRE_Y0)) / R.TUILE) @ [1000, 1] == x
        piliers(tas, p[w], q[w, 2:4], cote[w], zs[w] - .3, np.maximum(q[w, 6], zs[w] + .5) + .07, zs[w], c[w])
    np.savez(PRODUITS / "unreal" / "limites.npz", bouts=b, modeles=modele, lignes=emballer([m for _, m in dessine]), genres=np.array([x for x, _ in dessine]),
             colonnes=["est", "nord", "vers_est", "vers_nord", "cloture", "hauteur", "sommet", "soubassement", "modele", "teinte", "r", "v", "b", "sorte", "alea"])
    rng = np.random.default_rng(78)
    rochers = R.rochers(sol, rng)
    k = len(rochers)
    taille = rng.uniform(.8, 1.7, k)
    a = np.concatenate([np.array(table, "f8"), np.c_[rng.integers(6, 9, k) - 6 + ROCHE0, rochers[:, :2], rochers[:, 2] + .12 * taille, rng.uniform(0, 360, k), taille, taille * rng.uniform(.75, 1.1, k),
                                                     rng.uniform(size=k)]])
    t = np.zeros(len(a), P.T_INSTANCE)
    t["modele"] = a[:, 0]
    t["x"], t["y"], t["z"] = 100 * (a[:, 1] - ORIGINE[0]), 100 * (ORIGINE[1] - a[:, 2]), 100 * a[:, 3]
    for i, c in enumerate(("lacet", "large", "haut", "teinte"), 4):
        t[c] = a[:, i]
    assert np.isfinite(a).all(), "objet hors du relief"
    P.ecrire_instances("limites", [(n, 900. if n.startswith("clotures") else 0.) for n in noms], t)
    j = np.concatenate(jours)                               # le jour sous un panneau : avant, calé sur son bout haut, 8 093 dépassaient 15 cm et 1 170 dépassaient 60 cm
    compte = lambda x: {"plus_de_15_cm": int((x > .15).sum()), "plus_de_60_cm": int((x > .60).sum())}
    return {**ouvert, "panneaux_a_meme_le_sol": len(j), "jour_dessous": compte(j), "km": {k: round(v, 1) for k, v in km.items()}, "km_hauteur_laser": {k: round(v, 1) for k, v in mesure.items()}, "km_par_construction": {k: round(v, 1) for k, v in sorted(sortes.items())},
            "bouts_libres": len(b), "piliers_aux_bouts": int(len(q)), "objets": len(t), "blocs_d_enrochement": k}


if __name__ == "__main__":
    for f in sys.argv[1:]:
        globals()[f]()
