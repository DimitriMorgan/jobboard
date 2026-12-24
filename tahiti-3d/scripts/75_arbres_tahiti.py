"""Fabrique les arbres de Papeete en géométrie pleine, à instancier en masse sous Nanite.

Usage : python scripts/75_arbres_tahiti.py [produire] [controler] [planche] [nom de modèle...]
Sans argument : tout. Aucune texture à trous : chaque feuille est une forme opaque de 2 à 6 triangles.
Deux matières par arbre, `Feuillage` et `Ecorce` ; couleurs de sommets (RGBA 8 bits linéaire) :
R teinte propre à la feuille, V occultation (0 au coeur), B nature (0 verte, 85 rousse ou sèche,
168 fleur, 255 fruit), A souplesse au vent. UV : position dans la feuille ; en mètres sur l'écorce.

Les proportions des espèces (port, taille, forme des feuilles) sont écrites DE MÉMOIRE de la botanique
courante, pas mesurées : à corriger sur photos de Papeete.
"""
import importlib
import json
import sys
from concurrent.futures import ProcessPoolExecutor

import numpy as np
from PIL import Image, ImageDraw, ImageFont

from commun import DONNEES, PRODUITS
from maillage import ecrire_glb

m74 = importlib.import_module("74_modeles")   # palme, tube, noix et lecture des accesseurs du cocotier
unite = m74.unite
numba = m74.numba

SORTIE = PRODUITS / "modeles" / "tahiti"
PLANCHE = DONNEES.parent / "tmp" / "modeles" / "tahiti.png"
LICENCE = "fabriqué pour le projet"
NATURE = {"verte": 0, "seche": 85, "fleur": 168, "fruit": 255}


def c(feuille, ecorce, seche=(.19, .11, .035), fleur=(.6, .6, .5), fruit=(.14, .16, .03)):
    """Réflectances linéaires d'une espèce."""
    return {"feuille": feuille, "seche": seche, "fleur": fleur, "fruit": fruit, "ecorce": ecorce}


COULEURS = {"manguier": c((.030, .062, .017), (.085, .065, .048)),
            "uru": c((.042, .100, .022), (.16, .14, .11), fruit=(.17, .22, .035)),
            "badamier": c((.052, .108, .024), (.12, .095, .07), seche=(.24, .055, .012)),
            "marumaru": c((.048, .090, .027), (.095, .072, .052)),
            "flamboyant": c((.055, .112, .024), (.17, .14, .105), fleur=(.50, .030, .006)),
            "bananier": c((.060, .120, .030), (.085, .095, .030), seche=(.17, .11, .045), fruit=(.16, .22, .03)),
            "foret": c((.032, .068, .019), (.11, .09, .07)),
            "fourre": c((.036, .080, .020), (.10, .08, .055)),
            "haie_fleurie": c((.036, .078, .021), (.09, .07, .05), fleur=(.52, .012, .022)),
            "cocotier": c((.048, .086, .022), (.125, .105, .084), seche=(.19, .12, .048), fruit=(.17, .17, .03))}

# Contour et pli des feuilles : x en travers (-.5 à .5), y relevé (part de la largeur), z de la base à la pointe
FEUILLES = {
    "lame": ([[0, 0, 0], [-.5, .14, .5], [0, -.04, 1], [.5, .14, .5]], [(0, 2, 1), (0, 3, 2)]),
    "ovale": ([[0, 0, 0], [-.5, .14, .46], [.5, .14, .46], [0, 0, .5], [0, -.06, 1]], [(0, 3, 1), (1, 3, 4), (0, 2, 3), (3, 2, 4)]),
    "longue": ([[0, 0, 0], [-.5, .2, .42], [.5, .2, .42], [0, 0, .52], [0, -.5, 1]], [(0, 3, 1), (1, 3, 4), (0, 2, 3), (3, 2, 4)]),
    "obovale": ([[0, 0, 0], [-.5, .14, .68], [.5, .14, .68], [0, 0, .6], [0, 0, 1]], [(0, 3, 1), (1, 3, 4), (0, 2, 3), (3, 2, 4)]),
    "lobee": ([[0, 0, 0], [-.5, .1, .36], [-.05, .02, .57], [-.43, .12, .80], [0, -.05, 1], [.5, .1, .36], [.05, .02, .57],
               [.43, .12, .80]], [(0, 2, 1), (2, 4, 3), (0, 4, 2), (0, 5, 6), (6, 7, 4), (0, 6, 4)]),
    "fleur": ([[0, 0, .5]] + [[.5 * np.sin(a), .28, .5 + .5 * np.cos(a)] for a in np.arange(5) * 2 * np.pi / 5],
              [(0, 1 + i, 1 + (i + 1) % 5) for i in range(5)]),
}


class Arbre:
    """Accumule le bois et le feuillage, puis calcule normales et couleurs."""

    def __init__(self, graine):
        self.al = np.random.default_rng(graine)
        self.bois = m74.Maillage()
        self.vent = []                     # souplesse des sommets de l'écorce
        self.lames = []                    # (P, uv, I, numéro de feuille par sommet, nature, vent)
        self.n_feuilles = 0

    # ---- bois
    def branche(self, C, r, cotes=None, r_tronc=None):
        cotes = cotes or (12 if r[0] > .2 else 7 if r[0] > .09 else 5 if r[0] > .035 else 3)
        m74.tube(self.bois, C, r, cotes, u_tours=2 * np.pi * r[0], v_pas=1.)
        w = np.clip(1 - r / (r_tronc or max(r[0], .2)), 0, 1) ** 3 * .75
        self.vent.append(np.repeat(w, cotes + 1))

    def arc(self, a, b, ra, rb, monte=.7, n=6, **k):
        """Branche courbe : elle monte d'abord, puis s'étale."""
        ctrl = a + (b - a) * [.32, monte, .32] + self.al.normal(0, .06, 3) * np.linalg.norm(b - a)
        t = np.linspace(0, 1, n)[:, None]
        C = (1 - t) ** 2 * a + 2 * t * (1 - t) * ctrl + t ** 2 * b
        self.branche(C, np.linspace(ra, rb, n), **k)
        return C

    def rameaux(self, a, b, r):
        """Brins à trois pans, en bloc : a et b (n x 3)."""
        n = len(a)
        d = unite(b - a)
        x = unite(np.cross(d, [0.31, .9, .29]))
        y = np.cross(d, x)
        ang = np.arange(3) * 2 * np.pi / 3
        anneau = np.cos(ang)[None, :, None] * x[:, None] + np.sin(ang)[None, :, None] * y[:, None]
        P = np.concatenate([a[:, None] + anneau * r, b[:, None] + anneau * r * .45], 1).reshape(-1, 3)
        uv = np.tile(np.c_[np.r_[ang, ang] * r, np.r_[[0, 0, 0], [1, 1, 1]]], (n, 1))
        uv[:, 1] *= np.repeat(np.linalg.norm(b - a, axis=1), 6)
        t = np.array([(0, 1, 4), (0, 4, 3), (1, 2, 5), (1, 5, 4), (2, 0, 3), (2, 3, 5)])
        self.bois.ajouter(P, uv, (t[None] + 6 * np.arange(n)[:, None, None]).reshape(-1, 3))
        self.vent.append(np.tile([.4, .4, .4, .6, .6, .6], n))

    def charpente(self, depart, points, r_tronc, r_bout, monte, k=(4, 3, 3, 2)):
        """Relie chaque touffe au tronc : les touffes voisines partagent une branche, dont la section suit leur nombre."""
        total = len(points)

        def rayon(n):
            return max(r_bout, r_tronc * (n / total) ** .46)

        def croitre(p, pts, niveau, r):
            if len(pts) <= 2:
                for q in pts:
                    self.arc(p, q, min(r, rayon(1) * 1.3), r_bout * .6, monte if niveau < 2 else .6, n=4, r_tronc=r_tronc)
                return
            kk = min(k[min(niveau, len(k) - 1)], len(pts))
            d = unite(pts - p)
            centres = d[[0]]
            for _ in range(kk - 1):                                    # graines éloignées les unes des autres
                centres = np.r_[centres, d[[np.argmin((d @ centres.T).max(1))]]]
            for _ in range(8):
                lab = np.argmax(d @ centres.T, axis=1)
                centres = unite(np.array([d[lab == i].mean(0) if (lab == i).any() else centres[i] for i in range(kk)]))
            for i in range(kk):
                g = pts[lab == i]
                if not len(g):
                    continue
                if len(g) <= 2:
                    croitre(p, g, niveau + 1, rayon(len(g)))
                    continue
                q = p + (g.mean(0) - p) * (.52 if niveau == 0 else .45)
                r1 = min(r * .9, rayon(len(g)))
                self.arc(p, q, r1, r1 * .72, monte if niveau < 2 else .6, n=7 if niveau < 2 else 4, r_tronc=r_tronc)
                croitre(q, g, niveau + 1, r1 * .72)

        croitre(depart, points, 0, r_tronc)

    # ---- feuilles
    def feuilles(self, forme, base, avant, haut, long, large, nature="verte"):
        """n feuilles d'un coup : base, direction de la pointe, côté vers lequel la face regarde."""
        n = len(base)
        if not n:
            return
        V, T = FEUILLES[forme]
        V, T = np.array(V, "f8"), np.array(T)
        k = len(V)
        avant = unite(avant)
        cote = unite(np.cross(avant, haut))
        dessus = np.cross(cote, avant)
        long, large = np.broadcast_to(long, n)[:, None, None], np.broadcast_to(large, n)[:, None, None]
        P = (base[:, None] + cote[:, None] * V[None, :, 0:1] * large + dessus[:, None] * V[None, :, 1:2] * large
             + avant[:, None] * V[None, :, 2:3] * long)
        I = (T[None] + k * np.arange(n)[:, None, None]).reshape(-1, 3)
        uv = np.tile(np.c_[V[:, 0] + .5, V[:, 2]], (n, 1))
        self.ajouter_lames(P.reshape(-1, 3), uv, I, np.repeat(np.arange(n), k), nature, np.tile(.65 + .35 * V[:, 2], n))

    def ajouter_lames(self, P, uv, I, feuille, nature, vent, teinte=-1.):
        self.lames.append((P, uv, I, feuille + self.n_feuilles, np.full(len(P), NATURE[nature]), vent, np.full(len(P), teinte)))
        self.n_feuilles += int(feuille.max()) + 1

    def touffes(self, forme, centres, par_touffe, long, large, rayon, *, brins=5, tombe=.2, face=.8, nature="verte", part=None):
        """Autour de chaque centre : des brins ligneux, et les feuilles insérées le long de ces brins.
        `part` : (nature, proportion) des feuilles d'une autre couleur."""
        al, n = self.al, len(centres)
        d = unite(al.normal(0, 1, (n, brins, 3)) + [0, .35, 0])
        bouts = centres[:, None] + d * rayon * al.uniform(.6, 1.15, (n, brins, 1))
        a = np.repeat(centres, brins, axis=0)
        b = bouts.reshape(-1, 3)
        self.rameaux(a, b, .011 + rayon * .006)
        total = n * par_touffe
        i = al.integers(0, len(b), total)
        t = al.uniform(.25, 1., total)[:, None]
        base = a[i] + (b[i] - a[i]) * t
        axe = unite(b[i] - a[i])
        travers = unite(np.cross(axe, al.normal(0, 1, (total, 3))))
        avant = unite(travers + axe * al.uniform(0, .9, (total, 1)) - [0, 1, 0] * np.full((total, 1), tombe))
        haut = unite(al.normal(0, 1 - face + .05, (total, 3)) + [0, 1, 0])
        taille = al.uniform(.75, 1.15, total)
        nat = np.full(total, nature, dtype=object)
        if part:
            nat[al.random(total) < part[1]] = part[0]
        for v in np.unique(nat.astype(str)):
            s = nat == v
            self.feuilles(forme, base[s], avant[s], haut[s], long * taille[s], large * taille[s], v)

    def boules(self, centres, rayons):
        """Fruits (et noix) : icosaèdres subdivisés du cocotier, rangés dans le feuillage."""
        for p in centres:
            m = m74.Maillage()
            m74.noix(m, p, np.array(rayons), self.al)
            P, uv, I = m.P[0], m.uv[0], m.I[0]
            self.ajouter_lames(P, uv, I, np.zeros(len(P), int), "fruit", np.full(len(P), .35))


def terminer(a, centre, axes):
    """Deux parties prêtes pour le GLB. Normales des feuilles : 40 % la face, 60 % le volume de la couronne."""
    al = a.al
    decal = np.cumsum([0] + [len(x[0]) for x in a.lames[:-1]])
    P = np.concatenate([x[0] for x in a.lames])
    uv = np.concatenate([x[1] for x in a.lames])
    I = np.concatenate([x[2] + d for x, d in zip(a.lames, decal)])
    fid = np.concatenate([x[3] for x in a.lames])
    nature = np.concatenate([x[4] for x in a.lames])
    vent = np.concatenate([x[5] for x in a.lames])
    imposee = np.concatenate([x[6] for x in a.lames])
    nf = a.n_feuilles
    faces = np.cross(P[I[:, 1]] - P[I[:, 0]], P[I[:, 2]] - P[I[:, 0]])
    milieu = np.zeros((nf, 3))
    np.add.at(milieu, fid, P)
    milieu /= np.maximum(np.bincount(fid, minlength=nf), 1)[:, None]
    volume = unite((milieu - centre) / np.square(axes))
    somme = np.zeros((nf, 3))
    np.add.at(somme, fid[I[:, 0]], faces)
    retourne = (somme * volume).sum(1) < 0
    # le sens des triangles suit le volume : la face avant regarde vers l'extérieur
    I = np.where(retourne[fid[I[:, 0]]][:, None], I[:, ::-1], I)
    faces = np.cross(P[I[:, 1]] - P[I[:, 0]], P[I[:, 2]] - P[I[:, 0]])
    Nf = np.zeros_like(P)
    for k in range(3):
        np.add.at(Nf, I[:, k], faces)
    # les fruits sont des volumes : leur normale reste la leur
    melange = np.where(nature == NATURE["fruit"], 0., .6)[:, None]
    if (nature == NATURE["fruit"]).any():
        s = nature[I[:, 0]] == NATURE["fruit"]
        dehors = unite(P - milieu[fid])
        inverse = (dehors[I[:, 0]] * faces).sum(1) < 0
        I[s & inverse] = I[s & inverse][:, ::-1]
        f = nature == NATURE["fruit"]
        Nf[f] = dehors[f]
    N = unite(unite(Nf) * (1 - melange) + volume[fid] * melange)

    # occultation : surface de feuillage traversée vers le ciel ou vers les côtés, la plus faible des sorties
    aire = np.zeros(nf)
    np.add.at(aire, fid[I[:, 0]], np.linalg.norm(faces, axis=1) / 2)
    pas = max(.3, np.ptp(milieu, axis=0).max() / 24)
    v = ((milieu - milieu.min(0)) / pas).astype(int)
    grille = np.zeros(v.max(0) + 1)
    np.add.at(grille, tuple(v.T), aire / pas ** 2)
    sorties = []
    for axe, sens, k in ((1, -1, .55), (0, -1, .7), (0, 1, .7), (2, -1, .7), (2, 1, .7)):
        g = np.flip(grille, axe) if sens < 0 else grille
        cumul = np.cumsum(g, axis=axe) - g / 2
        cumul = np.flip(cumul, axe) if sens < 0 else cumul
        sorties.append(np.exp(-k * cumul[tuple(v.T)]))
    occ = np.clip(np.max(sorties, axis=0) * 1.25, 0, 1)

    teinte = al.random(nf)
    C = np.c_[np.where(imposee < 0, teinte[fid], imposee) * 255, occ[fid] * 255, nature, vent * 255].round().astype("u1")
    feuillage = {"nom": "Feuillage", "sommets": P, "triangles": I, "uv": uv, "normales": N, "couleurs": C}

    bois = a.bois.partie("Ecorce", "écorce")
    Pb = bois["P"].astype("f8")
    dist = np.sqrt((((Pb - centre) / axes) ** 2).sum(1))
    Cb = np.c_[np.full(len(Pb), 128), np.clip(.25 + .75 * dist, .25, 1) * 255, np.zeros(len(Pb)), np.concatenate(a.vent) * 255]
    ecorce = {"nom": "Ecorce", "sommets": Pb, "triangles": bois["I"], "uv": bois["uv"], "normales": bois["N"],
              "couleurs": Cb.round().astype("u1")}
    return [feuillage, ecorce]


# ---------------------------------------------------------------- semis des touffes
def espacer(al, candidats, n):
    """n points bien répartis parmi les candidats (toujours le plus loin des déjà pris)."""
    pris = [int(al.integers(len(candidats)))]
    d = np.linalg.norm(candidats - candidats[pris[0]], axis=1)
    for _ in range(n - 1):
        pris.append(int(d.argmax()))
        d = np.minimum(d, np.linalg.norm(candidats - candidats[pris[-1]], axis=1))
    p = candidats[pris]
    p[:, [0, 2]] -= p[:, [0, 2]].mean(0)           # couronne centrée sur le tronc
    return p


def dome(al, n, centre, rx, haut, bas, creux=.2, bosses=.12):
    """Touffes dans un ellipsoïde dissymétrique, surtout près de la surface, au contour bosselé."""
    d = unite(al.normal(0, 1, (n * 5, 3)))
    r = np.clip(1 - np.abs(al.normal(0, creux, n * 5)), .3, 1)
    lobes = unite(al.normal(0, 1, (14, 3)))
    r *= 1 + bosses * (2 * np.exp(-5 * (1 - (d @ lobes.T).max(1))) - 1.2)
    p = d * r[:, None] * np.stack([np.full(n * 5, rx), np.where(d[:, 1] > 0, haut, bas), np.full(n * 5, rx)], 1)
    return espacer(al, p + centre, n)


def ombrelle(al, n, rayon, sommet, fleche, epaisseur):
    """Touffes en parasol : large, plat dessus, mince."""
    a = al.uniform(0, 2 * np.pi, n * 5)
    r = np.sqrt(al.random(n * 5))
    ondule = 1 + .09 * np.sin(5 * a + al.uniform(0, 6)) + .06 * np.sin(9 * a + al.uniform(0, 6))
    x = r * ondule * rayon
    bord = 1 - np.clip((r - .75) * 3, 0, .6)       # le parasol s'amincit au bord
    y = sommet - fleche * r ** 2.4 - np.abs(al.normal(0, epaisseur * .55, n * 5)).clip(0, epaisseur * 1.4) * bord
    y += .5 * np.sin(3 * a + 5 * r)
    return espacer(al, np.stack([x * np.cos(a), y, x * np.sin(a)], 1), n)


# ---------------------------------------------------------------- les espèces
def tronc(a, hauteur, r, penche=.03, pied=1.7):
    """Tronc court jusqu'à la fourche, évasé au pied."""
    n = 9
    s = np.linspace(0, 1, n)
    d = a.al.normal(0, penche * hauteur, 2)
    C = np.stack([d[0] * np.sin(s * np.pi), s * hauteur, d[1] * np.sin(s * np.pi)], 1)
    a.branche(C, r * (1 + (pied - 1) * np.exp(-s * hauteur / (2.2 * r))) * (1 - .12 * s), cotes=14, r_tronc=r)
    return C[-1]


def manguier(a, H, R, n):
    al = a.al
    fourche = tronc(a, H * .17, .030 * H, pied=1.5)
    centre = np.array([0, H * .46, 0])
    p = dome(al, int(n * .72), centre, R * .86, H * .48, H * .31, creux=.18, bosses=.16)
    # des masses débordantes : le dôme d'un manguier n'est pas une boule lisse
    masses = []
    for k in range(8):
        az = k * 2 * np.pi / 8 + al.uniform(-.35, .35)
        q = centre + [np.cos(az) * R * .74, H * al.uniform(-.24, .27), np.sin(az) * R * .74]
        masses.append(dome(al, int(n * .035), np.zeros(3), R * .34, R * .27, R * .24, creux=.25) + q)
    p = np.concatenate([p, *masses])
    a.charpente(fourche, p[::2], .026 * H, .022, .72)
    a.charpente(fourche, p[1::2], .022 * H, .020, .62)
    a.touffes("longue", p, 82, .40, .115, .55, brins=5, tombe=.55, face=.45)
    return centre, (R, H * .45, R)


def uru(a, H, R, n):
    fourche = tronc(a, H * .27, .025 * H, pied=1.35)
    centre = np.array([0, H * .63, 0])
    p = dome(a.al, n, centre, R * .9, H * .33, H * .27, creux=.3, bosses=.3)
    a.charpente(fourche, p, .030 * H, .028, .7, k=(4, 3, 2))
    a.touffes("lobee", p, 122, .52, .45, .30, brins=6, tombe=.3, face=.55)
    dehors = unite(p - centre)
    a.boules((p + dehors * .45)[a.al.permutation(n)[:40]] - [0, .3, 0], (.13, .15, .13))
    return centre, (R, H * .33, R)


def badamier(a, H, R, etages):
    al = a.al
    s = np.linspace(0, 1, 14)
    C = np.stack([0 * s, s * H * .93, 0 * s], 1)
    a.branche(C, .024 * H * (1 - .8 * s) + .03 + .15 * np.exp(-s * H / .5), cotes=12, r_tronc=.024 * H)
    touffes = []
    for e in range(etages):
        f = e / (etages - 1)                       # 0 : étage du bas
        y = H * (.27 + .66 * f)
        portee = R * (1 - .55 * f ** 1.6) * al.uniform(.9, 1.05)
        nb = 7 if f < .75 else 5
        for b in range(nb):
            az = b * 2 * np.pi / nb + e * 1.3 + al.uniform(-.2, .2)
            d = np.array([np.cos(az), 0, np.sin(az)])
            lat = np.array([-d[2], 0, d[0]])
            depart = np.array([0, y - .25 + al.uniform(-.22, .22), 0])
            L = portee * al.uniform(.68, 1.12)
            branche = a.arc(depart, depart + d * L + [0, al.uniform(.15, .85), 0], .010 * H * (1 - .45 * f) + .02, .018, monte=.25, n=9,
                            r_tronc=.024 * H)
            for t in np.arange(.22, 1.01, max(.11, .62 / L)):
                q = np.array([np.interp(t, np.linspace(0, 1, 9), branche[:, j]) for j in range(3)])
                for cote in (-1, 0, 1):
                    if cote and t > .95:
                        continue
                    w = cote * min(t, 1.15 - t) * L * .42
                    bout = q + lat * w + d * abs(w) * .5 + [0, al.uniform(.08, .28), 0]
                    if cote:
                        a.arc(q, bout, .022, .010, monte=.3, n=3, r_tronc=.024 * H)
                    touffes.append(bout)
    touffes.append(np.array([0, H * .95, 0]))
    p = np.array(touffes)
    a.touffes("obovale", p, max(24, int(21000 / len(p))), .36, .21, .34, brins=4, tombe=.02, face=.85, part=("seche", .055))
    return np.array([0, H * .55, 0]), (R, H * .3, R)


def marumaru(a, H, R, n):
    fourche = tronc(a, H * .16, .036 * H, penche=.02, pied=1.45)
    p = ombrelle(a.al, n, R * .94, H - .35, H * .25, H * .11)
    a.charpente(fourche, p, .034 * H, .025, .80, k=(6, 3, 3, 2))
    a.touffes("lame", p, 90, .34, .165, .72, brins=5, tombe=.12, face=.85)
    return np.array([0, H * .66, 0]), (R, H * .28, R)


def flamboyant(a, H, R, n, fleuri):
    fourche = tronc(a, H * .22, .032 * H, penche=.05, pied=1.5)
    p = ombrelle(a.al, n, R * .93, H - .3, H * .25, H * .10)
    a.charpente(fourche, p, .030 * H, .020, .78, k=(5, 3, 3, 2))
    a.touffes("lame", p, 80, .30, .11, .55, brins=5, tombe=.1, face=.85)
    if fleuri:
        d = p[a.al.random(n) < .74] + [0, .28, 0]
        a.touffes("fleur", d, 24, .20, .20, .46, brins=3, tombe=0, face=.8, nature="fleur")
    else:                                             # hors floraison : quelques longues gousses brunes
        q = p[a.al.permutation(n)[:int(n * .2)]] - [0, .25, 0]
        a.feuilles("lame", q, np.tile([0, -1., 0], (len(q), 1)) + a.al.normal(0, .1, (len(q), 3)), a.al.normal(0, 1, (len(q), 3)),
                   .45, .06, "seche")
    return np.array([0, H * .68, 0]), (R, H * .27, R)


def foret(a, H, R, n):
    al = a.al
    fourche = tronc(a, H * .42, .015 * H, penche=.035, pied=1.6)
    centre = np.array([0, H * .71, 0])
    lobes = [(centre + [0, H * .14, 0], R * .55)]
    for k in range(6):
        az = k * 2 * np.pi / 6 + al.uniform(-.4, .4)
        d = R * al.uniform(.45, .8)
        lobes.append((centre + [np.cos(az) * d, H * al.uniform(-.15, .1), np.sin(az) * d], R * al.uniform(.30, .52)))
    p = np.concatenate([dome(al, n // len(lobes), np.zeros(3), r, r * .8, r * .65, creux=.25) + q for q, r in lobes])
    p[:, [0, 2]] -= p[:, [0, 2]].mean(0)
    a.arc(fourche, centre + [0, H * .12, 0], .011 * H, .05, monte=.7, r_tronc=.015 * H)
    a.charpente(fourche, p, .013 * H, .016, .72, k=(5, 3, 2))
    a.touffes("ovale", p, 70, .33, .18, .48, brins=4, tombe=.3, face=.6)
    return centre, (R, H * .29, R)


def haie(a, H, R, n, fleurs):
    al = a.al
    centre = np.array([0, H * .52, 0])
    p = dome(al, n, centre, R * .85, H * .40, H * .42, creux=.25, bosses=.14)
    for k in range(7):
        a.charpente(np.array([al.normal(0, .08), 0, al.normal(0, .08)]), p[k::7], .045, .006, .7, k=(2, 2, 2))
    a.touffes("lame", p, 85, .135, .085, .22, brins=5, tombe=.2, face=.55)
    dehors = unite((p - centre) / np.square([R, H * .45, R]))
    q = (p + dehors * .2)[(dehors[:, 1] > -.3)]
    if fleurs:
        a.touffes("fleur", q, fleurs, .095, .095, .15, brins=3, tombe=0, face=.5, nature="fleur")
    return centre, (R, H * .45, R)


def fourre(a, H, R, n, feuille, long_, large):
    """Sous-bois : une masse de feuilles posée au sol, irrégulière, sans tronc visible."""
    al = a.al
    centre = np.array([0, H * .42, 0])
    p = np.concatenate([dome(al, n // 5, np.zeros(3), R * k, H * h, H * .40, creux=.2, bosses=.25) + [np.cos(z) * R * d, H * .40, np.sin(z) * R * d]
                        for z, d, k, h in zip(np.arange(5) * 1.257 + al.uniform(-.4, .4, 5), al.uniform(.35, .65, 5), al.uniform(.45, .65, 5), al.uniform(.35, .6, 5))])
    p[:, [0, 2]] -= p[:, [0, 2]].mean(0)
    p[:, 1] = np.maximum(p[:, 1], .12)
    for k in range(6):
        a.charpente(np.array([al.normal(0, R * .3), 0, al.normal(0, R * .3)]), p[k::6], .04, .007, .7, k=(2, 2, 2))
    a.touffes(feuille, p, 46, .30, large, long_, brins=4, tombe=.35, face=.6)
    return centre, (R, H * .55, R)


def bananier(a, H, pieds):
    al = a.al
    for i in range(pieds):
        az = i * 2 * np.pi / pieds + al.uniform(-.4, .4)
        base = np.array([np.cos(az), 0, np.sin(az)]) * (al.uniform(.3, .55) if i else 0)
        h = H * (.58 if i == 0 else al.uniform(.34, .55))
        sommet = base * 1.5 + [0, h, 0]
        a.arc(base, sommet, .13 * h / 2.5 + .02, .06, monte=.6, n=8, r_tronc=.2, cotes=10)
        nb = int(al.integers(8, 11))
        for j in range(nb):
            age = j / (nb - 1)
            morte = j == nb - 1 or (j == nb - 2 and i % 2 == 0)
            feuille_bananier(a, sommet - [0, .25 * age, 0], az + j * 2.4 + al.uniform(-.3, .3),
                             np.radians(-55 if morte else 82 - 62 * age), np.radians(35 if morte else 40 + 75 * age),
                             H * (.29 if morte else .37) * al.uniform(.85, 1.1), H * (.055 if morte else .085), age, morte)
        if i == 0:                                    # un régime et sa fleur violette, sur le pied principal
            d = np.array([np.cos(az + 1), 0, np.sin(az + 1)])
            queue = a.arc(sommet - [0, .1, 0], sommet + d * .55 - [0, .85, 0], .04, .02, monte=-.4, n=6, r_tronc=.2)
            for y in np.linspace(0, .42, 5):
                ang = np.arange(9) * 2 * np.pi / 9 + y * 7
                a.boules(queue[-2] + [0, .3 - y, 0] + np.stack([np.cos(ang), 0 * ang, np.sin(ang)], 1) * .11, (.035, .10, .035))
    return np.array([0, H * .62, 0]), (H * .45, H * .4, H * .45)


def feuille_bananier(a, depart, az, lever, chute, L, demi, age, morte):
    """Pétiole, nervure courbe et limbe découpé en lanières (deux triangles chacune) : les déchirures du vent."""
    al = a.al
    n = 30
    s = np.linspace(0, 1, n)
    el = lever - chute * s ** 1.6
    T = np.stack([np.cos(el) * np.cos(az), np.sin(el), np.cos(el) * np.sin(az)], 1)
    C = depart + np.r_[[[0, 0, 0]], np.cumsum(T[:-1] * L * 1.2 / (n - 1), axis=0)]
    a.branche(C[::3], np.linspace(.04, .008, len(C[::3])), cotes=5, r_tronc=.2)
    lat = np.array([-np.sin(az), 0, np.cos(az)])
    haut = unite(np.cross(lat, T))
    nature = "seche" if morte else "verte"
    largeur = demi * np.clip(np.sin(np.pi * np.clip((s - .1) / .9, 0, 1) ** .75), .0, 1) ** .45
    largeur[s > .99] = demi * .08
    teinte = al.random()
    for cote in (-1, 1):
        roulis = al.uniform(-.2, .25) + (.35 if age < .2 else 0)
        dechire = al.uniform(.2, 1.0, n) * (.15 + .85 * age)
        angle = roulis - (al.random(n) < .22 * (.3 + age)) * al.uniform(.3, 1.1, n) - (1.2 if morte else 0)
        for i in range(3, n - 1):
            if i == 3 or al.random() < .28 * (.3 + age):
                pli = angle[i]                         # les lanières d'un même lambeau pendent ensemble
                trou = al.uniform(.05, .35) * dechire[i]
            else:
                trou = 0
            q = []
            for j, x in ((i, trou), (i + 1, 0)):
                direction = lat * cote * np.cos(pli) + haut[j] * np.sin(pli) + T[j] * .22
                q += [C[j] + T[j] * x * .12, C[j] + unite(direction) * largeur[j] * (1 if j % 3 else .97)]
            uv = [[.5, s[i]], [.5 + .5 * cote, s[i]], [.5, s[i + 1]], [.5 + .5 * cote, s[i + 1]]]
            a.ajouter_lames(np.array(q), np.array(uv), np.array([[0, 1, 3], [0, 3, 2]]), np.zeros(4, int), nature,
                            np.array([.5, 1, .5, 1]), teinte)


def cocotier(a, H, penche, n_palmes, l_palme, n_noix, galbe):
    """Celui de 74_modeles, sans texture : même stipe, mêmes palmes, noix dégagées."""
    al = a.al
    h = H - l_palme * .72                              # la couronne monte au-dessus du stipe ; l'échelle finale ajuste
    rt = .15 + .002 * H
    anneau = max(.075, h * .011)
    n = int(h / anneau) * 3 + 1
    s = np.linspace(0, 1, n)
    az = al.uniform(0, 2 * np.pi)
    ecart = penche * (1 - (1 - s) ** galbe)
    C = np.stack([ecart * np.cos(az), s * h, ecart * np.sin(az)], 1)
    r = rt * (.82 + .25 * (1 - s) + .9 * np.exp(-s * h / (rt * 2.6))) * (1 + .07 * np.tile([1., 0, -.25], n)[:n])
    a.branche(C, r, cotes=12, r_tronc=rt)
    sommet = C[-1]
    rachis, folioles = m74.Maillage(), m74.Maillage()
    seches_r, seches_f = m74.Maillage(), m74.Maillage()
    e = l_palme / 3.8
    y = np.linspace(-.04, .5, 6) * e
    m74.tube(rachis, sommet + np.stack([0 * y, y, 0 * y], 1), rt * np.array([.95, 1.4, 1.35, 1.05, .65, .12]), 10)
    for i in range(n_palmes):
        age = i / (n_palmes - 1)
        az_p = i * 2.39996 + al.uniform(-.2, .2)
        base = sommet + [np.cos(az_p) * rt, (.85 - .5 * age) * e, np.sin(az_p) * rt]
        m74.palme(rachis, folioles, al, base, az_p, np.radians(82 - 80 * age ** .9) + al.uniform(-.1, .1),
                  np.radians(45 + 50 * np.sin(np.pi * (.15 + .7 * age))), l_palme * (.72 + .28 * min(1, age * 2.5)) * al.uniform(.9, 1.06),
                  78, .26 * l_palme, pendant=.35 + .8 * age, relever=.55 - .65 * age, roulis=al.uniform(-1.1, 1.1))
    for i in range(3):
        az_p = i * 2.1 + al.uniform(-.5, .5)
        base = sommet + [np.cos(az_p) * rt * 1.2, -.05, np.sin(az_p) * rt * 1.2]
        m74.palme(seches_r, seches_f, al, base, az_p, np.radians(al.uniform(-35, -10)), np.radians(al.uniform(50, 65)),
                  l_palme * al.uniform(.55, .7), 34, .19 * l_palme, pendant=1.6, relever=-.45, roulis=al.uniform(-2, 2))
    for maillage, nature, lame in ((rachis, "verte", False), (folioles, "verte", True), (seches_r, "seche", False),
                                   (seches_f, "seche", True)):
        for P, uv, I, d in zip(maillage.P, maillage.uv, maillage.I, np.cumsum([0] + [len(p) for p in maillage.P[:-1]])):
            vent = .55 + .45 * uv[:, 1] if lame else np.full(len(P), .4)
            a.ajouter_lames(P, uv, I - d, np.zeros(len(P), int), nature, vent)
    for i in range(n_noix):
        g = i % 3
        az_n = g * 2.1 + az + al.uniform(-.5, .5)
        d = rt + al.uniform(.14, .34)
        a.boules([sommet + [np.cos(az_n) * d, al.uniform(-.55, .02), np.sin(az_n) * d]], (.14, .175, .14))
    return sommet + [0, .5, 0], (l_palme, l_palme * .6, l_palme)


# nom : (espèce, formes, hauteur visée en m, fonction, arguments après la hauteur, graine)
VARIANTES = {
    "manguier_a": ("manguier", [3], 8.5, manguier, (4.3, 400), 101),
    "manguier_b": ("manguier", [3], 10.0, manguier, (5.0, 450), 102),
    "manguier_c": ("manguier", [3], 11.8, manguier, (5.8, 520), 103),
    "uru_a": ("uru", [2], 8.5, uru, (3.9, 78), 201),
    "uru_b": ("uru", [2], 11.5, uru, (5.0, 100), 202),
    "badamier_a": ("badamier", [2], 8.5, badamier, (4.6, 4), 301),
    "badamier_b": ("badamier", [2], 11.5, badamier, (5.6, 5), 302),
    "marumaru_a": ("marumaru", [1], 14.5, marumaru, (9.6, 720), 401),
    "marumaru_b": ("marumaru", [1], 17.0, marumaru, (11.3, 850), 402),
    "flamboyant_fleuri": ("flamboyant", [1], 9.5, flamboyant, (6.5, 500, True), 501),
    "flamboyant_vert": ("flamboyant", [4], 7.5, flamboyant, (5.6, 440, False), 502),
    "bananier_a": ("bananier", [5], 3.6, bananier, (3,), 601),
    "bananier_b": ("bananier", [5], 4.7, bananier, (5,), 602),
    "foret_a": ("foret", [3], 8.5, foret, (3.3, 310), 701),
    "foret_b": ("foret", [3], 11.5, foret, (4.0, 400), 702),
    "foret_c": ("foret", [3], 14.5, foret, (4.7, 470), 703),
    "haie_rouge": ("haie_fleurie", [5], 1.6, haie, (.95, 130, 2), 801),
    "haie_rose": ("haie_fleurie", [5], 2.3, haie, (1.25, 190, 4), 802),
    "haie_verte": ("haie_fleurie", [5], 1.7, haie, (1.0, 170, 0), 803),
    "fourre_a": ("fourre", [5], 2.4, fourre, (2.1, 190, "ovale", .42, .25), 811),
    "fourre_b": ("fourre", [5], 1.6, fourre, (2.0, 200, "longue", .52, .13), 812),
    "fourre_c": ("fourre", [5], 3.2, fourre, (2.3, 210, "obovale", .38, .24), 813),
    "cocotier_8": ("cocotier", [0], 8.0, cocotier, (1.0, 22, 3.0, 15, 2.0), 901),
    "cocotier_11": ("cocotier", [0], 11.0, cocotier, (2.4, 25, 3.3, 18, 2.6), 902),
    "cocotier_14": ("cocotier", [0], 14.0, cocotier, (.5, 28, 3.4, 21, 1.6), 903),
    "cocotier_18": ("cocotier", [0], 18.0, cocotier, (2.8, 23, 3.3, 12, 3.0), 904),
}


def couleurs_de(nom):
    espece = VARIANTES[nom][0]
    k = dict(COULEURS[espece])
    if nom == "haie_rose":
        k["fleur"] = (.62, .08, .24)                   # bougainvillée
    return k


def fabriquer(nom):
    espece, formes, H, fonction, args, graine = VARIANTES[nom]
    a = Arbre(graine)
    centre, axes = fonction(a, H, *args)
    parties = terminer(a, np.asarray(centre, "f8"), np.asarray(axes, "f8"))
    echelle = H / parties[0]["sommets"][:, 1].max()
    if espece == "bananier":                          # une touffe n'a pas de tronc unique : origine au milieu du feuillage
        _, milieu = m74.rayon_couronne([{"mat": {"role": "feuille"}, "P": parties[0]["sommets"], "I": parties[0]["triangles"]}])
        for p in parties:
            p["sommets"] = p["sommets"] - [milieu[0], 0, milieu[1]]
        # les palmes mortes qui touchent terre s'y couchent au lieu de la traverser
        parties[0]["sommets"][:, 1] = np.maximum(parties[0]["sommets"][:, 1], .02)
    for p in parties:
        p["sommets"] = p["sommets"] * echelle
        if p["nom"] == "Ecorce":
            p["uv"] = p["uv"] * echelle
        k = couleurs_de(nom)["feuille" if p["nom"] == "Feuillage" else "ecorce"]
        p["couleur"], p["rugosite"] = k, .55 if p["nom"] == "Feuillage" else .92
    ecrire_glb(SORTIE / f"{nom}.glb", parties)
    rayon, milieu = m74.rayon_couronne([{"mat": {"role": "feuille"}, "P": parties[0]["sommets"], "I": parties[0]["triangles"]}])
    return {"nom": nom, "fichier": f"{nom}.glb", "espece": espece, "formes": formes,
            "hauteur_m": round(float(parties[0]["sommets"][:, 1].max()), 2), "rayon_m": round(rayon, 2),
            "centre_xz_m": np.round(milieu, 2).tolist(), "triangles": int(sum(len(p["triangles"]) for p in parties)),
            "couleurs": couleurs_de(nom), "licence": LICENCE}


def produire():
    SORTIE.mkdir(parents=True, exist_ok=True)
    f = SORTIE / "modeles.json"
    voulus = [n for n in sys.argv[1:] if n in VARIANTES] or list(VARIANTES)         # refaire un seul modèle laisse les autres en place
    fiches = {x["nom"]: x for x in json.loads(f.read_text(encoding="utf-8"))["arbres"]} if f.exists() else {}
    with ProcessPoolExecutor(3) as ex:
        fiches |= {x["nom"]: x for x in ex.map(fabriquer, voulus)}
    fiches = [fiches[n] for n in VARIANTES if n in fiches]
    doc = {"unites": "mètres, Y vers le haut (glTF), pied à l'origine",
           "couleurs_de_sommets": "R teinte par feuille, V occultation, B nature (0 verte, 85 rousse/sèche, 168 fleur, 255 fruit), A vent",
           "proportions": "écrites de mémoire, non mesurées", "arbres": fiches}
    (SORTIE / "modeles.json").write_text(json.dumps(doc, indent=1, ensure_ascii=False), encoding="utf-8")
    for f in fiches:
        print(f"{f['nom']:18} h {f['hauteur_m']:5} r {f['rayon_m']:5} centre {f['centre_xz_m']} {f['triangles']} tri")


# ---------------------------------------------------------------- contrôle
def lire(nom):
    b = (SORTIE / f"{nom}.glb").read_bytes()
    n = int.from_bytes(b[12:16], "little")
    d, donnees = json.loads(b[20:20 + n]), b[28 + n:]
    r = {}
    for p in d["meshes"][0]["primitives"]:
        x = {k: m74.accesseur(d, donnees, i) for k, i in p["attributes"].items()}
        x["I"] = m74.accesseur(d, donnees, p["indices"]).astype("i8").reshape(-1, 3)
        r[d["materials"][p["material"]]["name"]] = x
    return r


def controler():
    fiches = json.loads((SORTIE / "modeles.json").read_text(encoding="utf-8"))["arbres"]
    fautes = []
    for f in fiches:
        g = lire(f["nom"])
        assert sorted(g) == ["Ecorce", "Feuillage"], f["nom"]
        for mat, x in g.items():
            n = len(x["POSITION"])
            assert all(len(x[k]) == n for k in ("NORMAL", "TEXCOORD_0", "COLOR_0")), (f["nom"], mat)
            assert x["I"].min() >= 0 and x["I"].max() < n, (f["nom"], mat)
            assert all(np.isfinite(x[k]).all() for k in ("POSITION", "NORMAL", "TEXCOORD_0")), (f["nom"], mat)
            assert np.allclose(np.linalg.norm(x["NORMAL"], axis=1), 1, atol=1e-3), (f["nom"], mat, "normales")
        petit = f["espece"] in ("bananier", "haie_fleurie", "cocotier", "fourre")
        if not (f["triangles"] < 60000 if petit else 60000 <= f["triangles"] <= 250000):
            fautes.append((f["nom"], "triangles", f["triangles"]))
        if f["espece"] != "cocotier" and np.hypot(*f["centre_xz_m"]) > .1 * f["rayon_m"]:
            fautes.append((f["nom"], "couronne décentrée", f["centre_xz_m"]))
        bas = min(x["POSITION"][:, 1].min() for x in g.values())
        if bas < (-.6 if f["espece"] == "fourre" else -.2):          # le sous-bois déborde sous le sol : il suit mieux la pente
            fautes.append((f["nom"], "sous le sol", float(bas)))
    print(len(fiches), "GLB contrôlés ; écarts au cahier des charges :", fautes or "aucun")


# ---------------------------------------------------------------- planche (soleil à 45 degrés, ombres portées)
@numba.njit(cache=True)
def projeter(S, A, z, sortie):
    """S : n x 3 x 3 (pixel x, pixel y, profondeur) ; A : n x 3 x k attributs interpolés dans `sortie`."""
    H, L = z.shape
    for t in range(len(S)):
        x0, y0, z0 = S[t, 0]
        x1, y1, z1 = S[t, 1]
        x2, y2, z2 = S[t, 2]
        d = (x1 - x0) * (y2 - y0) - (x2 - x0) * (y1 - y0)
        if abs(d) < 1e-12:
            continue
        for py in range(max(0, int(np.ceil(min(y0, y1, y2) - .5))), min(H, int(max(y0, y1, y2) - .5) + 1)):
            for px in range(max(0, int(np.ceil(min(x0, x1, x2) - .5))), min(L, int(max(x0, x1, x2) - .5) + 1)):
                u = ((px + .5 - x0) * (y2 - y0) - (x2 - x0) * (py + .5 - y0)) / d
                v = ((x1 - x0) * (py + .5 - y0) - (px + .5 - x0) * (y1 - y0)) / d
                w = 1 - u - v
                if u < -1e-6 or v < -1e-6 or w < -1e-6:
                    continue
                p = w * z0 + u * z1 + v * z2
                if p > z[py, px]:
                    z[py, px] = p
                    for k in range(sortie.shape[2]):
                        sortie[py, px, k] = w * A[t, 0, k] + u * A[t, 1, k] + v * A[t, 2, k]


def scene(nom):
    """Triangles (position, normale, couleur linéaire, part de feuillage) de l'arbre, du sol et d'un passant."""
    g = lire(nom)
    k = couleurs_de(nom)
    tout = []
    for mat, x in g.items():
        C = x["COLOR_0"] / 255.
        if mat == "Feuillage":
            table = np.array([k["feuille"], k["seche"], k["fleur"], k["fruit"]])
            col = table[np.round(C[:, 2] * 3).astype(int)] * (.72 + .56 * C[:, :1]) * (.45 + .55 * C[:, 1:2])
            feuille = 1.
        else:
            col = np.array(k["ecorce"]) * (.5 + .5 * C[:, 1:2])
            feuille = 0.
        A = np.c_[x["POSITION"], x["NORMAL"], col, np.full(len(col), feuille)]
        tout.append(A[x["I"]])
    arbre = np.concatenate(tout)
    R = float(np.abs(arbre[..., [0, 2]]).max())
    # passant de 1,75 m, à côté de la couronne
    xp = R * .92 + .5
    boites = [(xp - .16, xp - .03, 0, .85), (xp + .03, xp + .16, 0, .85), (xp - .24, xp + .24, .85, 1.5), (xp - .11, xp + .11, 1.52, 1.75)]

    def quad(p, n, col):
        a = np.c_[p, np.tile(n, (4, 1)), np.tile(col, (4, 1)), np.zeros(4)]
        return a[[[0, 1, 2], [0, 2, 3]]]

    autres = [quad([[x0, y0, .05], [x1, y0, .05], [x1, y1, .05], [x0, y1, .05]], [0, 0, 1], [.25, .02, .02]) for x0, x1, y0, y1 in boites]
    g2 = R + 2
    autres.append(quad([[-g2, -.01, -g2], [g2, -.01, -g2], [g2, -.01, g2], [-g2, -.01, g2]], [0, 1, 0], [.28, .27, .25]))
    return arbre, np.concatenate(autres[:-1]), autres[-1], R, xp


SOLEIL = unite(np.array([-.55, .707, .45]))


def image(nom, largeur, hauteur, site):
    arbre, passant, sol, R, xp = scene(nom)
    objets = np.concatenate([arbre, passant])
    tout = np.concatenate([objets, sol])
    # carte d'ombre : profondeur vue du soleil
    u = unite(np.cross([0, 1, 0], SOLEIL))
    base = np.stack([u, np.cross(SOLEIL, u), SOLEIL])
    Q = tout[..., :3] @ base.T
    mini, maxi = Q.reshape(-1, 3).min(0), Q.reshape(-1, 3).max(0)
    origine, ech_ombre = mini[:2], 1400 / max(maxi[:2] - mini[:2])
    ech = ech_ombre
    S = (Q - [mini[0], mini[1], 0]) * [ech, ech, 1]
    ombre = np.full((1402, 1402), -np.inf)
    projeter(S, S[..., :1], ombre, np.zeros((1402, 1402, 1)))
    # vue
    cs, ss = np.cos(site), np.sin(site)
    V = np.array([[1, 0, 0], [0, cs, -ss], [0, ss, cs]])
    Q = objets[..., :3] @ V.T
    mini, maxi = Q.reshape(-1, 3).min(0), Q.reshape(-1, 3).max(0)
    mini[0], maxi[0] = min(mini[0], -R), max(maxi[0], xp + .3)
    ech = min((largeur - 8) / (maxi[0] - mini[0]), (hauteur - 8) / (maxi[1] - mini[1]))
    ox, oy = largeur / 2 - (mini[0] + maxi[0]) / 2 * ech, hauteur / 2 + (mini[1] + maxi[1]) / 2 * ech
    S = (tout[..., :3] @ V.T) * [ech, -ech, 1] + [ox, oy, 0]
    z = np.full((hauteur, largeur), -np.inf)
    G = np.zeros((hauteur, largeur, 10))
    projeter(S, tout, z, G)
    P, N, col, feuille = G[..., :3], unite(G[..., 3:6]), G[..., 6:9], G[..., 9]
    q = P @ base.T
    o = (q[..., :2] - origine) * ech_ombre
    i = np.clip(o.astype(int), 0, 1401)
    eclaire = sum((q[..., 2] + .12 > ombre[np.clip(i[..., 1] + dy, 0, 1401), np.clip(i[..., 0] + dx, 0, 1401)]).astype(float)
                  for dx in (-1, 1) for dy in (-1, 1)) / 4
    nl = (N * SOLEIL).sum(-1)
    # feuille mince : un peu de lumière passe au travers
    direct = np.where(feuille > .5, np.maximum(nl, 0) + .25 * np.maximum(-nl, 0), np.maximum(nl, 0))
    lum = col * (2.5 * direct * (.2 + .8 * eclaire) + .75 + .35 * N[..., 1])[..., None]
    lum[z == -np.inf] = (.55, .66, .82)
    x = np.clip(lum, 0, 1)
    return np.where(x <= .0031308, x * 12.92, 1.055 * x ** (1 / 2.4) - .055) * 255


def vignette(f):
    vues = []
    for site in (.04, np.pi / 4):
        a = image(f["nom"], 640, 720, site)
        vues.append(Image.fromarray(a.astype("u1")).resize((320, 360), Image.LANCZOS))
    im = Image.new("RGB", (640, 360))
    im.paste(vues[0], (0, 0))
    im.paste(vues[1], (320, 0))
    d = ImageDraw.Draw(im)
    d.text((5, 3), f"{f['nom']}  {f['hauteur_m']} m  r {f['rayon_m']}  {f['triangles'] // 1000} k", fill=(0, 0, 0),
           font=ImageFont.load_default(16))
    d.rectangle([0, 0, 639, 359], outline=(40, 40, 40))
    return im


def planche():
    fiches = json.loads((SORTIE / "modeles.json").read_text(encoding="utf-8"))["arbres"]
    with ProcessPoolExecutor(3) as ex:
        images = list(ex.map(vignette, fiches))
    page = Image.new("RGB", (2560, -(-len(images) // 4) * 360), (255, 255, 255))
    for i, im in enumerate(images):
        page.paste(im, (i % 4 * 640, i // 4 * 360))
    PLANCHE.parent.mkdir(parents=True, exist_ok=True)
    page.save(PLANCHE)
    print(PLANCHE)


if __name__ == "__main__":
    for etape in [x for x in sys.argv[1:] if x not in VARIANTES] or ["produire", "controler", "planche"]:
        globals()[etape]()
