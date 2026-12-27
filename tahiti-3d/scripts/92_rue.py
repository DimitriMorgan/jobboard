"""Fabrique le petit mobilier des rues : affichage, deux-roues garés, terrasses et devantures, bacs, coffrets, bornes, panneaux. 25 modèles, une seule matière.

Usage : python scripts/92_rue.py [visuels] [produire] [controler] [planche]        Sans argument : tout. La pose est dans 92b_poser_rue.py.
Rien n'est mesuré sur place : les proportions sont celles d'objets courants, écrites de mémoire ; les sortes et les couleurs viennent d'un comptage sur
soixante vues de rue libres de 2019 et dix-sept de 2025 (docs/habillage.md). Pas de marque, pas de plaque : une plaque de deux-roues est lisse.

Repère glTF : Y vers le haut, mètres, face vers +X, droite vers +Z, origine au sol. Un modèle = une partie, matière « Rue » (ue/rue.py). L'UV dit ce qu'on voit :
  u < 0 : la matière -u de GENRES ; pour Peinture, v est le rang de la palette, et la teinte de l'instance y choisit une couleur
  u >= 0 : un visuel de 92_visuels.py ; genre = u // 2, place dans la case = (u % 2, v % 2) ; la teinte de l'instance choisit la case ; v >= 2 : une autre case
Couleurs de sommets : RVB linéaire propre, A occultation ambiante.
Sorties : produits/modeles/rue_mobilier/*.glb, rue_mobilier.json (fiches et palettes), T_Rue_Visuels.png
"""
import importlib
import json
import sys
from concurrent.futures import ProcessPoolExecutor

import numpy as np
from PIL import Image

from commun import DONNEES
from maillage import ecrire_glb

J, U = importlib.import_module("77_objets"), importlib.import_module("92_visuels")
m74, unite = J.m74, J.unite
SORTIE = J.SORTIE = U.SORTIE
J.PLANCHE = DONNEES.parent / "tmp" / "modeles" / "rue_mobilier.png"
GENRES = ["Peinture", "Verre", "Sombre", "Metal", "Clair", "Feuille", "Visuel"]
J.MATIERES = [*J.MATIERES, "Feuille", "Visuel"]
boite, prisme, tour, barre, galet, courbe, anneaux = J.boite, J.prisme, J.tour, J.barre, J.galet, J.courbe, J.anneaux
PLEIN, PNEU, PLASTIQUE, JOINT, CHROME, ALU, ACIER, BLANC, GRIS, BETON, BOIS, TECK = (getattr(J, n) for n in
                                                                                     ("PLEIN", "PNEU", "PLASTIQUE", "JOINT", "CHROME", "ALU", "ACIER", "BLANC", "GRIS", "BETON", "BOIS", "TECK"))
CAISSE = (.36, .235, .125)                            # bois blanc de cagette
# Palettes : rugosité, puis couleurs linéaires ; une couleur répétée est plus fréquente
PALETTES = {
    "deux_roues": (.30, [(.012, .012, .014)] * 3 + [(.66, .66, .64)] * 2 + [(.30, .012, .012)] * 2 + [(.13, .135, .14), (.018, .060, .19), (.03, .20, .22), (.55, .10, .16)]),
    "chaise": (.45, [(.68, .68, .66)] * 5 + [(.02, .10, .05), (.30, .035, .020), (.42, .36, .25), (.03, .10, .22)]),
    "table": (.45, [(.68, .68, .66)] * 3 + [(.20, .115, .055), (.045, .047, .05), (.02, .10, .05)]),
    "toile": (.85, [(.60, .55, .45)] * 2 + [(.66, .66, .64)] * 2 + [(.02, .14, .34)] * 2 + [(.02, .17, .09), (.42, .025, .020), (.60, .26, .02)]),
    "cadre": (.45, [(.36, .014, .012)] * 3 + [(.24, .25, .26)] * 3 + [(.02, .07, .22), (.60, .60, .58), (.02, .021, .023)]),
    "pot": (.85, [(.36, .125, .058)] * 3 + [(.33, .32, .29)] * 2 + [(.60, .59, .55), (.045, .046, .05), (.40, .30, .17)]),
    "couvercle": (.50, [(.30, .016, .014)] * 3 + [(.025, .15, .05), (.52, .34, .015), (.05, .052, .055), (.02, .07, .22)]),
    "coffret": (.60, [(.44, .445, .43)] * 3 + [(.40, .355, .26)] * 2 + [(.10, .16, .11)]),
    "potelet": (.45, [(.17, .175, .18)] * 3 + [(.012, .060, .035)] * 3 + [(.60, .60, .57)]),
    "fleur": (.60, [(.48, .015, .17)] * 3 + [(.50, .020, .015)] * 2 + [(.66, .64, .58), (.60, .20, .02), (.60, .42, .03)]),
}
RANG = {n: i for i, n in enumerate(PALETTES)}


class Piece(J.Objet):
    """Un Objet dont la peinture suit une palette, et qui porte des visuels."""

    def __init__(self, palette=None):
        super().__init__()
        self.palette = palette

    def visuel(self, genre, coins, dos=False, nu=1, nv=1, onde=None):
        """Image tendue sur quatre coins (haut gauche, haut droit, bas droit, bas gauche, vus de face). onde(u, v) : déplacement de chaque point."""
        a, b, c, d = np.asarray(coins, "f8")
        u, v = [x.ravel() for x in np.meshgrid(np.linspace(0, 1, nu + 1), np.linspace(0, 1, nv + 1), indexing="xy")]
        P = (a + (b - a) * u[:, None]) * (1 - v[:, None]) + (d + (c - d) * u[:, None]) * v[:, None]
        P = P + onde(u, v) if onde else P
        i, j = [x.ravel() for x in np.meshgrid(np.arange(nu), np.arange(nv), indexing="xy")]
        k = j * (nu + 1) + i
        I = np.r_[np.stack([k, k + nu + 1, k + nu + 2], 1), np.stack([k, k + nu + 2, k + 1], 1)]
        N = np.zeros_like(P)
        f = np.cross(P[I[:, 1]] - P[I[:, 0]], P[I[:, 2]] - P[I[:, 0]])
        for q in range(3):
            np.add.at(N, I[:, q], f)
        self.poser_visuel(genre, P, unite(N), I, u, v, dos)

    def poser_visuel(self, genre, P, N, I, u, v, dos=False):
        """u, v : 0 à 1 dans l'image. Une petite marge garde les bords de la case voisine hors de vue."""
        _, (l, h), _, _ = U.CASES[genre]
        e = lambda x, n: 3 / n + np.asarray(x) * (1 - 6 / n)
        self.m["Visuel"].append((np.asarray(P, "f8"), N, I, np.c_[e(u, l) + 2 * list(U.CASES).index(genre), e(v, h) + 2 * dos, 0 * u]))

    def lames(self, couleur, P, I, mat="Feuille", epais=.002):
        """Feuillage : chaque feuille est vue des deux côtés."""
        P, I = np.asarray(P, "f8"), np.asarray(I)
        N = np.zeros_like(P)
        f = np.cross(P[I[:, 1]] - P[I[:, 0]], P[I[:, 2]] - P[I[:, 0]])
        for q in range(3):
            np.add.at(N, I[:, q], f)
        N = unite(N)
        c = np.broadcast_to(np.asarray(couleur, "f8"), P.shape)
        self.m[mat].append((P + N * epais / 2, N, I, c))
        self.m[mat].append((P - N * epais / 2, -N, I[:, ::-1], c))

    def pencher(self, angle):
        """Couché de `angle` vers la gauche, comme sur sa béquille, puis reposé au sol."""
        c, s = np.cos(angle), np.sin(angle)
        R = np.array([[1, 0, 0], [0, c, s], [0, -s, c]])
        self.m = {k: [(P @ R.T, N @ R.T, I, C) for P, N, I, C in l] for k, l in self.m.items()}
        bas = min(P[:, 1].min() for l in self.m.values() for P, *_ in l)
        self.deplacer((0, -bas, 0))


def nappe(F, nu, nv, e):
    """Plaque souple et fermée d'épaisseur e, d'après F(u, v) -> points."""
    u, v = [x.ravel() for x in np.meshgrid(np.linspace(0, 1, nu + 1), np.linspace(0, 1, nv + 1), indexing="ij")]
    P = np.asarray(F(u, v), "f8")
    d = 1e-3
    N = unite(np.cross(np.asarray(F(u + d, v)) - np.asarray(F(u - d, v)), np.asarray(F(u, v + d)) - np.asarray(F(u, v - d))))
    k = lambda i, j: i * (nv + 1) + j
    n, I = len(P), []
    for i in range(nu):
        for j in range(nv):
            a, b, c, f = k(i, j), k(i + 1, j), k(i + 1, j + 1), k(i, j + 1)
            I += [(a, b, c), (a, c, f), (n + a, n + c, n + b), (n + a, n + f, n + c)]
    bord = [k(i, 0) for i in range(nu)] + [k(nu, j) for j in range(nv)] + [k(i, nv) for i in range(nu, 0, -1)] + [k(0, j) for j in range(nv, 0, -1)]
    for a, b in zip(bord, bord[1:] + bord[:1]):
        I += [(a, n + a, n + b), (a, n + b, b)]
    return J.orienter(np.r_[P + N * e / 2, P - N * e / 2], I)


def boulon(o, x, y, z, axe="y", r=.012, h=.012):
    o.ajouter("Metal", ACIER, *tour([(r, 0), (r, h)], 6, axe, (x, y, z)))


# ---------------------------------------------------------------- affichage
def tableau(o, L, H, bas, x=0.):
    """Tôle, cadre et affiche en retrait, face vers +X, bas à `bas`."""
    y = bas + H / 2
    o.ajouter("Metal", GRIS, *boite((x - .006, y, 0), (.012, H, L), .002))
    o.visuel("affiche", [(x + .003, bas + H - .04, L / 2 - .045), (x + .003, bas + H - .04, -L / 2 + .045), (x + .003, bas + .04, -L / 2 + .045), (x + .003, bas + .04, L / 2 - .045)])
    for s in (-1, 1):
        o.ajouter("Peinture", PLEIN, *boite((x, y + s * (H / 2 - .02), 0), (.066, .055, L + .03), .007))
        o.ajouter("Peinture", PLEIN, *boite((x, y, s * (L / 2 - .02)), (.062, H - .05, .055), .007))
        for t in (-1, 1):
            boulon(o, x + .032, y + s * (H / 2 - .02), t * (L / 2 - .02), "x", .010, .006)


def panneau_moyen(o):
    """Affiche de 2,4 x 1,8 m sur deux poteaux carrés, le plus courant aux carrefours."""
    L, H, bas = 2.40, 1.80, 1.02
    tableau(o, L, H, bas)
    for s in (-1, 1):
        z, h = s * (L / 2 + .055), bas + H + .10
        o.ajouter("Peinture", PLEIN, *boite((0, h / 2 + .01, z), (.080, h, .080), .009))
        o.ajouter("Sombre", PLASTIQUE, *boite((0, h + .016, z), (.086, .014, .086), .005))
        o.ajouter("Metal", ACIER, *boite((0, .007, z), (.22, .014, .22), .004))
        for a in (-.08, .08):
            for b in (-.08, .08):
                boulon(o, a, .012, z + b, r=.011, h=.018)
        for q in ((.05, 0), (-.05, 0)):                # goussets
            o.ajouter("Peinture", PLEIN, *prisme([(q[0] * .8, .014), (q[0] * 2, .014), (q[0] * .8, .12)], z - .005, z + .005))
    for y in (bas + .28, bas + H / 2, bas + H - .28):
        o.ajouter("Metal", GRIS, *boite((-.032, y, 0), (.036, .055, L + .05), .005))


def panneau_grand(o):
    """Affiche de 4 x 3 m sur deux profilés d'acier, avec trois projecteurs."""
    L, H, bas = 4.00, 3.00, 2.15
    tableau(o, L, H, bas, .10)
    for s in (-1, 1):
        z, h = s * 1.22, bas + H - .15
        for x in (-.085, .055):
            o.ajouter("Peinture", (.9, .9, .9), *boite((x, h / 2, z), (.013, h, .160), .003))
        o.ajouter("Peinture", (.9, .9, .9), *boite((-.015, h / 2, z), (.130, h, .010)))
        o.ajouter("Clair", BETON, *prisme([(-.38, z - .30, .02), (.36, z - .30, .02), (.36, z + .30, .02), (-.38, z + .30, .02)], 0, .13, "y", biseau=.02))
        o.ajouter("Metal", ACIER, *boite((-.015, .137, z), (.34, .018, .30), .004))
        for a in (-.13, .10):
            for b in (-.11, .11):
                boulon(o, a, .146, z + b, r=.015, h=.03)
        for t in (-1, 1):                              # goussets de pied
            o.ajouter("Peinture", (.9, .9, .9), *prisme([(-.015 + t * .078, .145), (-.015 + t * .16, .145), (-.015 + t * .078, .34)], z - .006, z + .006))
    for y in (bas + .30, bas + 1.10, bas + 1.90, bas + 2.70):
        o.ajouter("Metal", GRIS, *boite((.075, y, 0), (.045, .075, L - .04), .006))
    for z in (-1.3, 0, 1.3):
        y = bas + H
        o.ajouter("Metal", ACIER, *barre(courbe([(.08, y - .02, z), (.12, y + .14, z), (.42, y + .22, z), (.82, y + .16, z)], 12), .016, 8))
        o.ajouter("Sombre", PLASTIQUE, *prisme([(.76, y + .19, .02), (.93, y + .13, .02), (.90, y + .04, .01), (.74, y + .10, .01)], z - .13, z + .13, biseau=.008))
        o.ajouter("Verre", (.10, .10, .095), *prisme([(.755, y + .100), (.895, y + .047), (.892, y + .038), (.752, y + .091)], z - .115, z + .115))


def panneau_mur(o):
    """Affiche de 4 x 3 m à plat sur un mur : le mur est en x = 0, le bas du cadre à y = 0."""
    L, H = 4.00, 3.00
    tableau(o, L, H, 0.012, .045)
    for y in (.45, 1.5, 2.55):
        o.ajouter("Metal", GRIS, *boite((.017, y, 0), (.034, .05, L - .10), .004))
    for s in (-1, 1):
        for y in (.45, 2.55):
            o.ajouter("Metal", ACIER, *boite((.010, y, s * (L / 2 + .045)), (.02, .09, .08), .004))
            boulon(o, .02, y, s * (L / 2 + .06), "x", .010, .010)


def banderole(o):
    """Toile de 4 x 1 m tendue par ses oeillets, juste devant une clôture ou un mur placé en x = 0. Bas de la toile à y = 0."""
    L, H = 4., 1.

    def onde(e):
        def f(u, v):
            z = 2 * u - 1
            bord = (1 - z ** 4)
            dx = .030 * np.sin(5.1 * u + 1.6 * v) * bord + .016 * np.sin(13 * u - 3 * v) * bord * (1 - .4 * v) + .035 * bord * np.sin(np.pi * v)
            return np.c_[dx + .055 + e, -.055 * (1 - z ** 2) * (1 - .35 * v) + .012 * np.cos(2 * np.pi * u * 5) * (np.abs(v - .5) > .49), 0 * u]
        return f
    a, b, c, d = (0, H, L / 2), (0, H, -L / 2), (0, 0, -L / 2), (0, 0, L / 2)
    o.visuel("banderole", (a, b, c, d), nu=44, nv=10, onde=onde(0))
    g = Piece()
    g.visuel("banderole", (a, b, c, d), nu=44, nv=10, onde=onde(-.004))
    P, N, I, C = g.m["Visuel"][0]
    o.m["Visuel"].append((P, -N, I[:, ::-1], C))       # au dos, l'image vue à travers la toile
    for s in (-1, 1):
        for y, t in ((H - .035, .16), (H / 2, .05), (.035, -.10)):
            z = s * (L / 2 - .035)
            o.ajouter("Metal", ALU, *tour([(.022, -.004), (.026, 0), (.022, .004), (.012, .004), (.012, -.004)], 12, "x", (.058, y, z), ferme=True))
            o.ajouter("Clair", (.52, .50, .42), *barre(courbe([(.066, y, z), (.050, y + t * .3, z + s * .16), (.012, y + t, z + s * .40)], 7), .0085, 6))
    o.deplacer((0, .10, 0))


def oriflamme(o):
    """Toile de 0,7 x 1,6 m entre deux bras fixés à un mât placé à l'origine ; la toile part vers +X."""
    x0, x1, y0, y1 = .115, .815, 3.98, 5.58

    def onde(e):
        return lambda u, v: np.c_[0 * u, -.010 * np.sin(np.pi * u) * v, .055 * np.sin(np.pi * v) * np.sin(2.6 * u + .4) + .018 * np.sin(9 * u + 3 * v) * np.sin(np.pi * v) + e]
    o.visuel("oriflamme", ((x0, y1, 0), (x1, y1, 0), (x1, y0, 0), (x0, y0, 0)), nu=12, nv=26, onde=onde(.002))
    miroir = lambda u, v: onde(-.002)(1 - u, v)
    o.visuel("oriflamme", ((x1, y1, 0), (x0, y1, 0), (x0, y0, 0), (x1, y0, 0)), nu=12, nv=26, onde=miroir)
    for y in (y1 + .012, y0 - .012):
        o.ajouter("Metal", ALU, *barre([(.05, y, 0), (.86, y, 0)], .0135, 10))
        o.ajouter("Sombre", PLASTIQUE, *galet((.868, y, 0), (.020, .020, .020), 2, 10))
        o.ajouter("Metal", ACIER, *tour([(.082, -.035), (.086, -.03), (.086, .03), (.082, .035), (.058, .035), (.058, -.035)], 18, "y", (0, y, 0), ferme=True))
        o.ajouter("Metal", ACIER, *boite((.085, y, 0), (.05, .06, .045), .006))


# ---------------------------------------------------------------- deux-roues
def roue_fine(o, x, r, large, batons=5, disque=True):
    w = large / 2
    a = np.arange(12) * 2 * np.pi / 12
    g = min(.052, r * .24)
    o.ajouter("Sombre", PNEU, *tour([(r - g + g * np.cos(k), w * np.sin(k)) for k in a], 36, "z", (x, r, 0), ferme=True))
    rj = r - 1.38 * g
    o.ajouter("Metal", ALU, *tour([(rj + .010, -.8 * w), (rj + .010, .8 * w), (rj - .012, .62 * w), (rj - .016, -.62 * w)], 36, "z", (x, r, 0), ferme=True))
    o.ajouter("Metal", ACIER, *tour([(.045, -.9 * w), (.045, .9 * w)], 16, "z", (x, r, 0)))
    for i in range(batons):
        b = i * 2 * np.pi / batons + .3
        d = np.array([np.cos(b), np.sin(b), 0])
        o.ajouter("Metal", ALU, *anneaux([[np.array([x, r, 0]) + d * q + np.array([-d[1], d[0], 0]) * l * i_ + np.array([0, 0, .45 * w * j]) for i_, j in ((-1, -1), (1, -1), (1, 1), (-1, 1))]
                                          for q, l in ((.035, .022), (rj - .005, .014))]), lisse=30)
    if disque:
        o.ajouter("Metal", CHROME, *tour([(.115, -.003), (.115, .003)], 28, "z", (x, r, -w - .012)))
        o.ajouter("Sombre", JOINT, *boite((x - .10, r + .03, -w - .012), (.05, .08, .035), .008))


def garde_boue(o, x, r, large, a0, a1, mat="Peinture", couleur=PLEIN):
    A = []
    for b in np.linspace(a0, a1, 16):
        d = np.array([np.cos(b), np.sin(b), 0])
        k = np.linspace(-1, 1, 7)
        l = large * min(1., .55 + 2 * np.sin((b - a0) / (a1 - a0) * np.pi))
        haut = [d * (r + .038 - .030 * abs(j) ** 2.5) + [0, 0, j * l] for j in k]
        A.append(np.array([*haut, *[p - d * .008 for p in haut[::-1]]]) + [x, r, 0])
    o.ajouter(mat, couleur, *anneaux(A))


def guidon(o, x, y, large, recul=.06):
    for s in (-1, 1):
        o.ajouter("Metal", ACIER, *barre(courbe([(x, y - .03, s * .04), (x - .01, y + .025, s * .14), (x - recul, y + .02, s * large)], 8), .0115, 8))
        g = np.array([x - recul, y + .02, s * large])
        o.ajouter("Sombre", PNEU, *barre([g + [.012, 0, -s * .13], g + [-.004, 0, s * .005]], .0185, 10))
        o.ajouter("Metal", CHROME, *barre(courbe([g + [.045, .004, -s * .15], g + [.060, -.004, -s * .08], g + [.040, -.010, s * .0]], 7), .006, 6))
        o.ajouter("Sombre", PLASTIQUE, *boite(g + [.012, 0, -s * .155], (.045, .045, .045), .010))
        o.ajouter("Sombre", PLASTIQUE, *barre(courbe([g + [.012, .015, -s * .15], g + [.03, .10, -s * .11], g + [.01, .145, -s * .04]], 7), .006, 6))
        o.ajouter("Sombre", PLASTIQUE, *galet(g + [.006, .155, -s * .015], (.016, .040, .064), 2.8, 14))
        o.ajouter("Metal", (.35, .37, .40), *galet(g + [-.008, .155, -s * .015], (.006, .033, .055), 2.8, 14))


def scooter(o):
    """Le scooter de 77_objets.py, sans caractères sur la plaque, dans une peinture de deux-roues."""
    garde, J.immatriculer = J.immatriculer, lambda *a, **k: None
    try:
        J.scooter(o)
    finally:
        J.immatriculer = garde
    o.m["Clair"] += [(P, N, I, np.full(P.shape, .50)) for P, N, I, _ in o.m["Lampe"]]          # phare éteint
    o.m["Lampe"] = []


def moto(o):
    """Petite routière de 125 cm3 sur sa béquille latérale."""
    xa, xr, r = .665, -.655, .305
    roue_fine(o, xa, r, .095)
    roue_fine(o, xr, r, .120)
    garde_boue(o, xa, r, .062, .55, 2.35)
    # fourche, tés, phare, compteurs
    for s in (-1, 1):
        o.ajouter("Metal", CHROME, *barre([(xa - .11, r + .26, s * .082), (.405, .905, s * .082)], .0175, 10))
        o.ajouter("Metal", (.30, .31, .32), *barre([(xa, r, s * .082), (xa - .015, r + .045, s * .082), (xa - .125, r + .29, s * .082)], [.022, .026, .025], 12))
        o.ajouter("Sombre", PLASTIQUE, *galet((xa, r, s * .085), (.026, .026, .022), 2.4, 12))
        o.ajouter("Metal", ORANGE_M, *galet((.50, .80, s * .135), (.030, .022, .036), 2.2, 12))
        o.ajouter("Sombre", PLASTIQUE, *barre([(.47, .80, s * .08), (.50, .80, s * .12)], .008, 6))
    for y in (.74, .90):
        o.ajouter("Metal", (.10, .10, .105), *boite((.405 + (.90 - y) * .42, y, 0), (.075, .030, .215), .010))
    o.ajouter("Sombre", PLASTIQUE, *galet((.525, .805, 0), (.075, .088, .092), 2.3, 24))
    o.ajouter("Metal", CHROME, *tour([(.082, -.012), (.090, 0), (.082, .014), (.074, .012), (.074, -.012)], 28, "x", (.588, .805, 0), ferme=True))
    o.ajouter("Verre", (.30, .31, .30), *galet((.585, .805, 0), (.022, .076, .076), 2, 24))
    for z in (-.05, .05):
        o.ajouter("Sombre", JOINT, *tour([(.040, -.02), (.042, .018), (.036, .022)], 20, "y", (.405, .955, z)))
        o.ajouter("Clair", (.40, .41, .40), *tour([(.033, .020), (.033, .0235)], 20, "y", (.405, .955, z)))
    guidon(o, .37, .955, .35)
    # réservoir, selle, flancs, coque arrière
    A = []
    for x, y, l, h in ((.330, .770, .050, .050), (.315, .785, .085, .085), (.23, .800, .128, .112), (.10, .795, .142, .115), (-.02, .770, .118, .090), (-.10, .745, .080, .055), (-.125, .740, .05, .03)):
        k = np.arange(24) * 2 * np.pi / 24
        A.append(np.stack([np.full(24, x), y + h * np.sign(np.sin(k)) * np.abs(np.sin(k)) ** .75, l * np.sign(np.cos(k)) * np.abs(np.cos(k)) ** .7], 1))
    o.ajouter("Peinture", PLEIN, *anneaux(A), lisse=60)
    o.ajouter("Metal", CHROME, *tour([(.036, 0), (.036, .010), (.026, .016)], 20, "y", (.14, .905, 0)))
    A = []
    for x, y, l, h in ((-.08, .775, .060, .018), (-.12, .785, .095, .036), (-.25, .782, .118, .042), (-.38, .788, .128, .044), (-.46, .815, .124, .050), (-.62, .838, .112, .044), (-.74, .848, .080, .034), (-.78, .845, .045, .016)):
        k = np.arange(18) * 2 * np.pi / 18
        A.append(np.stack([np.full(18, x), y + h * np.sign(np.sin(k)) * np.abs(np.sin(k)) ** .8, l * np.sign(np.cos(k)) * np.abs(np.cos(k)) ** .6], 1))
    o.ajouter("Sombre", (.018, .018, .019), *anneaux(A), lisse=60)
    for s in (-1, 1):
        o.ajouter("Peinture", PLEIN, *galet((-.20, .635, s * .112), (.135, .078, .020), 3, 20))
        A = [[(x, y + a * h, s * (z + b * .012)) for a, b in ((-1, -1), (1, -1), (1, 1), (-1, 1))] for x, y, h, z in ((-.36, .745, .045, .110), (-.60, .775, .042, .100), (-.82, .815, .028, .050))]
        o.ajouter("Peinture", PLEIN, *anneaux(A), lisse=35)
        o.ajouter("Metal", (.055, .055, .058), *barre([(-.36, .70, s * .10), (-.80, .79, s * .07)], .013, 8))
        o.ajouter("Metal", CHROME, *barre([(-.625, r + .03, s * .108), (-.455, .70, s * .108)], .013, 8))
        o.ajouter("Metal", (.07, .07, .072), *tour([(.030 + .006 * (k % 2), .022 * k) for k in range(13)], 14, "y", (0, 0, 0)))
        P, N, I, C = o.m["Metal"].pop()                 # ressort, couché le long de l'amortisseur
        b = np.arctan2(.17, .365)
        P = np.stack([P[:, 0] * np.cos(b) + P[:, 1] * np.sin(b), -P[:, 0] * np.sin(b) + P[:, 1] * np.cos(b), P[:, 2]], 1) + [-.59, r + .11, s * .108]
        N = np.stack([N[:, 0] * np.cos(b) + N[:, 1] * np.sin(b), -N[:, 0] * np.sin(b) + N[:, 1] * np.cos(b), N[:, 2]], 1)
        o.m["Metal"].append((P, N, I, C))
        o.ajouter("Metal", (.055, .055, .058), *barre([(-.20, .335, s * .085), (xr, r, s * .085)], .019, 10))
        o.ajouter("Metal", ORANGE_M, *galet((-.80, .74, s * .115), (.028, .021, .034), 2.2, 12))
        o.ajouter("Sombre", PNEU, *barre([(-.06, .30, s * .13), (-.06, .295, s * .235)], .016, 8))
    o.ajouter("Metal", (.055, .055, .058), *barre(courbe([(.36, .72, 0), (.27, .42, 0), (.18, .235, 0), (-.05, .195, 0), (-.24, .25, 0), (-.30, .45, 0), (-.34, .70, 0)], 26), .019, 10))
    o.ajouter("Sombre", PLASTIQUE, *prisme([(-.72, .74), (-.95, .46, .02), (-.965, .465, .02), (-.77, .79)], -.062, .062))
    o.ajouter("Metal", FEU_M, *galet((-.835, .80, 0), (.030, .034, .062), 2.6, 16))
    P, I = boite((0, 0, 0), (.006, .15, .17), .002)      # plaque : lisse
    b = -.62
    o.ajouter("Clair", (.45, .45, .44), np.stack([P[:, 0] * np.cos(b) - P[:, 1] * np.sin(b) - .912, P[:, 0] * np.sin(b) + P[:, 1] * np.cos(b) + .545, P[:, 2]], 1), I)
    # moteur : carters, cylindre à ailettes, culasse, échappement
    o.ajouter("Metal", (.24, .245, .25), *galet((-.02, .335, 0), (.185, .115, .105), 3.2, 26))
    for s in (-1, 1):
        o.ajouter("Metal", (.33, .335, .34), *tour([(.095, 0), (.092, .018), (.070, .026)], 26, "z", (-.085, .335, s * .098)) if s > 0 else tour([(.080, 0), (.078, -.018), (.055, -.026)], 26, "z", (.03, .325, -.098)))
    R = lambda q: np.asarray(q) @ np.array([[np.cos(.28), -np.sin(.28), 0], [np.sin(.28), np.cos(.28), 0], [0, 0, 1]]) + [.085, .425, 0]
    for k in range(9):
        P, I = boite((0, .026 * k, 0), (.155 - .004 * abs(k - 4), .011, .175 - .004 * abs(k - 4)), .003)
        o.ajouter("Metal", (.20, .205, .21), R(P), I)
    P, I = boite((0, .10, 0), (.110, .22, .120), .01)
    o.ajouter("Metal", (.13, .13, .135), R(P), I)
    P, I = boite((0, .262, 0), (.135, .050, .150), .014)
    o.ajouter("Metal", (.30, .305, .31), R(P), I)
    o.ajouter("Metal", CHROME, *barre(courbe([(.20, .60, .04), (.300, .52, .06), (.265, .30, .10), (.12, .205, .125), (-.15, .205, .135), (-.30, .235, .140)], 26), .0185, 10))
    o.ajouter("Metal", CHROME, *barre([(-.28, .232, .140), (-.33, .24, .142), (-.78, .335, .150), (-.86, .352, .151), (-.865, .353, .151)], [.020, .043, .045, .036, .018], 16))
    o.ajouter("Sombre", PLASTIQUE, *prisme([(-.10, .385, .03), (-.60, .365, .04), (-.655, r + .02, .03), (-.60, .245, .04), (-.10, .285, .03)], -.112, -.088, biseau=.006))
    o.ajouter("Metal", ACIER, *barre([(-.10, .235, -.09), (-.15, .035, -.215), (-.19, .030, -.235)], .011, 8))
    o.pencher(np.radians(8.5))


ORANGE_M, FEU_M = (.46, .14, .016), (.30, .010, .008)


def velo(o):
    """Bicyclette de ville à panier, sur sa béquille."""
    r, ar, av, bp = .335, (-.52, .335), (.545, .335), (-.075, .275)
    for x, y in (ar, av):
        a = np.arange(10) * 2 * np.pi / 10
        o.ajouter("Sombre", PNEU, *tour([(r - .020 + .020 * np.cos(k), .020 * np.sin(k)) for k in a], 44, "z", (x, y, 0), ferme=True))
        o.ajouter("Metal", ALU, *tour([(r - .034, -.013), (r - .034, .013), (r - .050, .010), (r - .050, -.010)], 44, "z", (x, y, 0), ferme=True))
        o.ajouter("Metal", ACIER, *tour([(.024, -.045), (.024, -.036), (.012, -.030), (.012, .030), (.024, .036), (.024, .045)], 14, "z", (x, y, 0)))
        for i in range(24):
            b = i * 2 * np.pi / 24
            c = b + (.35 if i % 4 < 2 else -.35)
            o.ajouter("Metal", ACIER, *barre([(x + .022 * np.cos(c), y + .022 * np.sin(c), .036 * (1 if i % 2 else -1)), (x + (r - .046) * np.cos(b), y + (r - .046) * np.sin(b), 0)], .0024, 4))
        garde_boue(o, x, r - .012, .030, (-.1 if x < 0 else .35), (2.95 if x < 0 else 2.75))
    t = lambda *p, e=.0155, c=PLEIN, m="Peinture": o.ajouter(m, c, *barre([(*q, 0) if len(q) == 2 else q for q in p], e, 10))
    selle, tete, bas = (-.235, .735), (.345, .845), (.385, .715)
    t(bp, selle)
    t((-.215, .665), (.352, .815))
    t(bas, bp, e=.018)
    t(tete, bas, e=.021)
    for s in (-1, 1):
        t((*bp, s * .030), (*ar, s * .052), e=.0095)
        t((-.225, .705, s * .018), (*ar, s * .052), e=.0085)
        o.ajouter("Peinture", PLEIN, *barre(courbe([(.388, .700, s * .040), (.440, .52, s * .050), (*av, s * .052)], 10), .0110, 8))
        o.ajouter("Metal", CHROME, *barre(courbe([(.355, .985, 0), (.35, 1.00, s * .10), (.27, 1.015, s * .24), (.16, .985, s * .285)], 12), .0110, 8))
        o.ajouter("Sombre", PNEU, *barre([(.245, 1.012, s * .255), (.150, .982, s * .288)], .0165, 10))
        o.ajouter("Metal", ACIER, *barre([(bp[0], bp[1], s * .055), (bp[0] + s * .118, bp[1] - s * .118, s * .062)], .010, 8))
        o.ajouter("Sombre", PLASTIQUE, *boite((bp[0] + s * .118, bp[1] - s * .118, s * .115), (.085, .024, .080), .006))
        o.ajouter("Metal", ACIER, *barre([(-.52, .345, s * .058), (-.52, .705, s * .055)], .0075, 6))
        o.ajouter("Metal", ACIER, *barre([(-.24, .705, s * .055), (-.78, .705, s * .055)], .0080, 6))
    t(selle, (-.262, .875), e=.0125, c=CHROME, m="Metal")
    t(tete, (.332, .905), (.355, .985), e=.0125, c=CHROME, m="Metal")
    t((.10, .985, .0), (.10, .985, .001), e=.001, c=CHROME, m="Metal")
    A = []
    for x, y, l, h in ((.02, .905, .018, .014), (-.05, .910, .026, .020), (-.16, .905, .050, .026), (-.27, .908, .085, .032), (-.34, .918, .092, .034), (-.38, .925, .070, .022)):
        k = np.arange(14) * 2 * np.pi / 14
        A.append(np.stack([np.full(14, x - .05), y + h * np.sin(k), l * np.cos(k)], 1))
    o.ajouter("Sombre", PLASTIQUE, *anneaux(A), lisse=60)
    o.ajouter("Metal", ACIER, *tour([(.092, .044), (.092, .048), (.070, .048), (.070, .044)], 32, "z", (*bp, 0), ferme=True))
    o.ajouter("Sombre", PLASTIQUE, *prisme([(bp[0] + .10, bp[1] + .085, .04), (ar[0] - .03, ar[1] + .055, .04), (ar[0] - .03, ar[1] - .050, .04), (bp[0] + .10, bp[1] - .095, .04)], .050, .062, biseau=.004))
    for z in (-.055, 0, .055):
        o.ajouter("Metal", ACIER, *barre([(-.28, .705, z), (-.78, .705, z)], .0065, 6))
    o.ajouter("Metal", FEU_M, *boite((-.795, .69, 0), (.02, .05, .09), .006))
    # panier : lattes larges, un fil trop fin s'efface de loin
    y0, y1 = .80, 1.02
    for k in range(5):
        f = k / 4
        y, e = y0 + (y1 - y0) * f, .11 + .028 * f
        z = .145 + .03 * f
        o.ajouter("Metal", (.05, .05, .052), *barre([(.545 - e, y, -z), (.545 + e, y, -z), (.545 + e, y, z), (.545 - e, y, z), (.545 - e, y, -z + .001)], .0062, 5))
    for a in np.linspace(-1, 1, 7):
        for s in (-1, 1):
            o.ajouter("Metal", (.05, .05, .052), *barre([(.545 + s * .11, y0, a * .145), (.545 + s * .138, y1, a * .175)], .0055, 5))
            o.ajouter("Metal", (.05, .05, .052), *barre([(.545 + a * .11, y0, s * .145), (.545 + a * .138, y1, s * .175)], .0055, 5))
        o.ajouter("Metal", (.05, .05, .052), *barre([(.545 - .11, y0, a * .145), (.545 + .11, y0, a * .145)], .0055, 5))
    o.ajouter("Metal", ACIER, *barre([(-.30, .30, -.03), (-.345, .022, -.135), (-.38, .020, -.145)], .009, 6))
    o.pencher(np.radians(6))


# ---------------------------------------------------------------- terrasses et devantures
def carre_rond(d, r):
    return [(-d, -d, r), (d, -d, r), (d, d, r), (-d, d, r)]


def table(o):
    """Table carrée en plastique moulé, 80 cm."""
    o.ajouter("Peinture", PLEIN, *prisme(carre_rond(.40, .055), .705, .732, "y", biseau=.008))
    o.ajouter("Peinture", (.9, .9, .9), *prisme(carre_rond(.365, .05), .655, .708, "y", biseau=.004))
    o.ajouter("Sombre", JOINT, *tour([(.021, .7315), (.021, .7335)], 16))
    for a in (-1, 1):
        for b in (-1, 1):
            A = [[(a * (x + i * e), y, b * (x + j * e)) for i, j in ((-1, -1), (1, -1), (1, .1), (.1, 1), (-1, 1))] for y, x, e in ((.70, .325, .036), (.40, .338, .030), (.02, .352, .022), (0, .352, .024))]
            o.ajouter("Peinture", PLEIN, *anneaux(A), lisse=35)


def chaise(o):
    """Fauteuil de jardin moulé d'une pièce, assise vers +X."""
    A = lambda t: .012 * np.sin(np.pi * t)
    o.ajouter("Peinture", PLEIN, *nappe(lambda u, v: np.stack([-.215 + .455 * u, .425 + .022 * u - .020 * np.sin(np.pi * v) * (1 - .3 * u) - .045 * np.maximum(u - .86, 0) ** 2 * 40 * .1, (v - .5) * (.43 + .03 * u)], 1), 10, 12, .009), lisse=50)
    dos = lambda t, z: np.stack([-.215 - .115 * t - .030 * t ** 2 + .055 * (z / .23) ** 2, .430 + .375 * t, z], 1)
    for z0 in np.linspace(-.165, .165, 7):               # lattes du dossier
        o.ajouter("Peinture", PLEIN, *nappe(lambda u, v, z0=z0: dos(.10 + .74 * u, z0 * (1 + .10 * u) + (v - .5) * .036), 8, 2, .009), lisse=50)
    o.ajouter("Peinture", PLEIN, *nappe(lambda u, v: dos(.80 + .20 * u - .05 * ((v - .5) * 2) ** 2 * u, (v - .5) * .47), 4, 16, .011), lisse=50)
    o.ajouter("Peinture", PLEIN, *nappe(lambda u, v: dos(-.01 + .13 * u, (v - .5) * .44), 3, 14, .011), lisse=50)
    for s in (-1, 1):
        o.ajouter("Peinture", PLEIN, *nappe(lambda u, v, s=s: np.stack([.235 - .50 * u, .645 + .012 * np.sin(np.pi * u) + .015 * u, s * (.262 - .012 * u ** 3) + (v - .5) * .052], 1), 12, 3, .010), lisse=50)
        for q in ([(.232, .640, .262), (.236, .43, .240), (.262, .0, .272)], [(-.262, .655, .250), (-.232, .43, .225), (-.285, .0, .262)]):
            C = courbe([(x, y, s * z) for x, y, z in q], 9)
            A = [[p + [a * .021, 0, s * b * .017] for a, b in ((-1, -1), (1, -1), (1, .2), (.3, 1), (-.3, 1), (-1, .2))] for p in C]
            o.ajouter("Peinture", PLEIN, *anneaux(A), lisse=40)
        o.ajouter("Peinture", PLEIN, *boite((0, .418, s * .218), (.44, .034, .012), .004))


def parasol(o):
    J.parasol(o)


def chevalet(o):
    """Ardoise de trottoir à deux faces, vers +X et -X."""
    b, h, l = np.radians(13), 1.06, .62
    for s in (1, -1):
        g = Piece()
        for z in (-l / 2 + .0225, l / 2 - .0225):
            g.ajouter("Clair", TECK, *boite((0, h / 2, z), (.030, h, .045), .005))
        for y, e in ((h - .025, .05), (.085, .05)):
            g.ajouter("Clair", TECK, *boite((0, y, 0), (.026, e, l - .08), .004))
        g.ajouter("Sombre", JOINT, *boite((0, .585, 0), (.010, .96, l - .08), 0))
        y1, y0 = h - .055, .115
        g.visuel("chevalet", ((.007, y1, l / 2 - .045), (.007, y1, -l / 2 + .045), (.007, y0, -l / 2 + .045), (.007, y0, l / 2 - .045)), dos=s < 0)
        c, q = np.cos(b), np.sin(b)
        for k, liste in g.m.items():
            for P, N, I, C in liste:                   # penché en arrière, puis retourné pour l'autre face
                R = np.array([[c, q, 0], [-q, c, 0], [0, 0, 1]]).T
                P2, N2 = (P - [0, h, 0]) @ R.T + [.012, h * np.cos(b), 0], N @ R.T
                if s < 0:
                    P2, N2 = P2 * [-1, 1, -1], N2 * [-1, 1, -1]
                o.m[k].append((P2, N2, I, C))
    for z in (-.22, .22):
        o.ajouter("Metal", ACIER, *boite((0, h * np.cos(b) - .012, z), (.055, .022, .06), .004))
        o.ajouter("Metal", ACIER, *barre([(-.150, .42, z * 1.33), (.150, .42, z * 1.33)], .0065, 6))
    bas = min(P[:, 1].min() for l_ in o.m.values() for P, *_ in l_)
    o.deplacer((0, -bas, 0))


def portant(o):
    """Portant de robes et de paréos devant une boutique : barre le long de Z."""
    rng = np.random.default_rng(925)
    H, L = 1.62, 1.50
    fer = (.40, .41, .42)
    o.ajouter("Metal", fer, *barre([(0, H, -L / 2), (0, H, L / 2)], .0155, 12))
    for s in (-1, 1):
        z = s * (L / 2 - .02)
        o.ajouter("Metal", fer, *barre([(0, .09, z), (0, H, z)], .0155, 12))
        o.ajouter("Metal", fer, *barre([(-.27, .09, z), (.27, .09, z)], .0155, 10))
        o.ajouter("Sombre", PLASTIQUE, *galet((0, H, s * L / 2), (.022, .022, .022), 2, 10))
        for x in (-.26, .26):
            o.ajouter("Sombre", PNEU, *tour([(.036, -.012), (.036, .012)], 18, "z", (x, .036, z)))
            o.ajouter("Metal", ACIER, *barre([(x, .036, z), (x, .092, z)], .009, 6))
    o.ajouter("Metal", fer, *barre([(0, .09, -L / 2 + .02), (0, .09, L / 2 - .02)], .013, 10))
    vif = [(.50, .025, .05), (.02, .20, .34), (.60, .30, .02), (.62, .61, .57), (.02, .24, .14), (.52, .10, .24), (.05, .05, .16), (.55, .06, .02), (.10, .33, .36), (.30, .04, .24)]
    z = -L / 2 + .11
    while z < L / 2 - .09:
        bas, tour_, couleur, motif = H - rng.uniform(.62, 1.22), rng.uniform(-.12, .12), np.array(vif[rng.integers(len(vif))]), rng.random() < .55
        clair = np.array(vif[rng.integers(len(vif))]) if motif else couleur * .85
        ph, A, C = rng.uniform(0, 6), [], []
        n = 26
        k = np.arange(n) * 2 * np.pi / n
        for t in (0, .03, .08, .16, .28, .42, .58, .72, .86, .97, 1.):
            y = H - .085 - t * (H - .085 - bas)
            l = np.interp(t, [0, .03, .08, .28, .42, 1], [.05, .13, .195, .165, .150, .235])
            e = np.interp(t, [0, .08, .3, 1], [.014, .028, .026, .036])
            pli = 1 + np.interp(t, [.3, 1], [0, .55]) * np.sin(7 * k + ph) * .6
            q = np.c_[l * np.sign(np.cos(k)) * np.abs(np.cos(k)) ** .8, e * np.sin(k) * pli + .010 * t * np.sin(5 * np.cos(k) + ph)]
            c, s = np.cos(tour_), np.sin(tour_)
            A.append(np.stack([q[:, 0] * c - q[:, 1] * s, np.full(n, y), z + q[:, 0] * s + q[:, 1] * c], 1))
            C.append(np.where(((np.floor(t * 9) + np.floor((np.cos(k) + 1) * 3)) % 2 > 0)[:, None], clair, couleur) if motif else np.where(t > .9, clair, couleur) * np.ones((n, 1)))
        P, I = anneaux(A)
        P, N, I = J.lisser(P, I, 60)
        y = (H - .085 - P[:, 1]) / (H - .085 - bas)
        if motif:                                      # grands motifs francs : bandes et fleurs en damier
            u = np.floor(P[:, 0] / .075) + np.floor(P[:, 1] / .085)
            col = np.where((u % 2 > 0)[:, None], clair, couleur)
        else:
            col = np.where((y > .90)[:, None], clair, couleur)
        o.m["Clair"].append((P, N, I, col))
        o.ajouter("Metal", CHROME, *barre(courbe([(0, H - .083, z), (.008, H - .045, z), (.020, H - .004, z), (0, H + .019, z), (-.019, H + .002, z)], 9), .0042, 5))
        z += rng.uniform(.085, .135)


def fruit(o, genre, c, rng):
    """Un fruit posé en c ; rend sa demi-hauteur."""
    a = rng.uniform(0, 6.3)
    m = o.marque()
    f = lambda q: tuple(np.array(q) * rng.uniform(.75, 1.2))
    if genre == "mangue":
        P, I = galet((0, 0, 0), (.060, .044, .046), 2.1, 12)
        r = np.clip((P[:, :1] + .06) / .12, 0, 1)
        o.ajouter("Clair", f((.42, .20, .02)), P, I, lisse=80)
        P, N, I, C = o.m["Clair"][-1]
        o.m["Clair"][-1] = (P, N, I, C * (1 - np.clip(P[:, :1] / .06, 0, 1)) + np.array([.34, .045, .015]) * np.clip(P[:, :1] / .06, 0, 1))
    elif genre == "citron":
        o.ajouter("Clair", f((.10, .22, .015)), *galet((0, 0, 0), (.031, .028, .028), 2, 10), lisse=80)
    elif genre == "tomate":
        o.ajouter("Clair", f((.42, .022, .010)), *galet((0, 0, 0), (.037, .031, .037), 2.2, 12), lisse=80)
    elif genre == "pamplemousse":
        o.ajouter("Clair", f((.34, .33, .04)), *galet((0, 0, 0), (.070, .066, .070), 2.05, 14), lisse=80)
    elif genre == "papaye":
        P, I = galet((0, 0, 0), (.100, .052, .052), 2, 14)
        P = P * np.c_[np.ones(len(P)), 1 + 2.2 * P[:, 0], 1 + 2.2 * P[:, 0]]
        o.ajouter("Clair", f((.36, .24, .015)), P, I, lisse=80)
    elif genre == "banane":                              # main de sept doigts
        for k in range(7):
            b = (k - 3) * .19
            C = courbe([(-.075, .035, 0), (-.03, .005, 0), (.03, .0, 0), (.078, .030, 0)], 6)
            C = np.stack([C[:, 0], C[:, 1], C[:, 2] + (C[:, 0] + .09) * np.sin(b) + k * .008 - .024], 1)
            o.ajouter("Clair", f((.46, .33, .02)), *barre(C, [.007, .0155, .0175, .017, .014, .005], 7), lisse=60)
    elif genre == "ananas":
        P, I = galet((0, 0, 0), (.055, .078, .055), 2.4, 16)
        o.ajouter("Clair", f((.34, .17, .025)), P * (1 + .035 * np.sin(P[:, 1:2] * 220) * np.sin(np.arctan2(P[:, 2:], P[:, :1]) * 9)), I, lisse=30)
        for k in range(16):
            b, h = k * 2.4, .11 - .003 * k
            d = np.array([np.cos(b), 0, np.sin(b)])
            w = np.array([-d[2], 0, d[0]]) * .011
            p = np.array([0, .070, 0]) + d * .012
            q, t = p + d * .030 + [0, h * .6, 0], p + d * (.050 + .02 * (k % 3)) + [0, h, 0]
            o.lames(f((.045, .13, .055)), [p - w, p + w, q + w * .8, q - w * .8, t], [(0, 1, 2), (0, 2, 3), (3, 2, 4)])
    else:                                              # concombre
        o.ajouter("Clair", f((.03, .11, .02)), *barre([(-.10, 0, 0), (-.09, 0, 0), (0, .004, .004), (.09, 0, 0), (.10, 0, 0)], [.008, .019, .022, .019, .008], 9), lisse=60)
    if genre != "ananas":
        o.deplacer(c, a, m)
    else:
        o.deplacer(c, a, m)


def cagette(o, L, l, h, couleur=CAISSE, vide=True):
    """Cagette de bois : fond, quatre montants, lattes. L le long de Z, l le long de X, posée à y = 0."""
    for k in range(5):
        o.ajouter("Clair", tuple(np.array(couleur) * (.9 + .06 * (k % 3))), *boite((0 + (k - 2) * l / 5, .008, 0), (l / 5 - .012, .007, L - .02), .002))
    for a in (-1, 1):
        for b in (-1, 1):
            o.ajouter("Clair", couleur, *boite((a * (l / 2 - .018), h / 2 + .008, b * (L / 2 - .018)), (.022, h + .016, .022), .002))
        n = 2 if h < .16 else 3
        for k in range(n):
            y = .035 + (h - .045) * k / (n - 1)
            c = tuple(np.array(couleur) * (.88 + .1 * ((k + (a > 0)) % 2)))
            o.ajouter("Clair", c, *boite((a * (l / 2 - .004), y, 0), (.007, .042, L), .0015))
            o.ajouter("Clair", c, *boite((0, y, a * (L / 2 - .004)), (l - .014, .042, .007), .0015))


def etal(o):
    """Étal de fruits et légumes : tréteaux, plateau incliné vers +X, huit cagettes garnies."""
    rng = np.random.default_rng(926)
    pente, ybas = np.radians(17), .58
    for z in (-.80, .80):
        for x, y in ((.40, ybas), (-.40, ybas + .245)):
            o.ajouter("Clair", TECK, *boite((x, y / 2, z), (.05, y, .05), .005))
        o.ajouter("Clair", TECK, *barre([(.40, .16, z), (-.40, .16, z)], .018, 4))
    o.ajouter("Clair", TECK, *barre([(-.40, .16, -.80), (-.40, .16, .80)], .018, 4))
    g = Piece()
    g.ajouter("Clair", tuple(np.array(TECK) * 1.2), *boite((0, 0, 0), (.94, .022, 2.02), .004))
    g.ajouter("Clair", TECK, *boite((.468, .035, 0), (.018, .075, 2.02), .004))
    sortes = ["mangue", "citron", "papaye", "tomate", "ananas", "banane", "concombre", "pamplemousse"]
    for k, s in enumerate(sortes):
        x, z = (.225 if k < 4 else -.225), -.755 + .503 * (k % 4)
        m = g.marque()
        cagette(g, .48, .42, .11)
        pas = {"mangue": .098, "citron": .062, "papaye": .130, "tomate": .074, "ananas": .125, "banane": .150, "concombre": .080, "pamplemousse": .138}[s]
        haut = {"mangue": .045, "citron": .030, "papaye": .055, "tomate": .034, "ananas": .078, "banane": .030, "concombre": .024, "pamplemousse": .066}[s]
        for couche in range(1 if s in ("ananas", "pamplemousse", "papaye") else 2):
            r = pas * .5 * couche
            for a in np.arange(-.175 + pas / 2 + r, .18 - pas / 2, pas):
                for b in np.arange(-.205 + pas / 2 + r, .21 - pas / 2, pas):
                    fruit(g, s, (a + rng.normal(0, .006), .05 + haut + couche * haut * 1.35 + rng.uniform(-.004, .008), b + rng.normal(0, .006)), rng)
        g.deplacer((x, .012, z), 0., m)
    c, s = np.cos(pente), np.sin(pente)
    R = np.array([[c, s, 0], [-s, c, 0], [0, 0, 1]])
    for k, l in g.m.items():
        o.m[k] += [(P @ R.T + [0, ybas + .135, 0], N @ R.T, I, C) for P, N, I, C in l]
    for k in range(9):                                 # bâche rayée sur le devant
        z = -.99 + .22 * k
        o.ajouter("Peinture" if k % 2 else "Clair", PLEIN if k % 2 else BLANC, *nappe(lambda u, v, z=z: np.stack([.470 + .012 * np.sin(26 * (z + .22 * v)) * u, ybas - .015 - .36 * u, z + .22 * v], 1), 4, 4, .004), lisse=50)


def palme(o, base, cap, long, montee, chute, couleur, n=13, large=.024):
    """Palme arquée : rachis et deux rangs de folioles."""
    s = np.linspace(0, 1, 12)
    d = np.array([np.cos(cap), 0, np.sin(cap)])
    C = np.asarray(base) + d * (long * s * (1 - .12 * s))[:, None] + np.array([0, 1, 0]) * (montee * s - chute * s ** 2.2)[:, None]
    o.ajouter("Feuille", tuple(np.array(couleur) * [1.5, 1.15, .9]), *barre(C, np.linspace(.0085, .0035, 12), 5), lisse=60)
    cote = np.array([-d[2], 0, d[0]])
    P, I = [], []
    for t in np.linspace(.22, .985, n):
        p = np.array([np.interp(t, s, C[:, k]) for k in range(3)])
        q = np.array([np.interp(min(t + .02, 1), s, C[:, k]) for k in range(3)]) - np.array([np.interp(t - .02, s, C[:, k]) for k in range(3)])
        q /= np.linalg.norm(q)
        l = long * (.34 * np.sin(np.pi * min(.18 + .80 * t, .97)) + .05)
        for k in (-1, 1):
            u = unite(cote * k * (1.05 - .55 * t) + q * (.55 + .7 * t) + [0, .22, 0])
            w = unite(np.cross(u, np.cross(q, u))) * large / 2
            m, f = p + u * l * .45, p + u * l + [0, -.16 * l, 0]
            i = len(P)
            P += [p - w * .5, p + w * .5, m + w + [0, .003, 0], m - w + [0, .003, 0], f]
            I += [(i, i + 1, i + 2), (i, i + 2, i + 3), (i + 3, i + 2, i + 4)]
    c = np.repeat(np.array(couleur)[None] * np.random.default_rng(int(abs(cap) * 1000)).uniform(.75, 1.25, (len(P) // 5, 1)), 5, 0)
    o.lames(c, P, I)


def pot(o, r, h, terre=(.030, .020, .013)):
    o.ajouter("Peinture", PLEIN, *tour([(.70 * r, 0), (.72 * r, .012), (.94 * r, h * .86), (.955 * r, h * .865), (1.03 * r, h * .87), (1.045 * r, h * .885), (1.045 * r, h * .985), (1.02 * r, h), (.93 * r, h), (.91 * r, h * .985),
                                        (.89 * r, h * .86)], 36))
    o.ajouter("Sombre", terre, *tour([(.90 * r, h * .84), (.88 * r, h * .875), (.4 * r, h * .895)], 24))


def pot_palme(o):
    """Palmier en pot, 1,8 m."""
    pot(o, .235, .44)
    rng = np.random.default_rng(927)
    for k in range(5):
        a = k * 2.51
        p = np.array([.045 * np.cos(a), .36, .045 * np.sin(a)])
        q = p + [.05 * np.cos(a), .42 + .12 * (k % 3), .05 * np.sin(a)]
        o.ajouter("Feuille", (.11, .15, .035), *barre(courbe([p, (p + q) / 2 + [.008, 0, .006], q], 6), [.016, .014, .013, .012, .011, .010], 8), lisse=60)
        for j in range(3):
            palme(o, q, a + (j - 1) * 1.15 + rng.uniform(-.25, .25), rng.uniform(.58, .78), rng.uniform(.52, .74), rng.uniform(.28, .56), np.array((.050, .135, .024)) * rng.uniform(.85, 1.2))
    palme(o, (0, .80, 0), 1.0, .62, .95, .22, (.075, .170, .030))


def jardiniere(o):
    """Bac de béton fleuri, 1,3 m, long côté le long de Z."""
    L, l, h = 1.30, .48, .46
    b = tuple(np.array(BETON) * 1.05)
    e = .055
    for a in (-1, 1):
        o.ajouter("Clair", b, *boite((a * (l / 2 - e / 2), h / 2 + .03, 0), (e, h, L), .012))
        o.ajouter("Clair", b, *boite((0, h / 2 + .03, a * (L / 2 - e / 2)), (l - e, h - .004, e), .010))
        o.ajouter("Clair", tuple(np.array(BETON) * .8), *boite((0, .02, a * (L / 2 - .16)), (l - .08, .04, .14), .008))
        for z in (-.31, 0, .31):                       # cannelures
            o.ajouter("Clair", tuple(np.array(BETON) * .9), *boite((a * (l / 2 + .004), h / 2 + .02, z), (.012, h * .62, .24), .005))
    o.ajouter("Clair", b, *boite((0, .06, 0), (l - .02, .05, L - .02), 0))
    o.ajouter("Sombre", (.032, .021, .014), *boite((0, h - .035, 0), (l - 2 * e + .02, .04, L - 2 * e + .02), .01))
    rng = np.random.default_rng(928)
    P, I, C, F, G = [], [], [], [], []
    touffes = [(z, rng.uniform(-.04, .04), rng.uniform(.17, .25), rng.uniform(.22, .36)) for z in np.linspace(-.50, .50, 6)]
    for z0, x0, r, ht in touffes:
        for k in range(5):                             # tiges
            a = rng.uniform(0, 6.3)
            o.ajouter("Feuille", (.07, .055, .025), *barre([(x0, h - .02, z0), (x0 + r * .6 * np.cos(a), h + ht * .75, z0 + r * .6 * np.sin(a))], [.007, .004], 5))
        for k in range(125):
            d = unite(rng.normal(size=3) * [1, .9, 1])
            d[1] = abs(d[1]) if rng.random() < .85 else -.35 * abs(d[1])
            p = np.array([x0, h + ht * .42, z0]) + d * np.array([r, ht * .62, r]) * rng.uniform(.72, 1.08)
            n = unite(d + rng.normal(0, .55, 3))
            t = unite(np.cross(n, rng.normal(size=3)))
            w = np.cross(n, t)
            g, q = rng.uniform(.030, .048), rng.uniform(.012, .019)
            i = len(P)
            P += [p - t * g, p + w * q, p + t * g - n * .008, p - w * q, p + n * .004]
            I += [(i, i + 1, i + 4), (i + 1, i + 2, i + 4), (i + 2, i + 3, i + 4), (i + 3, i, i + 4)]
            C += [np.array((.038, .105, .018)) * rng.uniform(.6, 1.5) * [rng.uniform(.8, 1.5), 1, 1]] * 5
        for k in range(17):                            # fleurs, vers le haut et vers la rue
            d = unite(np.array([rng.normal(), abs(rng.normal()) + .5, rng.normal()]))
            p = np.array([x0, h + ht * .42, z0]) + d * np.array([r, ht * .62, r]) * 1.10
            u = unite(np.cross(d, rng.normal(size=3)))
            v = np.cross(d, u)
            R = rng.uniform(.022, .032)
            i = len(F)
            F.append(p - d * .006)
            for j in range(10):
                a = j * np.pi / 5
                F.append(p + (u * np.cos(a) + v * np.sin(a)) * R * (1 if j % 2 else .45) + d * (.008 if j % 2 else 0))
            G += [(i, i + 1 + j, i + 1 + (j + 1) % 10) for j in range(10)]
    P, I = np.array(P), np.array(I)
    # le milieu d'une feuille est un sommet de plus : la normale suit la nervure
    o.lames(np.array(C), P, I)
    o.lames((.95, .95, .95), F, G, "Peinture")


# ---------------------------------------------------------------- encombrement utile
def bac_roulant(o):
    """Bac à ordures de 240 litres, deux roues, ouverture vers +X."""
    gris = (.045, .049, .054)

    def rect(x0, x1, z, r, y, n=5):
        c = J.contour([(x0, -z, r), (x1, -z, r), (x1, z, r), (x0, z, r)], .03)
        return np.stack([c[:, 0], np.full(len(c), y), c[:, 1]], 1)
    A = [rect(-.215, .255, .235, .05, .035), rect(-.225, .265, .240, .05, .055), rect(-.270, .315, .268, .05, .60), rect(-.305, .345, .283, .05, .955)]
    n = min(map(len, A))
    o.ajouter("Clair", gris, *anneaux([a[np.linspace(0, len(a) - 1, n).round().astype(int)] for a in A]), lisse=35)
    A = [rect(-.330, .370, .296, .05, .935), rect(-.333, .373, .299, .05, .945), rect(-.333, .373, .299, .05, .985), rect(-.325, .365, .291, .05, .992)]
    n = min(map(len, A))
    o.ajouter("Clair", gris, *anneaux([a[np.linspace(0, len(a) - 1, n).round().astype(int)] for a in A]), lisse=35)
    for z in (-.15, 0, .15):                           # nervures de face
        P, I = boite((0, 0, 0), (.016, .50, .030), .006)
        o.ajouter("Clair", gris, P + np.c_[.320 + (P[:, 1] + .02) * .072, np.full(len(P), .53), np.full(len(P), z)], I)
    couv = lambda u, v: np.stack([-.345 + .735 * u, 1.006 + .052 * np.sin(np.pi * np.clip(u * .92 + .10, 0, 1)) ** .8 * (1 - .45 * (2 * v - 1) ** 4) - .02 * u, (v - .5) * .618], 1)
    o.ajouter("Peinture", PLEIN, *nappe(couv, 14, 14, .010), lisse=50)
    for s in (-1, 1):
        o.ajouter("Peinture", (.9, .9, .9), *nappe(lambda u, v, s=s: np.stack([-.345 + .735 * u, 1.010 - .034 * v - .02 * u, np.full_like(u, s * .309)], 1), 10, 2, .008), lisse=50)
    o.ajouter("Peinture", (.9, .9, .9), *nappe(lambda u, v: np.stack([np.full_like(u, .388), .995 - .036 * v, (u - .5) * .61], 1), 10, 2, .008), lisse=50)
    o.ajouter("Peinture", PLEIN, *boite((.402, .972, 0), (.028, .020, .20), .006))
    o.ajouter("Clair", gris, *barre([(-.405, .985, -.20), (-.405, .985, .20)], .0165, 10))
    for z in (-.20, 0, .20):
        o.ajouter("Clair", gris, *prisme([(-.31, .93, .01), (-.31, 1.00, .01), (-.42, 1.00, .015), (-.42, .968, .015)], z - .018, z + .018, biseau=.004))
    for s in (-1, 1):
        o.ajouter("Sombre", PNEU, *tour([(.096, -.024), (.100, -.015), (.100, .015), (.096, .024), (.060, .024), (.060, -.024)], 28, "z", (-.245, .100, s * .285), ferme=True))
        o.ajouter("Clair", (.10, .10, .105), *tour([(.062, -.016), (.062, .014), (.024, .020), (.024, .026)], 22, "z", (-.245, .100, s * .285)))
    o.ajouter("Metal", ACIER, *barre([(-.245, .100, -.29), (-.245, .100, .29)], .012, 8))
    o.ajouter("Clair", gris, *boite((.235, .02, 0), (.06, .04, .40), .008))
    o.ajouter("Clair", (.60, .60, .57), *boite((.342, .845, .0), (.004, .075, .13), .001))


def coffret(o):
    """Coffret électrique ou télécom en polyester, sur socle de béton, porte vers +X."""
    L, l, H, s = .82, .32, 1.02, .14
    o.ajouter("Clair", BETON, *boite((0, s / 2, 0), (l + .10, s, L + .10), .014))
    o.ajouter("Peinture", PLEIN, *boite((0, s + H / 2, 0), (l, H, L), .012))
    P, I = prisme([(-l / 2 - .03, s + H - .004), (l / 2 + .035, s + H - .004), (l / 2 + .035, s + H + .018), (0, s + H + .050), (-l / 2 - .03, s + H + .018)], -L / 2 - .03, L / 2 + .03, biseau=.006)
    o.ajouter("Peinture", (.95, .95, .95), P, I)
    x = l / 2
    for z, w in ((-L / 4, L / 2 - .035), (L / 4, L / 2 - .035)):
        o.ajouter("Peinture", (.97, .97, .97), *boite((x + .004, s + H / 2, z), (.018, H - .07, w), .006))
        for k in range(4):                             # nervures
            o.ajouter("Peinture", (.92, .92, .92), *boite((x + .014, s + H * .46, z + (k - 1.5) * .082), (.008, H * .50, .030), .003))
        for k in range(5):                             # ouïes
            P, I = boite((0, 0, 0), (.014, .012, w - .14), .003)
            o.ajouter("Sombre", JOINT, P + [x + .010, s + H * .80 + .024 * k, z], I)
            P, I = prisme([(x + .012, s + H * .80 + .024 * k + .016), (x + .026, s + H * .80 + .024 * k + .004), (x + .012, s + H * .80 + .024 * k + .004)], z - (w - .13) / 2, z + (w - .13) / 2)
            o.ajouter("Peinture", (.95, .95, .95), P, I)
        for y in (.14, .86):
            o.ajouter("Metal", ACIER, *barre([(x + .012, s + H * y - .035, z + np.sign(z) * (w / 2 + .008)), (x + .012, s + H * y + .035, z + np.sign(z) * (w / 2 + .008))], .008, 8))
    o.ajouter("Sombre", JOINT, *boite((x + .003, s + H / 2, 0), (.010, H - .08, .010), 0))
    o.ajouter("Metal", ACIER, *boite((x + .018, s + H * .50, -.055), (.016, .085, .035), .005))
    o.ajouter("Metal", ACIER, *barre([(x + .028, s + H * .50 + .015, -.055), (x + .034, s + H * .50 - .055, -.055)], .008, 8))
    y, q = s + H * .60, .052                           # triangle de danger
    o.ajouter("Clair", (.62, .40, .015), *prisme([(z, v) for z, v in ((.22 - q, y), (.22 + q, y), (.22, y + 1.72 * q))], x + .017, x + .0195, "x"))
    o.ajouter("Sombre", JOINT, *prisme([(.214, y + .052), (.226, y + .052), (.223, y + .022), (.229, y + .022), (.217, y + .006), (.219, y + .018), (.212, y + .018)], x + .0195, x + .021, "x"))


def borne_incendie(o):
    """Poteau d'incendie rouge : fût, tête droite à chapeau plat, prise de 100 vers +X, deux de 65 vers +Z et -Z."""
    r = (.33, .012, .010)
    o.ajouter("Clair", BETON, *boite((0, .025, 0), (.50, .05, .50), .012))
    o.ajouter("Clair", r, *tour([(.155, .05), (.160, .056), (.160, .076), (.155, .082), (.106, .088), (.100, .10), (.100, .515), (.106, .525), (.150, .535), (.154, .545), (.154, .565), (.150, .575), (.128, .585), (.128, .905),
                                 (.150, .915), (.156, .925), (.156, .955), (.150, .967), (.100, .985), (.040, .994), (.036, .998)], 36))
    for k in range(8):
        a = k * np.pi / 4 + .2
        boulon(o, .132 * np.cos(a), .078, .132 * np.sin(a), r=.011, h=.016)
        boulon(o, .137 * np.cos(a), .563, .137 * np.sin(a), r=.009, h=.020)
    for d, R in (((1, 0, 0), .064), ((0, 0, 1), .046), ((0, 0, -1), .046)):
        axe, s = ("x", 1) if d[0] else ("z", d[2])
        c = np.array(d) * .115 + [0, .745, 0]
        o.ajouter("Clair", r, *tour([(R * 1.10, 0), (R * 1.10, s * .035), (R * .95, s * .040)], 28, axe, c))
        o.ajouter("Metal", (.42, .43, .43), *tour([(R, s * .034), (R * 1.16, s * .040), (R * 1.16, s * .074), (R * 1.02, s * .084), (.018, s * .088), (.018, s * .106), (.014, s * .110)], 28, axe, c))
        for k in (0, np.pi):                           # oreilles du bouchon
            q = np.array([0, np.cos(k), 0]) * R * 1.24 + c + np.array(d) * .058
            o.ajouter("Metal", (.42, .43, .43), *boite(q, (.026, .032, .026), .006))
    o.ajouter("Metal", (.42, .43, .43), *boite((0, 1.006, 0), (.034, .034, .034), .004))
    o.ajouter("Clair", BLANC, *tour([(.1015, .30), (.1025, .302), (.1025, .37), (.1015, .372)], 36))


def potelet(o):
    """Potelet de trottoir à boule, 1 m."""
    o.ajouter("Peinture", PLEIN, *tour([(.075, 0), (.075, .010), (.062, .022), (.050, .040), (.040, .050), (.038, .06), (.038, .865), (.044, .872), (.044, .888), (.030, .895), (.028, .905), (.040, .922), (.049, .950), (.049, .968),
                                        (.040, .994), (.022, 1.010), (.006, 1.014)], 28))
    o.ajouter("Clair", (.62, .62, .59), *tour([(.0385, .760), (.0392, .762), (.0392, .815), (.0385, .817)], 28))


def disque_visuel(o, genre, r, x, y, n=48):
    a = np.arange(n) * 2 * np.pi / n
    u, v = np.r_[.5, .5 - .5 * np.cos(a)], np.r_[.5, .5 - .5 * np.sin(a)]                       # la gauche, vue de face, est du côté +Z
    P = np.c_[np.full(n + 1, x), y + (.5 - v) * 2 * r, (.5 - u) * 2 * r]
    i = np.arange(n)
    I = np.stack([0 * i, i + 1, (i + 1) % n + 1], 1)
    f = np.cross(P[I[0, 1]] - P[I[0, 0]], P[I[0, 2]] - P[I[0, 0]])
    o.poser_visuel(genre, P, np.tile([1., 0, 0], (n + 1, 1)), I if f[0] > 0 else I[:, ::-1], u, v)


def signal_rond(o):
    """Panneau rond de 65 cm : limite 30, stationnement interdit, contournement par la droite, ne pas tourner à gauche."""
    y = 2.32
    J.poteau_de_panneau(o, 2.62)
    o.ajouter("Metal", ACIER, *tour([(.315, .034), (.325, .040), (.325, .052), (.318, .057)], 48, "x", (0, y, 0)))
    disque_visuel(o, "rond", .318, .0575, y)
    for h in (-.13, .13):
        o.ajouter("Metal", ACIER, *boite((.012, y + h, 0), (.06, .035, .34), .006))


def signal_carre(o):
    """Panneau carré de 60 cm : stationnement, impasse, arrêt d'autocar, sens unique."""
    y, c = 2.32, .30
    J.poteau_de_panneau(o, 2.62)
    J.plaque(o, [(-c, y - c, .03), (c, y - c, .03), (c, y + c, .03), (-c, y + c, .03)], .034, ACIER, .020, "Metal")
    q = J.contour([(-c + .004, -c + .004, .028), (c - .004, -c + .004, .028), (c - .004, c - .004, .028), (-c + .004, c - .004, .028)])
    P = np.r_[[[.0545, y, 0]], np.c_[np.full(len(q), .0545), y + q[:, 1], q[:, 0]]]
    i = np.arange(len(q))
    I = np.stack([0 * i, i + 1, (i + 1) % len(q) + 1], 1)
    f = np.cross(P[1] - P[0], P[2] - P[0])
    o.poser_visuel("carre", P, np.tile([1., 0, 0], (len(P), 1)), I if f[0] > 0 else I[:, ::-1], .5 - P[:, 2] / (2 * c), .5 - (P[:, 1] - y) / (2 * c))
    for h in (-.13, .13):
        o.ajouter("Metal", ACIER, *boite((.012, y + h, 0), (.06, .035, .34), .006))


def signal_cedez(o):
    """Cédez le passage : triangle pointe en bas, 80 cm."""
    y, a = 2.38, .40
    J.poteau_de_panneau(o, 2.62)
    t = lambda k, r: [(-a * k, y + .30 * k - .07 * (1 - k), r), (a * k, y + .30 * k - .07 * (1 - k), r), (0, y - .40 * k - .07 * (1 - k), r)]
    J.plaque(o, t(1., .045), .034, ACIER, .016, "Metal")
    J.plaque(o, t(.992, .043), .050, (.52, .010, .012), .002)
    J.plaque(o, t(.70, .025), .052, BLANC, .002)
    for h in (-.02, .18):
        o.ajouter("Metal", ACIER, *boite((.012, y + h, 0), (.06, .035, .30), .006))


def transformateur(o):
    """Transformateur de quartier accroché en haut d'un poteau de béton placé à l'origine ; cuve vers +X."""
    g = (.30, .315, .31)
    x, y0, y1 = .50, 5.55, 6.55
    A = J.contour([(-.24, -.31, .10), (.24, -.31, .10), (.24, .31, .10), (-.24, .31, .10)], .03)
    o.ajouter("Clair", g, *anneaux([np.stack([A[:, 0] * k + x, np.full(len(A), y), A[:, 1] * k], 1) for k, y in ((.94, y0), (1., y0 + .02), (1., y1 - .06), (1.05, y1 - .055), (1.05, y1 - .01), (1.02, y1))]), lisse=35)
    for s in (-1, 1):                                  # ailettes de refroidissement
        for k in range(8):
            o.ajouter("Clair", g, *boite((x - .175 + .05 * k, (y0 + y1) / 2 - .05, s * .375), (.016, .66, .13), .003))
        o.ajouter("Clair", g, *boite((x, y0 + .16, s * .335), (.40, .045, .05), .008))
        o.ajouter("Clair", g, *boite((x, y1 - .22, s * .335), (.40, .045, .05), .008))
    for k in range(6):
        o.ajouter("Clair", g, *boite((x + .285, (y0 + y1) / 2 - .05, -.20 + .08 * k), (.10, .62, .016), .003))
    for z in (-.20, 0, .20):                           # traversées haute tension
        o.ajouter("Clair", (.30, .13, .07), *tour([(.030, 0), (.034, .03)] + [q for k in range(5) for q in ((.055, .045 + .042 * k), (.026, .062 + .042 * k))] + [(.022, .27), (.012, .28)], 16, "y", (x - .04, y1, z)))
        o.ajouter("Metal", CHROME, *barre([(x - .04, y1 + .27, z), (x - .04, y1 + .33, z)], .010, 6))
        o.ajouter("Sombre", JOINT, *barre(courbe([(x - .04, y1 + .33, z), (x - .15, y1 + .85, z * 1.2), (.14, 8.60, z * 1.6)], 10), .0085, 5))
    for z in (-.12, -.04, .04, .12):
        o.ajouter("Clair", (.45, .44, .40), *tour([(.024, 0), (.034, .02), (.020, .035), (.030, .055), (.018, .08)], 12, "y", (x + .15, y1, z)))
    o.ajouter("Sombre", JOINT, *barre(courbe([(x + .15, y1 + .08, .04), (x + .05, y1 + .20, .28), (.16, y1 + .05, .22), (.13, 6.0, .16), (.15, .9, .165)], 26), .021, 8))
    for y in (y0 + .16, y1 - .20):                     # consoles et colliers
        o.ajouter("Metal", ACIER, *boite((.19, y, 0), (.14, .07, .30), .008))
        for s in (-1, 1):
            o.ajouter("Metal", ACIER, *boite((-.01, y, s * .165), (.36, .06, .012), .003))
        o.ajouter("Metal", ACIER, *boite((-.165, y, 0), (.014, .06, .34), .003))
    o.ajouter("Metal", ACIER, *prisme([(.14, y0 - .30), (.18, y0 - .30), (.70, y0 - .035), (.70, y0 - .005), (.14, y0 - .005)], -.03, .03, biseau=.004))
    o.ajouter("Clair", (.62, .40, .015), *prisme([(z, v) for z, v in ((-.09, 2.40), (.09, 2.40), (0, 2.56))], .1405, .1435, "x"))
    o.ajouter("Peinture", PLEIN, *boite((.215, 1.35, 0), (.16, .52, .34), .010))          # coffret de coupure au pied
    o.ajouter("Metal", ACIER, *boite((.300, 1.36, -.10), (.02, .08, .03), .005))


def cagettes(o):
    """Palette de bois et cagettes empilées, l'arrière d'un marché."""
    rng = np.random.default_rng(929)
    b = np.array(CAISSE) * .72
    for x in (-.35, 0, .35):
        for z in (-.53, 0, .53):
            o.ajouter("Clair", tuple(b * .85), *boite((x, .061, z), (.10, .078, .145), .004))
        o.ajouter("Clair", tuple(b), *boite((x, .011, 0), (.10, .022, 1.20), .003))
        o.ajouter("Clair", tuple(b * .95), *boite((x, .111, 0), (.10, .022, 1.20), .003))
    for k in range(7):
        o.ajouter("Clair", tuple(b * rng.uniform(.8, 1.15)), *boite((0, .133, -.55 + .1833 * k), (.80, .022, .115), .003))
    for i, (x, z, n) in enumerate(((-.20, -.30, 4), (.205, -.29, 3), (-.195, .29, 5), (.20, .31, 2))):
        for k in range(n):
            m = o.marque()
            cagette(o, .56, .37, .15, tuple(np.array(CAISSE) * rng.uniform(.72, 1.15)))
            o.deplacer((x + rng.normal(0, .010), .146 + .170 * k, z + rng.normal(0, .010)), rng.normal(0, .04), m)
    m = o.marque()                                     # une cagette posée de travers, à côté
    cagette(o, .56, .37, .15, CAISSE)
    o.deplacer((.66, .002, -.16), .5, m)


# nom : (fonction, palette de la peinture, dimensions visées x, y, z, distance d'effacement m)
MODELES = {
    "panneau_moyen": (panneau_moyen, "cadre", (None, 2.95, 2.66), 900.), "panneau_grand": (panneau_grand, "cadre", (None, 5.4, 4.03), 1500.), "panneau_mur": (panneau_mur, "cadre", (None, 3.02, 4.17), 1200.),
    "banderole": (banderole, None, (None, None, 4.75), 700.), "oriflamme": (oriflamme, None, (.97, None, None), 600.), "scooter": (scooter, "deux_roues", (1.9, 1.15, .7), 350.), "moto": (moto, "deux_roues", (1.93, None, None), 350.),
    "velo": (velo, "deux_roues", (1.75, 1.05, None), 220.), "table": (table, "table", (.8, .73, .8), 220.), "chaise": (chaise, "chaise", (None, .83, .57), 220.), "parasol": (parasol, "toile", (2.8, 2.5, 2.8), 500.),
    "chevalet": (chevalet, None, (.53, 1.04, .62), 220.), "portant": (portant, None, (None, 1.64, 1.54), 250.), "etal": (etal, "toile", (None, 1.14, 2.02), 300.), "pot_palme": (pot_palme, "pot", (None, None, None), 300.),
    "jardiniere": (jardiniere, "fleur", (None, None, None), 300.), "bac_roulant": (bac_roulant, "couvercle", (.84, 1.06, .63), 300.), "coffret": (coffret, "coffret", (.42, 1.21, .92), 300.), "borne_incendie": (borne_incendie, None, (.5, None, .5), 250.),
    "potelet": (potelet, "potelet", (.15, 1.01, .15), 220.), "signal_rond": (signal_rond, None, (None, 2.65, .65), 350.), "signal_carre": (signal_carre, None, (None, 2.62, .6), 350.), "signal_cedez": (signal_cedez, None, (None, 2.68, None), 350.),
    "transformateur": (transformateur, "coffret", (None, None, None), 700.), "cagettes": (cagettes, None, (None, 1.02, 1.2), 250.),
}
J.OBJETS = {n: ("rue", f, (), d, [{"couleur": list(c), "poids": 1} for c in PALETTES[p][1]] if p else []) for n, (f, p, d, _) in MODELES.items()}


# ---------------------------------------------------------------- finition, contrôle, planche
def fabriquer(nom):
    """Cuit l'occultation et écrit une seule partie : la matière de chaque sommet est dans son UV."""
    fonction, palette, vise, loin = MODELES[nom]
    o = Piece(palette)
    fonction(o)
    assert not o.m["Lampe"], nom
    maxi = max(.25, np.ptp(np.concatenate([P for l in o.m.values() for P, *_ in l]), axis=0).max() / 8) if nom != "jardiniere" else .09          # grands côtés nus : l'ombre cuite se voit
    P, N, I, C, UV, n = [], [], [], [], [], 0
    for mat in GENRES:
        for p, nn, i, c in o.m[mat]:
            p, nn, i, c = J.affiner(p, nn, i, np.array(c, "f8"), maxi)
            uv = c[:, :2] if mat == "Visuel" else np.tile([-1. - GENRES.index(mat), RANG[palette] + .5 if mat == "Peinture" else .5], (len(p), 1))
            P.append(p); N.append(unite(nn)); I.append(i + n); UV.append(uv); C.append(np.ones_like(p) if mat == "Visuel" else c)
            n += len(p)
    P, N, I, C, UV = map(np.concatenate, (P, N, I, C, UV))
    a = J.voisinage(P, N, J.occultation(P, N, P[I], True))
    partie = {"nom": "Rue", "sommets": P, "triangles": I, "normales": N, "uv": UV, "rugosite": .5, "couleurs": np.round(np.c_[np.clip(C, 0, 1), a] * 255).astype("u1")}
    ecrire_glb(SORTIE / f"{nom}.glb", [partie])
    return {"nom": nom, "fichier": f"{nom}.glb", "famille": "rue", "vise_m": vise, "teintes": J.OBJETS[nom][4], "distance_m": loin, "palette": palette, "licence": J.LICENCE,
            "dimensions_m": np.round(np.ptp(P, axis=0), 3).tolist(), "bas_m": round(float(P[:, 1].min()), 3), "emprise_m": np.round([P[:, 0].min(), P[:, 0].max(), P[:, 2].min(), P[:, 2].max()], 3).tolist(),
            "triangles": len(I), "matieres": [m for m in GENRES if o.m[m]]}


def fiches():
    return json.loads((SORTIE / "rue_mobilier.json").read_text(encoding="utf-8"))["objets"]


def produire():
    SORTIE.mkdir(parents=True, exist_ok=True)
    noms = list(MODELES)
    r = [fabriquer(noms[-1])]                           # le premier compile les noyaux
    with ProcessPoolExecutor(3) as ex:
        r = [*ex.map(fabriquer, noms[:-1]), *r]
    doc = {"unites": "mètres, Y vers le haut (glTF), face vers +X ; origine au sol", "proportions": "objets courants, écrites de mémoire, non mesurées sur place", "genres": GENRES,
           "palettes": [{"nom": n, "rugosite": q, "couleurs": c} for n, (q, c) in PALETTES.items()], "cases": {g: [list(q) for q in U.cases(g)] for g in U.CASES}, "cote": U.COTE, "objets": r}
    (SORTIE / "rue_mobilier.json").write_text(json.dumps(doc, indent=1, ensure_ascii=False), encoding="utf-8")
    for f in r:
        x, y, z = f["dimensions_m"]
        print(f"{f['nom']:16} {x:5.2f} x {z:5.2f} x {y:5.2f} m {f['triangles']:6} tri  bas {f['bas_m']:+.3f}")


def lire(nom):
    """Comme J.lire, pour la matière unique : couleurs des visuels prises dans la planche, le reste rangé sous les matières de 77_objets.py."""
    global VISUELS
    b = (SORTIE / f"{nom}.glb").read_bytes()
    n = int.from_bytes(b[12:16], "little")
    d, donnees = json.loads(b[20:20 + n]), b[28 + n:]
    p = d["meshes"][0]["primitives"][0]
    x = {k: m74.accesseur(d, donnees, i).astype("f8") for k, i in p["attributes"].items()}
    I = m74.accesseur(d, donnees, p["indices"]).astype("i8").reshape(-1, 3)
    P, N, C, UV = x["POSITION"], x["NORMAL"], x["COLOR_0"] / 255., x["TEXCOORD_0"]
    r, genre = [], np.where(UV[:, 0] < 0, -UV[:, 0].round() - 1, 6).astype(int)
    for g in np.unique(genre):
        i = I[genre[I[:, 0]] == g]
        if g < 6:
            k = [0, 1, 2, 3, 4, 4][g]
            r.append((i, np.c_[P, N, C, np.full(len(P), k)]))
            continue
        q, nn, i, c = J.affiner(P, N, i, np.c_[UV, C[:, 3]], .02 if np.ptp(P[:, 2]) > 1.5 else .008)
        im = np.asarray(Image.open(SORTIE / "T_Rue_Visuels.png").convert("RGB"))
        k = (c[:, 0] // 2).astype(int)
        cases = [U.cases(n)[2 % len(U.cases(n))] for n in U.CASES]
        dos = c[:, 1] >= 2
        B = np.array([cases[a] for a in k])
        X, Y = B[:, 0] + (c[:, 0] % 2) * (B[:, 2] - B[:, 0]), B[:, 1] + (c[:, 1] % 2) * (B[:, 3] - B[:, 1])
        t = im[np.clip(Y, 0, U.COTE - 1).astype(int), np.clip(X, 0, U.COTE - 1).astype(int)] / 255.
        r.append((i, np.c_[q, nn, np.where(t <= .04045, t / 12.92, ((t + .055) / 1.055) ** 2.4), c[:, 2], np.full(len(q), 4)]))
    return r


J.lire = lire


def fautes_de(f):
    return J.fautes_de(f | {"matieres": []})


def controler():
    l = fiches()
    with ProcessPoolExecutor(3) as ex:
        fautes = {f["nom"]: r for f, r in zip(l, ex.map(fautes_de, l)) if r}
    print(len(l), "modèles contrôlés,", sum(f["triangles"] for f in l), "triangles ; défauts :", json.dumps(fautes, ensure_ascii=False, indent=1) if fautes else "aucun")


def vignette(f):
    return J.vignette(f)


def planche():
    l = [f for f in fiches() if not (n := [a.split("=")[1] for a in sys.argv if a.startswith("--noms=")]) or f["nom"] in n[0].split(",")]
    with ProcessPoolExecutor(3) as ex:
        images = list(ex.map(vignette, l))
    col = 3
    for k in range(0, len(images), 9):
        lot = images[k:k + 9]
        page = Image.new("RGB", (col * 640, -(-len(lot) // col) * 480), (255, 255, 255))
        for i, im in enumerate(lot):
            page.paste(im, (i % col * 640, i // col * 480))
        J.PLANCHE.parent.mkdir(parents=True, exist_ok=True)
        page.save(J.PLANCHE.with_name(f"rue_mobilier_{k // 9}.jpg"), quality=90)
        print(J.PLANCHE.with_name(f"rue_mobilier_{k // 9}.jpg"))


def visuels():
    U.visuels()


if __name__ == "__main__":
    for etape in [a for a in sys.argv[1:] if not a.startswith("--")] or ["visuels", "produire", "controler", "planche"]:
        globals()[etape]()
