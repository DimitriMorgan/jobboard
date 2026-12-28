"""Modèles des quais, des bateaux, des cours et des parcs, en géométrie pleine. Où ils vont : 94b_jardin_poser.py.

Mêmes outils, mêmes matières et mêmes couleurs de sommets que 77_objets.py ; plantes comme dans 75_arbres_tahiti.py. Les proportions sont celles d'objets
courants, écrites DE MÉMOIRE et regardées à l'œil sur les vues de rue libres de 2019 et 2025 : rien n'est mesuré, rien n'est copié. Ni nom, ni marque, ni immatriculation.
Repère : Y vers le haut, avant vers +X. Ce qui se pose au bord d'un quai a son origine sur l'arête, l'eau vers +X.
Sorties : produits/modeles/jardin/*.glb et jardin.json
Usage : python scripts/94_jardin.py [produire] [controler] [planche] [nom de modèle...]
"""
import importlib
import json
import sys
from concurrent.futures import ProcessPoolExecutor

import numpy as np

from commun import PRODUITS
from maillage import ecrire_glb

O = importlib.import_module("77_objets")
A = importlib.import_module("75_arbres_tahiti")
boite, prisme, tour, barre, courbe, galet, anneaux, suite, unite = O.boite, O.prisme, O.tour, O.barre, O.courbe, O.galet, O.anneaux, O.suite, O.unite
O.SORTIE = A.SORTIE = SORTIE = PRODUITS / "modeles" / "jardin"
PLANCHE = SORTIE / "planche.png"
BLANC, ACIER, CHROME, ALU, PLEIN, PNEU, PLASTIQUE, VITRE, TECK = O.BLANC, O.ACIER, O.CHROME, O.ALU, O.PLEIN, O.PNEU, O.PLASTIQUE, O.VITRE, O.TECK
ROUILLE, FONTE, CORDE, BETON, TERRE_CUITE, TERREAU = (.115, .045, .020), (.022, .022, .024), (.42, .38, .30), (.36, .345, .315), (.33, .115, .050), (.035, .024, .016)
VERT, BLEU, ROUGE, ORANGE, JAUNE = (.02, .11, .05), (.02, .10, .28), (.42, .018, .014), (.62, .16, .015), (.58, .38, .02)


# ---------------------------------------------------------------- outils
def tore(c, r, e, axe="y", cotes=20, tubes=8, secteur=None):
    """Anneau. secteur : (début, fin) en radians ; chaque bout est alors fermé."""
    if secteur is None:
        a = np.arange(tubes) * 2 * np.pi / tubes
        return tour(np.c_[r + e * np.cos(a), e * np.sin(a)], cotes, axe, c, ferme=True)
    a = np.linspace(*secteur, max(3, int(cotes * abs(secteur[1] - secteur[0]) / 6.28)))
    p = {"x": (0 * a, np.cos(a), np.sin(a)), "y": (np.cos(a), 0 * a, np.sin(a)), "z": (np.cos(a), np.sin(a), 0 * a)}[axe]
    return barre(np.array(c) + r * np.stack(p, 1), e, tubes)


def pneu(o, c, axe="x", r=.215, e=.095):
    """Vieux pneu : flancs droits, bande de roulement usée."""
    k = [(r + .10, -.75), (r + .115, -.45), (r + .115, .45), (r + .10, .75), (r + .045, 1.), (r - .05, 1.), (r - .085, .8), (r - .06, .55), (r - .06, -.55), (r - .085, -.8), (r - .05, -1.), (r + .045, -1.)]
    o.ajouter("Sombre", PNEU, *tour([(x, y * e) for x, y in k], 26, axe, c, ferme=True), lisse=50)


def rugueux(P, I, pas, force, graine):
    """Pierre taillée à la main : la surface, d'un seul tenant, est affinée puis bosselée."""
    al = np.random.default_rng(graine)
    P, i = np.unique(np.round(P, 5), axis=0, return_inverse=True)
    P, N, I = O.lisser(P, np.ravel(i)[I], 180)
    P, N, I, _ = O.affiner(P, N, I, P, pas)
    P, i = np.unique(np.round(P, 5), axis=0, return_index=True)[0], np.unique(np.round(P, 5), axis=0, return_inverse=True)[1]
    I = np.ravel(i)[I]
    phase, onde = al.uniform(0, 6.28, (6, 3)), al.uniform(2.5, 9., (6, 3)) * al.choice([-1, 1], (6, 3))
    return P + unite(P - P.mean(0)) * (np.mean([np.sin((P * w + f).sum(1)) for w, f in zip(onde, phase)], 0) * force * 2.2)[:, None], I


def corde(o, points, r=.011, couleur=CORDE):
    """Cordage. La section est repérée sur la verticale : celle de 74_modeles.py, repérée sur l'est ou le sud, se retourne et se pince dans les boucles à plat."""
    C, k = np.asarray(points, "f8"), 6
    T = unite(np.gradient(C, axis=0))
    if np.abs(T[:, 1]).max() > .95:
        o.ajouter("Clair", couleur, *barre(points, r, 5), lisse=70)
        return
    A = unite(np.cross(T, [0, 1., 0]))
    B, a = np.cross(A, T), np.arange(k) * 2 * np.pi / k
    P = (C[:, None] + r * (np.cos(a)[None, :, None] * A[:, None] + np.sin(a)[None, :, None] * B[:, None])).reshape(-1, 3)
    i, j = (x.ravel() for x in np.meshgrid(np.arange(len(C) - 1), np.arange(k), indexing="ij"))
    q = np.stack([i * k + j, i * k + (j + 1) % k, (i + 1) * k + (j + 1) % k, (i + 1) * k + j], 1)
    I = np.concatenate([q[:, [0, 1, 2]], q[:, [0, 2, 3]]])
    m = len(P) - k
    I = np.concatenate([I, [[0, x + 1, x] for x in range(1, k - 1)], [[m, m + x, m + x + 1] for x in range(1, k - 1)]])
    n = np.cross(P[I[0, 1]] - P[I[0, 0]], P[I[0, 2]] - P[I[0, 0]])
    o.ajouter("Clair", couleur, P, I if n @ (P[I[0]].mean(0) - C[0]) > 0 else I[:, ::-1], lisse=70)


def glene(o, c, r0, r1, tours, e=.013, couleur=CORDE, haut=0.):
    """Cordage lové à plat, un peu de travers ; haut : empilé sur plusieurs rangs."""
    a = np.linspace(0, tours * 2 * np.pi, int(tours * 26))
    t = a / a[-1]
    r = r0 + (r1 - r0) * t if not haut else r1 + (r0 - r1) * .5 * (1 + np.cos(t * tours * 2.4))
    p = np.stack([r * np.cos(a) * 1.06, e + haut * t + .004 * np.sin(3.1 * a), r * np.sin(a)], 1)
    corde(o, np.array(c) + p, e, couleur)


def tissu(o, contour_, c, couleur, graine, cap=0., epais=.005, pli=.035, mat="Clair"):
    """Linge pendu : contour dans le plan (x, y) depuis le fil (y = 0), plis qui grandissent vers le bas."""
    al = np.random.default_rng(graine)
    P, N, I = O.lisser(*prisme(contour_, -epais / 2, epais / 2))
    P, N, I, _ = O.affiner(P, N, I, P, .055)
    q = np.clip(-P[:, 1], 0, 2)
    f, d, x = al.uniform(5, 9), al.uniform(0, 6.28, 4), P[:, 0]
    # Grands plis, plis serrés qui partent des pinces et s'ouvrent, faux plis du repassage
    z = pli * q ** .6 * np.sin(x * f + d[0] + q * 1.3) + .05 * q * np.sin(d[1] + q)
    z += .011 * np.minimum(q * 5, 1) * np.sin(x * (30 - 9 * np.minimum(q, 1)) + d[2] + 2.2 * np.sin(q * 3 + d[3])) + .006 * np.minimum(q * 4, 1) * np.sin(q * 26 + 3 * np.sin(x * 7 + d[1]))
    P = P + np.c_[0 * q, -.012 * np.minimum(q * 6, 1) * np.abs(np.sin(x * 4.1 + d[2])), z]
    Q, i = np.unique(np.round(P, 5), axis=0, return_inverse=True)
    Q, I = Q, np.ravel(i)[I]
    R = np.array([[np.cos(cap), 0, np.sin(cap)], [0, 1, 0], [-np.sin(cap), 0, np.cos(cap)]])
    o.ajouter(mat, couleur, Q @ R.T + c, I, lisse=75)


# ---------------------------------------------------------------- bateaux
def voilier_croisiere(o):
    """Le même monocoque, équipé pour habiter à bord : taud tendu sous la bôme, panneau solaire, éolienne, annexe retournée sur l'avant, bidons au balcon."""
    gardes = O.MARINE
    O.MARINE = (.115, .135, .145)                      # étui de voile et capote gris-bleu passés
    try:
        O.voilier(o)
    finally:
        O.MARINE = gardes
    n = 15                                             # taud : une toile en dos d'âne, de l'arrière du mât à l'arrière de la bôme
    A_ = []
    for x in np.linspace(-4.9, .35, 9):
        z = np.linspace(-1, 1, n)
        y = 2.98 - .55 * np.abs(z) ** 1.35 - .05 * np.cos(x * 2.4) * (1 - z ** 2) + .03 * np.sin(x * 3.1)
        A_.append(np.r_[np.stack([0 * z + x, y, 1.78 * z], 1), np.stack([0 * z + x, y - .014, 1.78 * z], 1)[::-1]])
    o.ajouter("Clair", (.44, .43, .38), *anneaux(A_), lisse=70)
    for s in (-1, 1):
        for x in (-4.85, -2.3, .3):
            corde(o, [(x, 2.42, s * 1.78), (x - .05, 1.78, s * 1.66)], .008)
        for x, c in ((-3.7, (.05, .16, .34)), (-3.3, (.05, .16, .34)), (-2.9, (.33, .02, .012))):
            if s > 0:
                o.ajouter("Clair", c, *boite((x, 1.32, s * 1.79), (.30, .40, .17), .03))
    o.ajouter("Sombre", (.012, .016, .032), *boite((-5.75, 2.52, 0), (.62, .035, 1.7), .008))          # panneau solaire sur portique
    o.ajouter("Metal", ALU, *boite((-5.75, 2.495, 0), (.66, .03, 1.74), .008))
    for s in (-1, 1):
        o.ajouter("Metal", CHROME, *barre(courbe([(-5.75, 1.04, s * 1.32), (-5.82, 1.9, s * 1.25), (-5.76, 2.48, s * .9)], 10), .02, 7))
    o.ajouter("Metal", CHROME, *barre([(-5.55, 1.04, -1.38), (-5.55, 3.55, -1.38)], .024, 8))
    o.ajouter("Clair", BLANC, *galet((-5.50, 3.60, -1.38), (.24, .09, .09), 2.2, 12))
    for k in range(3):
        a = k * 2.094 + .4
        d = np.array([0, np.cos(a), np.sin(a)])
        o.ajouter("Sombre", PLASTIQUE, *prisme([(-1.38 + q * d[2] + w * d[1], 3.60 + q * d[1] - w * d[2]) for q, w in ((.06, .035), (.56, .016), (.56, -.016), (.06, -.035))],
                                                -5.24, -5.225, "x"))
    A_ = []                                            # annexe pneumatique, le fond en l'air
    for x, l, r in ((1.75, .52, .15), (2.0, .60, .17), (3.6, .58, .17), (4.15, .40, .16), (4.42, .16, .12)):
        a = np.arange(14) * 2 * np.pi / 14
        A_.append(np.stack([0 * a + x, 1.62 + r * .9 + .30 * np.maximum(np.sin(a), -.3) * r / .17, l * np.cos(a)], 1))
    o.ajouter("Clair", (.36, .37, .38), *anneaux(A_), lisse=70)
    for z, x in ((1.80, -.2), (1.86, -2.4), (-1.80, .2), (-1.86, -2.0)):                               # pare-battages
        o.ajouter("Clair", BLANC if x < 0 else (.05, .10, .30), *tour([(.04, .30), (.105, .36), (.115, .46), (.115, .78), (.105, .88), (.04, .94)], 12, "y", (x, 0, z * 1.07)))
        corde(o, [(x, .93, z * 1.07), (x, 1.70, z * .98)], .008)


def yacht(o):
    """Vedette habitable de 16 m : salon vitré, poste de pilotage à l'étage sous bimini, plage de bain."""
    h = suite([(-8, 1.42), (0, 1.62), (8, 2.40)])
    peau, demi = O.coque([(0, 2.10), (.3, 2.35), (.55, 2.35), (.75, 1.98), (.9, 1.10), (1, 0)], [(0, 1.42), (.5, 1.62), (1, 2.42)], [(0, -.70), (.6, -.78), (.85, -.45), (1, .55)],
                         [(-.8, 5.4), (0, 6.2), (1.1, 7.2), (2.45, 8.0)], [(-.7, -6.9), (1.5, -7.05)], bouchain=[(0, -.05, .90), (.5, .12, .88), (.8, .55, .70), (1, 1.15, .5)], m=15, fin=(.80, 1.28))
    O.carene(peau, .10, .20)
    for x0, x1 in ((-2.6, -.6), (-.2, 1.9), (2.3, 3.9)):
        peau.zone(O.dans([(x0, .86, .06), (x1 - .25, .90, .06), (x1, 1.20, .06), (x0, 1.16, .06)]), O.z_sup(1.0), mat="Verre", couleur=VITRE, creux=.012, sur=(0,))
    z_ = peau.zone(lambda P: np.abs(P[:, 2]) - demi(P[:, 0], h(P[:, 0])) + .07, O.pont_seul(h), mat="Clair", couleur=O.ANTIDERAPANT, creux=.012, paroi=("Clair", BLANC))
    peau.zone(O.x_inf(-4.15), lambda P: np.abs(P[:, 2]) - demi(P[:, 0], h(P[:, 0])) + .30, O.pont_seul(h), mat="Clair", couleur=TECK, creux=.004, sur=(z_,))
    peau.poser(o)
    o.ajouter("Clair", TECK, *boite((-7.45, .42, 0), (1.05, .07, 3.7), .03))                           # plage de bain
    o.ajouter("Clair", BLANC, *boite((-7.35, .33, 0), (1.15, .14, 3.8), .05))
    r = O.rouf([(x, 1.35, y, w, w * k) for x, y, w, k in ((-4.2, 3.40, 1.86, .93), (-4.1, 3.46, 1.90, .93), (-1.5, 3.52, 1.93, .92), (1.0, 3.46, 1.88, .89), (2.2, 3.05, 1.76, .87), (3.4, 2.45, 1.52, .85), (4.3, 2.16, 1.25, .8),
                                                      (5.1, 2.05, .85, .75), (5.25, 1.98, .7, .7))], rond=4.6, m=38)
    for f in (O.z_sup(1.0), O.x_sup(.9)):              # vitrage continu, du salon au pare-brise
        r.zone(lambda P: O.arrondi(.10, np.interp(P[:, 0], [-4, 1, 3.4], [2.36, 2.38, 2.02]) - P[:, 1], P[:, 1] - np.interp(P[:, 0], [-4, 1, 3.4], [3.12, 3.10, 2.30]), P[:, 0] - 3.35, -3.75 - P[:, 0]), f,
               mat="Verre", couleur=VITRE, creux=.012, sur=(0,))
    r.poser(o)
    o.ajouter("Verre", VITRE, *boite((-4.23, 2.45, 0), (.05, 1.65, 2.5), .01))
    P, I = prisme([(-6.75, -1.75, .5), (-1.0, -2.02, .4), (1.75, -1.55, .7), (1.75, 1.55, .7), (-1.0, 2.02, .4), (-6.75, 1.75, .5)], 3.46, 3.62, "y", biseau=.05)
    o.ajouter("Clair", BLANC, P, I)                    # plancher de l'étage, en porte-à-faux sur le cockpit
    bord = np.array([(-3.9, 1.76), (-1.0, 1.90), (1.35, 1.42), (1.62, .6)])
    for s in (-1, 1):
        p = np.r_[bord, bord[::-1] - [.0, .10]] * [1, s]
        o.ajouter("Clair", BLANC, *prisme([(x, z) for x, z in p], 3.58, 4.12, "y", biseau=.03))
        for x, z in ((-6.5, 1.62), (-4.3, 1.80)):
            o.ajouter("Clair", BLANC, *barre([(x, h(np.array([x]))[0], s * z), (x + .05, 3.5, s * z)], .045, 10))
        o.ajouter("Metal", CHROME, *barre(courbe([(-3.9, 4.12, s * 1.72), (-4.2, 4.42, s * 1.72), (-6.6, 4.42, s * 1.62), (-6.65, 4.42, s * .9), (-6.65, 4.42, 0)], 18), .02, 7))
        for x in (-6.6, -5.7, -4.8):
            o.ajouter("Metal", CHROME, *barre([(x, 3.6, s * 1.62), (x, 4.42, s * 1.62)], .016, 6))
        O.filieres(o, O.livet(demi, h, np.array([-3.4, -1.6, .3, 2.2, 4.0, 5.6, 6.9]), s, .10), .72, .015, (1., .5))
        o.ajouter("Metal", CHROME, *barre(courbe([O.livet(demi, h, np.array([6.9]), s, .10)[0] + [0, .72, 0], [7.7, 3.12, s * .16], [7.75, 3.12, 0]], 10), .016, 7))
        o.ajouter("Sombre", PLASTIQUE, *barre(O.livet(demi, h, np.linspace(-7.03, 7.98, 30), s, -.005, -.05), .035, 8))
        for x in (-3.55, -.85):
            o.ajouter("Metal", CHROME, *barre([(x, 3.6, s * 1.6), (x + .12, 5.42, s * 1.5)], .028, 8))
        o.ajouter("Clair", BLANC, *boite((-1.85, 3.85, s * 1.2), (1.9, .42, .62), .06))                 # banquettes
        o.ajouter("Sombre", (.30, .27, .22), *boite((-1.85, 4.10, s * 1.2), (1.8, .10, .56), .04))
        for x in (-5.5, 1.5, -2.):
            o.ajouter("Clair", (.05, .055, .07), *tour([(.05, .45), (.13, .52), (.14, .64), (.14, 1.05), (.13, 1.17), (.05, 1.24)], 14, "y", (x, 0, s * (2.52 if x < 1 else 2.5))))
            corde(o, [(x, 1.22, s * 2.5), (x, 2.2, s * 2.34)], .009)
    P, I = prisme([(-3.75, -1.65, .3), (-.75, -1.65, .3), (-.75, 1.65, .3), (-3.75, 1.65, .3)], 5.42, 5.50, "y", biseau=.025)
    o.ajouter("Sombre", (.030, .045, .085), P, I)      # bimini
    o.ajouter("Clair", BLANC, *boite((.45, 3.95, .55), (.65, .72, 1.1), .08))
    O.barre_a_roue(o, .02, 4.28, .55, .22)
    o.ajouter("Verre", VITRE, *anneaux([[(1.15, 4.10, z), (1.18, 4.11, z), (.92, 4.50, z * .93), (.89, 4.49, z * .93)] for z in (-1.3, 1.3)]), lisse=20)
    o.ajouter("Clair", BLANC, *boite((-6.45, 1.70, 0), (.62, .50, 2.9), .06))
    o.ajouter("Sombre", (.30, .27, .22), *boite((-6.45, 1.98, 0), (.56, .10, 2.8), .04))
    o.ajouter("Metal", CHROME, *barre(courbe([(-4.0, 3.62, -1.7), (-4.35, 5.0, -1.5), (-4.4, 5.12, 0), (-4.35, 5.0, 1.5), (-4.0, 3.62, 1.7)], 26), .055, 8))
    o.ajouter("Clair", BLANC, *tour([(.30, 0), (.33, .05), (.30, .19), (.12, .24)], 20, "y", (-4.4, 5.15, 0)))
    o.ajouter("Clair", BLANC, *galet((-4.4, 5.35, .75), (.20, .24, .20), 2, 14))
    o.ajouter("Sombre", PLASTIQUE, *barre([(-4.4, 5.1, -.8), (-4.55, 7.2, -.8)], .012, 5))


def chaland(o):
    """Petit chaland de service à rampe : pont d'acier au ras de l'eau, défenses en pneus, bittes et treuil. Pas de cabine. 14 m, la seule place basse et longue relevée."""
    gris, pont, y, w = (.60, .60, .60), (.105, .070, .050), .72, 1.24
    P, I = prisme([(-7.0, y, .10), (5.9, y, .08), (6.7, .48, .25), (5.2, -.50, .4), (-6.0, -.50, .4), (-7.0, .22, .3)], -w, w, biseau=.03)
    o.ajouter("Peinture", gris, P, I)
    o.ajouter("Sombre", pont, *boite((-.55, y + .004, 0), (12.6, .02, 2 * w - .24), .006))
    for x in np.linspace(-6.0, 5.0, 7):                                                                 # soudures et cadènes du pont
        o.ajouter("Sombre", (.07, .045, .032), *boite((x, y + .016, 0), (.05, .010, 2 * w - .3), .003))
        for z in (-.7, .7):
            o.ajouter("Metal", ROUILLE, *tore((x + .9, y + .024, z), .055, .011, "y", 12, 5))
    for s in (-1, 1):
        o.ajouter("Peinture", (.45, .45, .45), *boite((-.6, y + .08, s * (w - .05)), (12.4, .16, .08), .015))          # hiloire
        o.ajouter("Sombre", PNEU, *boite((-.4, y - .18, s * (w + .02)), (12.0, .11, .08), .02))
        for x in np.linspace(-5.4, 4.2, 5):
            pneu(o, (x, y - .34, s * (w + .10)), "z", .25, .085)
            for d in (-.12, .12):
                o.ajouter("Metal", ROUILLE, *barre([(x + d, y - .13, s * (w + .10)), (x + d * 1.4, y + .15, s * (w - .02))], .010, 5))
        for x in (-6.1, 4.7):
            for d in (-.15, .15):
                o.ajouter("Metal", FONTE, *tour([(.07, 0), (.07, .26), (.10, .28), (.10, .33), (.065, .345)], 14, "y", (x + d, y + .01, s * (w - .24))))
            o.ajouter("Metal", FONTE, *boite((x, y + .025, s * (w - .24)), (.56, .035, .24), .008))
    # rampe relevée, tenue par deux chaînes
    P, I = prisme([(5.95, y - .04), (6.12, y - .06), (6.98, 1.93), (6.83, 1.98)], -1.02, 1.02, biseau=.02)
    o.ajouter("Peinture", (.75, .75, .75), P, I)
    for z in np.linspace(-.88, .88, 6):
        o.ajouter("Metal", ROUILLE, *barre([(5.96, y + .03, z), (6.80, 1.92, z)], .016, 5))
    for s in (-1, 1):
        o.ajouter("Peinture", (.7, .7, .7), *prisme([(4.95, y), (5.20, y), (5.50, 1.80), (5.35, 1.84)], s * (w - .10) - .06, s * (w - .10) + .06, biseau=.012))
        o.ajouter("Metal", ROUILLE, *barre([(5.42, 1.78, s * (w - .12)), (6.82, 1.90, s * .96)], .014, 6))
    o.ajouter("Peinture", (.8, .8, .8), *boite((-5.5, y + .24, 0), (.70, .42, .80), .03))                 # treuil
    o.ajouter("Metal", ACIER, *tour([(.23, -.34), (.23, -.30), (.12, -.29), (.12, .29), (.23, .30), (.23, .34)], 20, "z", (-4.95, y + .32, 0)))
    for q in range(5):
        o.ajouter("Clair", (.10, .085, .07), *tore((-4.95, y + .32, -.22 + .11 * q), .135, .026, "z", 18, 6))
    glene(o, (-3.7, y + .014, .62), .30, .14, 5, .018, (.20, .17, .13), .13)
    o.ajouter("Clair", ORANGE, *galet((-3.3, y + .20, -.70), (.22, .19, .19), 2, 14))
    for x, z in ((-2.5, -.72), (-1.88, -.68)):
        o.ajouter("Clair", (.02, .10, .26), *tour([(.27, 0), (.29, .02), (.285, .28), (.295, .30), (.285, .32), (.285, .58), (.295, .60), (.285, .62), (.29, .86), (.27, .88)], 20, "y", (x, y + .012, z)))


def vaa(o):
    """Pirogue de course à balancier, six places, posée sur deux tréteaux."""
    n, m = 40, 14
    s = np.linspace(-1, 1, n)
    A_ = []
    for q in s:
        l = .205 * max(1 - abs(q) ** 2.4, 0) ** .75 + .008
        bas, haut = .62 + .20 * abs(q) ** 3.2, 1.04 + .10 * max(q, 0) ** 3 + .05 * max(-q, 0) ** 3
        a = np.arange(m) * 2 * np.pi / m
        y = (bas + haut) / 2 + (haut - bas) / 2 * np.sign(np.sin(a)) * np.abs(np.sin(a)) ** .8
        A_.append(np.stack([0 * a + q * 6.7, y, l * np.sign(np.cos(a)) * np.abs(np.cos(a)) ** .7], 1))
    o.ajouter("Peinture", PLEIN, *anneaux(A_), lisse=60)
    for x in np.linspace(-3.9, 3.7, 6):                # les six trous d'homme
        l = .205 * (1 - abs((x - .1) / 6.7) ** 2.4) ** .75
        a = np.arange(18) * 2 * np.pi / 18
        o.ajouter("Sombre", (.012, .012, .013), *prisme([(x + .34 * np.cos(t), l * .80 * np.sin(t)) for t in a], .98, 1.047, "y"))
        o.ajouter("Clair", (.30, .30, .29), *barre(np.stack([x + .35 * np.cos(np.r_[a, a[:1]]), 0 * np.r_[a, a[:1]] + 1.046, l * .84 * np.sin(np.r_[a, a[:1]])], 1), .012, 5))
        o.ajouter("Sombre", PLASTIQUE, *boite((x - .20, 1.02, 0), (.16, .04, l * 1.35), .01))
    A_ = []                                            # balancier à babord, relié par deux bras
    for q in np.linspace(-1, 1, 24):
        r = .095 * max(1 - abs(q) ** 3, 0) ** .6 + .006
        a = np.arange(10) * 2 * np.pi / 10
        A_.append(np.stack([0 * a + .5 + q * 3.6, .70 + .10 * abs(q) ** 3 + r * 1.15 * np.sin(a), -1.62 + r * np.cos(a)], 1))
    o.ajouter("Clair", BLANC, *anneaux(A_), lisse=60)
    for x in (-1.15, 2.05):
        o.ajouter("Clair", (.25, .15, .075), *barre(courbe([(x, 1.075, .26), (x, 1.085, 0), (x, 1.10, -.7), (x, 1.02, -1.35), (x, .80, -1.62)], 16), [*np.linspace(.030, .024, 16)], 8))
        for z in (-.13, .13, -1.58):
            y = 1.08 if z > -1 else .84
            for d in (-.03, 0, .03):
                corde(o, tore_libre((x + d, y - .02, z), .062, .05), .010, (.30, .05, .03) if z > -1 else CORDE)
    for x in (-3.0, 3.1):                              # tréteaux de bois
        o.ajouter("Clair", TECK, *boite((x, .60, -.55), (.09, .07, 2.6), .008))
        for z in (.55, -1.72):
            for d in (-.24, .24):
                o.ajouter("Clair", (.10, .065, .04), *barre([(x, .60, z), (x + d, 0.012, z * 1.03)], .030, 4))
    for k in range(3):
        o.ajouter("Clair", (.22, .13, .06), *barre([(-.2 + .1 * k, 1.075 + .02 * k, .02 * k - .05), (.95 + .1 * k, 1.09 + .015 * k, .05 * k - .05)], .014, 6))      # rames


def tore_libre(c, ry, rz):
    a = np.linspace(0, 2 * np.pi, 13)
    return np.array(c) + np.stack([0 * a, ry * np.cos(a), rz * np.sin(a)], 1)


# ---------------------------------------------------------------- quais et pontons
def bitte(o):
    """Bollard de fonte d'un quai de commerce : tête débordante, peinture partie là où passent les aussières."""
    o.ajouter("Metal", (.05, .035, .028), *tour([(.30, 0), (.31, .01), (.31, .045), (.29, .055), (.20, .07)], 24))
    o.ajouter("Peinture", (.030, .029, .030), *tour([(.20, .06), (.165, .12), (.150, .22), (.155, .31), (.20, .36)], 24))
    o.ajouter("Metal", (.20, .19, .185), *tour([(.158, .20), (.153, .22), (.154, .27), (.160, .29)], 24))
    o.ajouter("Peinture", (.030, .029, .030), *tour([(.17, .33), (.245, .37), (.265, .42), (.245, .47), (.16, .50)], 24), lisse=60)
    o.ajouter("Clair", (.45, .31, .02), *tour([(.10, .495), (.17, .497), (.165, .502), (.10, .506)], 24))
    for k in range(6):
        a = k * np.pi / 3 + .2
        o.ajouter("Metal", ROUILLE, *tour([(.028, .05), (.028, .078), (.018, .085)], 6, "y", (.255 * np.cos(a), 0, .255 * np.sin(a))))
    corde(o, np.concatenate([[(.172 * np.cos(a), .235 + .012 * a / 2, .172 * np.sin(a)) for a in np.linspace(0, 6.6, 26)], [(.24, .20, .22), (.36, .06, .34), (.52, .016, .40)]]), .016, (.30, .27, .21))


def bitte_marina(o):
    """Borne d'amarrage du quai de la marina : fût noir, calotte blanche, comme sur les vues de rue de 2019."""
    o.ajouter("Clair", BETON, *tour([(.24, 0), (.24, .04), (.21, .06)], 22))
    o.ajouter("Sombre", FONTE, *tour([(.17, .05), (.165, .10), (.15, .50), (.155, .56)], 22))
    o.ajouter("Clair", BLANC, *tour([(.16, .55), (.215, .57), (.22, .63), (.20, .70), (.13, .76), (.05, .785)], 22), lisse=60)
    corde(o, [(.165 * np.cos(a), .30 + .006 * a, .165 * np.sin(a)) for a in np.linspace(.3, 11., 40)], .013, (.03, .05, .12))


def borne_ponton(o):
    """Borne eau et électricité : capot bleu, prises sous volet, robinet, tuyau lové, lampe."""
    o.ajouter("Metal", ACIER, *boite((0, .012, 0), (.27, .024, .27), .006))
    o.ajouter("Clair", (.62, .63, .62), *prisme([(-.10, -.10, .035), (.10, -.10, .035), (.10, .10, .035), (-.10, .10, .035)], .02, .88, "y", biseau=.01))
    o.ajouter("Lampe", (.80, .90, 1.), *prisme([(-.092, -.092, .03), (.092, -.092, .03), (.092, .092, .03), (-.092, .092, .03)], .88, .94, "y", biseau=.004))
    o.ajouter("Clair", (.025, .10, .27), *prisme([(-.115, -.115, .04), (.115, -.115, .04), (.115, .115, .04), (-.115, .115, .04)], .94, 1.02, "y", biseau=.022))
    for s in (-1, 1):
        for y in (.70, .54):
            o.ajouter("Sombre", (.03, .06, .13), *boite((s * .106, y, 0), (.028, .11, .10), .008))
        o.ajouter("Clair", JAUNE, *boite((s * .1015, .81, 0), (.004, .05, .05)))
    o.ajouter("Metal", CHROME, *barre([(0, .40, .09), (0, .40, .155), (0, .35, .165)], .011, 7))
    o.ajouter("Metal", CHROME, *boite((0, .425, .14), (.055, .012, .014), .003))
    for k in range(4):                                 # tuyau suspendu au flanc
        o.ajouter("Clair", (.03, .20, .09), *tore((-.012 * k, .30 - .006 * k, -.13 - .012 * k), .125 + .006 * k, .010, "z", 20, 5))
    o.ajouter("Metal", ACIER, *barre([(0, .42, -.10), (0, .42, -.19), (0, .45, -.20)], .008, 6))


def taquet_amarre(o):
    """Taquet d'aluminium, l'amarre tournée en huit et le surplus lové à côté."""
    for x in (-.055, .055):
        o.ajouter("Metal", ALU, *tour([(.034, 0), (.034, .006), (.018, .02), (.016, .055)], 12, "y", (x, 0, 0)))
    o.ajouter("Metal", ALU, *barre([(-.17, .068, 0), (-.10, .060, 0), (0, .058, 0), (.10, .060, 0), (.17, .068, 0)], [.008, .015, .018, .015, .008], 10))
    a = np.linspace(0, 6 * np.pi, 60)
    corde(o, np.stack([.10 * np.sin(a), .036 + .022 * (a / a[-1]) + .012 * np.cos(2 * a), .042 * np.sin(2 * a)], 1), .009, (.46, .44, .38))
    corde(o, [(.10, .04, .02), (.24, .02, .05), (.42, .012, .02), (.66, .012, -.03)], .009, (.46, .44, .38))      # part vers l'eau
    glene(o, (-.10, 0, .34), .035, .185, 6.3, .0095, (.46, .44, .38))
    corde(o, [(-.09, .03, .05), (-.05, .012, .12), (.085, .011, .30)], .009, (.46, .44, .38))


def defense_pneu(o):
    """Pneu de camion pendu à deux chaînes contre le mur du quai."""
    pneu(o, (.13, -.95, 0), "x", .33, .125)
    for s in (-1, 1):
        p = np.array([(-.10, .012, s * .24), (.02, .010, s * .22), (.06, -.10, s * .20), (.13, -.60, s * .13)])
        o.ajouter("Metal", ROUILLE, *barre(p, .013, 5))
        o.ajouter("Metal", ROUILLE, *tore((-.10, .012, s * .24), .032, .010, "y", 12, 5))
        for k in range(9):                             # maillons
            q = p[1] + (p[3] - p[1]) * (k + .5) / 9
            o.ajouter("Metal", ROUILLE, *galet(q, (.017, .034, .022 if k % 2 else .011), 2, 8))


def echelle(o):
    """Échelle de quai scellée, montants recourbés sur la dalle, bas pris par les algues."""
    for s in (-1, 1):
        o.ajouter("Metal", (.24, .22, .20), *barre(courbe([(-.42, .02, s * .21), (-.40, .52, s * .21), (-.18, .66, s * .21), (.06, .52, s * .21), (.10, .1, s * .21), (.10, -1.1, s * .21)], 26), .021, 8))
        o.ajouter("Sombre", (.035, .040, .022), *barre([(.10, -1.09, s * .21), (.10, -2.35, s * .21)], .025, 8))
        o.ajouter("Metal", ROUILLE, *boite((-.42, .012, s * .21), (.13, .024, .13), .004))
        for y in (-.35, -1.45):
            o.ajouter("Metal", ROUILLE, *boite((.045, y, s * .21), (.11, .06, .05), .006))
    for k in range(9):
        y = .0 - .28 * k
        o.ajouter(*(("Metal", (.27, .25, .23)) if y > -1.1 else ("Sombre", (.035, .040, .022))), *barre([(.10, y, -.21), (.10, y, .21)], .015 if y > -1.1 else .019, 7))


def bouee_couronne(o):
    """Bouée de sauvetage sur son poteau, avec sa ligne de jet."""
    o.ajouter("Clair", BETON, *boite((0, .03, 0), (.32, .06, .32), .012))
    o.ajouter("Metal", ACIER, *barre([(0, .05, 0), (0, 1.72, 0)], .024, 10))
    o.ajouter("Clair", BLANC, *prisme([(-.36, .80, .05), (.36, .80, .05), (.36, 1.62, .05), (-.36, 1.62, .05)], -.028, -.052, "x", biseau=.004))
    for k in range(8):                                 # quatre bandes blanches, quatre rouges
        a = k * np.pi / 4 + .2
        o.ajouter("Clair", (.55, .055, .02) if k % 2 == 0 else BLANC, *tore((.075, 1.24, 0), .27, .062, "x", 40, 10, (a, a + np.pi / 4)), lisse=60)
    for k in range(4):
        a = k * np.pi / 2 + .98
        b = np.linspace(a, a + np.pi / 2, 9)
        corde(o, np.stack([.10 + 0 * b, 1.24 + (.345 + .035 * np.sin((b - a) * 2)) * np.cos(b), (.345 + .035 * np.sin((b - a) * 2)) * np.sin(b)], 1), .008)
    o.ajouter("Metal", ACIER, *barre([(-.03, 1.10, 0), (.13, 1.08, 0), (.15, 1.13, 0)], .010, 6))
    for k in range(3):
        corde(o, np.stack([.10 + .014 * k + 0 * np.linspace(0, 6.28, 16), .80 + .13 * np.cos(np.linspace(0, 6.28, 16)), .07 * np.sin(np.linspace(0, 6.28, 16))], 1), .008, ORANGE)


def caisse(o, c, cap, couleur, mat="Clair", dims=(.60, .24, .40)):
    """Caisse à poisson en plastique, rebord épais, poignées creuses."""
    m = o.marque()
    x, y, z = dims
    for s in (-1, 1):
        o.ajouter(mat, couleur, *boite((0, y / 2, s * (z / 2 - .010)), (x, y, .020), .004))
        o.ajouter(mat, couleur, *boite((s * (x / 2 - .010), y / 2, 0), (.020, y, z - .04), .004))
        o.ajouter(mat, couleur, *boite((0, y - .018, s * (z / 2)), (x + .035, .036, .030), .008))
        o.ajouter(mat, couleur, *boite((s * (x / 2), y - .018, 0), (.030, .036, z), .008))
        o.ajouter("Sombre", (.02, .02, .02), *boite((s * (x / 2 + .002), y - .075, 0), (.006, .032, .12), .002))
        for k in (-.18, 0, .18):
            o.ajouter(mat, couleur, *boite((k, y * .42, s * (z / 2 + .004)), (.022, y * .72, .014), .004))
    o.ajouter(mat, np.array(couleur) * .75, *boite((0, .012, 0), (x - .03, .024, z - .03)))
    o.deplacer(np.array(c), cap, m)


def casiers(o):
    """Coin de pêcheur sur le quai : caisses empilées, filet en tas avec ses flotteurs, aussière, bidon."""
    al = np.random.default_rng(941)
    for k, (x, z, y, cap) in enumerate(((0, 0, 0, .05), (.02, .01, .235, -.06), (-.02, .02, .47, .12), (.05, .56, 0, -.10), (.03, .55, .235, .20), (-.72, .10, 0, 1.45))):
        caisse(o, (x, y, z), cap, PLEIN if k in (0, 2, 4) else (.50, .50, .47) if k == 1 else (.035, .10, .24) if k == 3 else (.45, .07, .02), "Peinture" if k in (0, 2, 4) else "Clair")
    # filet : une masse molle
    P, I = galet((.95, .08, .30), (.56, .24, .42), 2.1, 56)
    bosse = lambda x, z: .030 * np.sin(x * 11 + z * 6) * np.cos(z * 13 - x * 4) + .016 * np.sin(x * 33 + 5 * np.sin(z * 9)) + .013 * np.sin(z * 37 - 4 * np.sin(x * 12))
    P[:, 1] = np.maximum(P[:, 1] + np.where(P[:, 1] > .05, bosse(P[:, 0], P[:, 2]), 0), .004)
    o.ajouter("Sombre", (.018, .075, .055), P, I, lisse=55)
    dessus = lambda x, z: .08 + .24 * np.maximum(1 - ((np.abs(x - .95) / .56) ** 2.1 + (np.abs(z - .30) / .42) ** 2.1), 0) ** (1 / 2.1) + bosse(x, z)
    for k in range(5):                                 # ralingues et leurs flotteurs, enfilés
        q = np.linspace(0, 1, 22)
        a0, a1 = al.uniform(0, 6.28), al.uniform(2.2, 4.1)
        x = .95 + .50 * ((1 - q) * np.cos(a0) + q * np.cos(a0 + a1)) + .05 * np.sin(q * 9 + k)
        z = .30 + .37 * ((1 - q) * np.sin(a0) + q * np.sin(a0 + a1)) + .05 * np.cos(q * 8 + k)
        l = np.stack([x, dessus(x, z) + .012, z], 1)
        corde(o, l, .008, (.05, .12, .09))
        for i in range(2, 21, 3):
            d = l[i + 1] - l[i - 1]
            t = unite(d) * .036
            o.ajouter("Clair", ORANGE if k % 3 else BLANC, *barre([l[i] - t + [0, .012, 0], l[i] - t * .6 + [0, .014, 0], l[i] + t * .6 + [0, .014, 0], l[i] + t + [0, .012, 0]], [.014, .026, .026, .014], 9))
    glene(o, (.10, 0, -.62), .27, .14, 5.2, .017, (.27, .24, .18), .13)
    o.ajouter("Clair", (.05, .15, .33), *boite((-.62, .19, .62), (.24, .34, .17), .03))
    o.ajouter("Clair", (.05, .15, .33), *barre(courbe([(-.71, .36, .62), (-.69, .42, .62), (-.60, .42, .62), (-.58, .36, .62)], 10), .013, 7))
    o.ajouter("Sombre", PLASTIQUE, *tour([(.026, .36), (.026, .395), (.02, .40)], 12, "y", (-.53, 0, .62)))


# ---------------------------------------------------------------- cours
def etendoir(o):
    """Étendoir à linge : deux poteaux en T, quatre fils, la lessive du jour."""
    for x in (-2.5, 2.5):
        o.ajouter("Peinture", (.30, .32, .31), *barre([(x, -.3, 0), (x * 1.005, 1.86, 0)], .026, 9))
        o.ajouter("Peinture", (.30, .32, .31), *barre([(x, 1.84, -.62), (x, 1.84, .62)], .022, 9))
        o.ajouter("Clair", BETON, *tour([(.13, 0), (.12, .035), (.05, .05)], 10, "y", (x, 0, 0)))
        for s in (-1, 1):
            o.ajouter("Peinture", (.30, .32, .31), *barre([(x, 1.55, 0), (x, 1.83, s * .3)], .012, 6))
    fils = (-.56, -.19, .19, .56)
    y = lambda x: 1.865 - .085 * (1 - (x / 2.5) ** 2)
    for z in fils:
        x = np.linspace(-2.5, 2.5, 13)
        o.ajouter("Clair", (.30, .33, .36), *barre(np.stack([x, y(x), 0 * x + z], 1), .0075, 4))
    serviette = lambda l, h: [(-l / 2, .0), (l / 2, .0), (l / 2, -h), (-l / 2, -h)]
    maillot = [(-.14, .0), (-.06, -.045), (.06, -.045), (.14, .0), (.37, -.20), (.29, -.31), (.235, -.24), (.235, -.70), (-.235, -.70), (-.235, -.24), (-.29, -.31), (-.37, -.20)]
    short = [(-.21, 0), (.21, 0), (.26, -.46), (.03, -.47), (0, -.22), (-.03, -.47), (-.26, -.46)]
    linge = [(0, -1.75, serviette(.62, 1.05), (.52, .30, .06)), (0, -.85, serviette(.70, .95), (.05, .28, .30)), (0, .75, serviette(1.55, 1.20), (.60, .59, .56)),
             (1, -1.55, maillot, (.42, .05, .06)), (1, -.60, maillot, (.62, .62, .60)), (1, .25, maillot, (.025, .045, .12)), (1, 1.15, short, (.10, .10, .11)),
             (2, -1.9, short, (.13, .17, .10)), (2, .9, serviette(1.45, .90), (.38, .06, .20)), (2, -1.0, serviette(.42, .50), (.55, .50, .20)),
             (3, -1.2, maillot, (.55, .33, .30)), (3, .1, maillot, (.10, .24, .16)), (3, 1.55, serviette(.60, 1.0), (.10, .20, .42))]
    for k, (f, x, c, t) in enumerate(linge):
        tissu(o, c, (x, y(x) + .004, fils[f]), t, 950 + k, .05 * np.sin(k * 2.1))
        for q in (-.12, .12) if len(c) != 4 else (c[0][0] + .06, c[1][0] - .06):
            o.ajouter("Clair", ((.55, .10, .05), (.08, .22, .45), JAUNE)[k % 3], *boite((x + q, y(x) - .005, fils[f]), (.014, .075, .030), .003))


def chaise(o, c, cap, mat, t):
    """Fauteuil de jardin en plastique moulé, dossier ajouré."""
    m = o.marque()
    o.ajouter(mat, t, *prisme([(-.21, .425, .03), (.23, .445, .05), (.24, .415, .02), (-.21, .395, .02)], -.23, .23, biseau=.008))
    for s in (-1, 1):
        o.ajouter(mat, t, *barre([(.21, .43, s * .215), (.255, 0, s * .245)], [.026, .017], 6))
        o.ajouter(mat, t, *barre([(-.20, .42, s * .205), (-.285, 0, s * .235)], [.026, .017], 6))
        o.ajouter(mat, t, *barre(courbe([(.215, .43, s * .235), (.225, .60, s * .255), (.16, .665, s * .262), (-.10, .665, s * .262), (-.245, .66, s * .235)], 16), .020, 7))
        o.ajouter(mat, t, *barre([(-.195, .42, s * .205), (-.27, .66, s * .215), (-.315, .855, s * .175)], .020, 7))
    o.ajouter(mat, t, *barre(courbe([(-.315, .85, -.18), (-.335, .895, -.10), (-.34, .905, 0), (-.335, .895, .10), (-.315, .85, .18)], 12), .021, 7))
    for z in (-.115, -.058, 0, .058, .115):
        o.ajouter(mat, t, *anneaux([[(x - .010, y, z - .020), (x + .010, y, z - .020), (x + .010, y, z + .020), (x - .010, y, z + .020)] for x, y in ((-.205, .42), (-.265, .64), (-.330, .895))]))
    o.deplacer(np.array(c), cap, m)


def table_jardin(o):
    """Table ovale et quatre fauteuils tirés comme après un repas ; un pichet et deux verres."""
    a = np.arange(28) * 2 * np.pi / 28
    o.ajouter("Peinture", PLEIN, *prisme([(.70 * np.sign(np.cos(t)) * abs(np.cos(t)) ** .75, .44 * np.sign(np.sin(t)) * abs(np.sin(t)) ** .75) for t in a], .690, .722, "y", biseau=.010))
    for x in (-1, 1):
        for z in (-1, 1):
            o.ajouter("Peinture", (.94, .94, .94), *barre([(x * .47, .69, z * .27), (x * .54, 0, z * .33)], [.032, .022], 7))
    for x, z, cap, m in ((-.50, -.78, 1.42, "Peinture"), (.46, -.92, 1.9, "Peinture"), (-.36, .86, -1.75, "Peinture"), (1.12, .35, 2.75, "Clair")):
        chaise(o, (x, 0, z), -cap, m, PLEIN if m == "Peinture" else (.02, .12, .07))
    o.ajouter("Clair", (.55, .60, .62), *tour([(.045, .722), (.062, .73), (.062, .86), (.045, .93), (.05, .955)], 16, "y", (.12, 0, .05)))
    for x, z in ((-.22, .14), (.36, -.16)):
        o.ajouter("Clair", (.58, .34, .10), *tour([(.026, .722), (.034, .82)], 12, "y", (x, 0, z)))


def barbecue(o):
    """Demi-fût sur cornières, grille, charbon froid : le barbecue soudé maison."""
    a = np.linspace(np.pi, 2 * np.pi, 16)
    o.ajouter("Metal", (.085, .040, .024), *prisme(np.r_[np.c_[.285 * np.cos(a), .86 + .285 * np.sin(a)], np.c_[.270 * np.cos(a), .86 + .270 * np.sin(a)][::-1]], -.43, .43, "x"))
    for x in (-.43, .43):
        o.ajouter("Metal", (.075, .038, .024), *prisme(np.c_[.285 * np.cos(a), .86 + .285 * np.sin(a)], x - .006, x + .006, "x"))
        for s in (-1, 1):
            o.ajouter("Metal", (.10, .06, .045), *barre([(x * .88, .70, s * .23), (x * .97, 0, s * .30)], .018, 4))
    P, I = galet((0, .655, 0), (.40, .055, .20), 2.6, 22)
    P[:, 1] += .014 * np.sin(P[:, 0] * 37 + P[:, 2] * 23) * (P[:, 1] > .65)
    o.ajouter("Sombre", (.075, .072, .068), P, I, lisse=30)
    for z in np.linspace(-.25, .25, 13):
        o.ajouter("Metal", (.09, .085, .08), *barre([(-.41, .868, z), (.41, .868, z)], .0075, 5))
    for x in (-.40, 0, .40):
        o.ajouter("Metal", (.09, .085, .08), *barre([(x, .856, -.27), (x, .856, .27)], .009, 5))
    o.ajouter("Clair", (.16, .10, .055), *boite((0, .30, 0), (.86, .025, .50), .004))
    o.ajouter("Clair", (.24, .23, .21), *boite((-.12, .46, .02), (.42, .29, .26), .05))                    # sac de charbon entamé
    o.ajouter("Clair", TECK, *barre([(.43, .80, .10), (.62, .80, .10)], .014, 7))


def jouets(o):
    """Tricycle, ballon, seau et camion laissés dehors."""
    def roue(x, z, r, e):
        o.ajouter("Sombre", PLASTIQUE, *tour([(r - .02, -e), (r, -e * .7), (r, e * .7), (r - .02, e)], 20, "z", (x, r, z)))
        o.ajouter("Clair", JAUNE, *tour([(r * .62, -e * 1.15), (r * .62, e * 1.15)], 14, "z", (x, r, z)))
    roue(.27, 0, .135, .028)
    for s in (-1, 1):
        roue(-.24, s * .185, .085, .025)
        o.ajouter("Clair", (.05, .05, .05), *barre([(.18, .56, 0), (.16, .575, s * .15)], .013, 7))
        o.ajouter("Peinture", PLEIN, *barre([(.27, .135, s * .045), (.22, .40, s * .02)], .012, 6))
        o.ajouter("Sombre", PLASTIQUE, *boite((.27 + s * .06, .135 - s * .07, s * .095), (.09, .018, .055), .005))
    o.ajouter("Peinture", PLEIN, *barre(courbe([(.215, .43, 0), (.10, .25, 0), (-.10, .20, 0), (-.24, .10, 0)], 14), .024, 9))
    o.ajouter("Peinture", PLEIN, *barre([(-.24, .085, -.17), (-.24, .085, .17)], .013, 7))
    o.ajouter("Metal", ACIER, *barre([(.23, .36, 0), (.18, .57, 0)], .014, 7))
    o.ajouter("Sombre", (.05, .05, .055), *galet((-.07, .30, 0), (.12, .028, .095), 2.6, 14))
    o.ajouter("Metal", ACIER, *barre([(-.07, .20, 0), (-.07, .29, 0)], .014, 7))
    for k in range(3):                                 # ballon à trois quartiers
        t = np.linspace(k * 2.094, (k + 1) * 2.094, 9)
        f = np.linspace(-np.pi / 2, np.pi / 2, 12)
        P = np.stack([np.cos(f)[:, None] * np.cos(t), np.repeat(np.sin(f)[:, None], 9, 1), np.cos(f)[:, None] * np.sin(t)], -1).reshape(-1, 3)
        i, j = np.meshgrid(np.arange(11), np.arange(8), indexing="ij")
        i = (i * 9 + j).ravel()
        I = np.r_[np.stack([i, i + 10, i + 1], 1), np.stack([i, i + 9, i + 10], 1)]
        d = np.einsum("ij,ij->i", P[I[:, 0]] + P[I[:, 1]] + P[I[:, 2]], np.cross(P[I[:, 1]] - P[I[:, 0]], P[I[:, 2]] - P[I[:, 0]]))
        I = np.where(d[:, None] < 0, I[:, ::-1], I)
        o.ajouter("Clair", ((.55, .03, .02), BLANC, (.03, .12, .42))[k], P * .115 + (.62, .115, .48), I[np.abs(d) > 1e-9], P)
    o.ajouter("Clair", (.03, .28, .12), *tour([(.065, 0), (.095, .17), (.103, .172), (.103, .185), (.088, .185), (.06, .02)], 18, "y", (-.55, 0, .42)))
    o.ajouter("Clair", (.60, .20, .02), *barre([(-.55, .10, .42), (-.44, .30, .36)], .012, 7))
    m = o.marque()                                     # camion-benne
    o.ajouter("Clair", (.55, .36, .02), *boite((.02, .115, 0), (.22, .09, .15), .012))
    o.ajouter("Clair", (.45, .03, .02), *boite((.175, .12, 0), (.09, .12, .14), .018))
    for x in (-.05, .17):
        for s in (-1, 1):
            o.ajouter("Sombre", PLASTIQUE, *tour([(.04, -.018), (.045, -.012), (.045, .012), (.04, .018)], 14, "z", (x, .045, s * .075)))
    o.deplacer(np.array([.15, 0, -.68]), 2.3, m)


def brouette(o):
    """Brouette de chantier avec un fond de terre et une pelle."""
    haut = np.array([(-.40, .56, -.30), (.44, .60, -.33), (.44, .60, .33), (-.40, .56, .30)])
    bas = np.array([(-.26, .31, -.19), (.20, .31, -.20), (.20, .31, .20), (-.26, .31, .19)])
    c = haut.mean(0)
    dedans, fond = c + (haut - c) * .965, bas + (0, .012, 0)
    o.ajouter("Peinture", PLEIN, *O.orienter(np.r_[bas, haut, dedans, fond], np.array([t for k in range(4) for q in ((k, (k + 1) % 4, 4 + (k + 1) % 4, 4 + k), (4 + k, 4 + (k + 1) % 4, 8 + (k + 1) % 4, 8 + k),
             (8 + k, 8 + (k + 1) % 4, 12 + (k + 1) % 4, 12 + k)) for t in ((q[0], q[1], q[2]), (q[0], q[2], q[3]))] + [(0, 2, 1), (0, 3, 2), (12, 13, 14), (12, 14, 15)])), lisse=30)
    o.ajouter("Peinture", (.9, .9, .9), *barre(np.r_[haut, haut[:1]], .012, 6))
    P, I = galet((.02, .37, 0), (.27, .11, .20), 2.6, 20)
    P[:, 1] += .012 * np.sin(P[:, 0] * 31 + P[:, 2] * 27)
    o.ajouter("Sombre", (.085, .050, .028), P, I, lisse=40)
    for s in (-1, 1):
        o.ajouter("Metal", (.16, .10, .07), *barre([(.60, .20, s * .06), (.22, .29, s * .19), (-.30, .32, s * .22), (-.95, .60, s * .30)], .017, 8))
        o.ajouter("Sombre", PLASTIQUE, *barre([(-.80, .535, s * .285), (-.97, .608, s * .302)], .022, 8))
        o.ajouter("Metal", (.16, .10, .07), *barre([(-.22, .31, s * .21), (-.34, .012, s * .24), (-.12, .012, s * .24), (-.05, .30, s * .20)], .014, 7))
    o.ajouter("Sombre", PNEU, *tour([(.13, -.035), (.185, -.038), (.198, -.02), (.198, .02), (.185, .038), (.13, .035)], 24, "z", (.60, .198, 0)), lisse=50)
    o.ajouter("Metal", ACIER, *tour([(.125, -.02), (.125, .02)], 16, "z", (.60, .198, 0)))
    o.ajouter("Clair", (.24, .15, .08), *barre([(.08, .42, .05), (-.86, .92, .14)], .016, 8))
    o.ajouter("Metal", (.17, .15, .14), *boite((.16, .385, .045), (.24, .012, .20), .004))


def parpaings(o):
    """Tas de parpaings entamé, quelques-uns à terre : le chantier en attente."""
    al = np.random.default_rng(944)

    def bloc(x, y, z, cap):
        m = o.marque()
        t = np.array(BETON) * al.uniform(.72, 1.08)
        o.ajouter("Clair", t, *boite((0, .10, 0), (.49, .20, .195), .006))
        for k in (-.115, .115):
            o.ajouter("Sombre", (.045, .042, .038), *boite((k, .1995, 0), (.165, .004, .115), .001))
        o.deplacer(np.array([x, y, z]), cap, m)
    for k in range(4):
        for i in range(3):
            for j in range(4):
                if k == 3 and (i > 1 or j == 0 or (i, j) == (1, 3)) or (k == 2 and (i, j) == (2, 3)):
                    continue
                bloc((i - 1) * .505 + al.normal(0, .008), k * .2015, (j - 1.5) * .207 + al.normal(0, .006), al.normal(0, .025))
    for x, z, c in ((1.10, .32, .7), (1.05, -.30, 2.1), (-1.02, .55, .35)):
        bloc(x, 0, z, c)
    for k in range(5):
        o.ajouter("Metal", ROUILLE, *barre([(-1.2 + .02 * k, .012 + .012 * (k % 2), -.72 - .035 * k), (1.15 + .05 * k, .012, -.66 - .05 * k)], .009, 6))


def pots(o):
    """Trois pots sans leurs plantes, que 94b ajoute : deux en terre cuite, un en plastique noir."""
    for x, z, r, h, mat, c in ((0, 0, .20, .36, "Clair", TERRE_CUITE), (.46, .10, .15, .27, "Clair", (.36, .15, .075)), (.20, .42, .14, .25, "Sombre", (.025, .025, .026))):
        o.ajouter(mat, c, *tour([(r * .66, 0), (r * .69, .008), (r * .93, h * .80), (r * 1.03, h * .81), (r * 1.05, h * .84), (r * 1.05, h * .97), (r * 1.02, h), (r * .92, h), (r * .88, h * .88)], 26, "y", (x, 0, z)))
        o.ajouter("Sombre", TERREAU, *tour([(r * .87, h * .84), (r * .85, h * .885), (r * .4, h * .905)], 20, "y", (x, 0, z)))


# ---------------------------------------------------------------- parcs
def banc_pierre(o):
    """Dalle de basalte sur deux blocs : les bancs de pierre vus le long du front de mer en 2019."""
    o.ajouter("Clair", (.135, .130, .125), *rugueux(*boite((0, .425, 0), (1.95, .13, .52), .028), .07, .009, 1), lisse=38)
    for k, x in enumerate((-.62, .60)):
        P, I = rugueux(*prisme([(x - .19, 0, .05), (x + .17, 0, .05), (x + .15, .37, .06), (x - .16, .37, .06)], -.20, .20, biseau=.035), .07, .020, 2 + k)
        P[:, 1] = np.maximum(P[:, 1], 0)
        o.ajouter("Clair", (.105, .102, .100), P, I, lisse=38)


def jeux_enfants(o):
    """Portique à deux balançoires et toboggan à échelle. Pas de toit."""
    for x in (-1.9, 1.9):
        for s in (-1, 1):
            o.ajouter("Clair", (.03, .13, .36), *barre([(x, 2.28, s * .06), (x * 1.05, 0, s * .98)], .042, 10))
        o.ajouter("Clair", (.03, .13, .36), *barre([(x * 1.024, 1.15, -.54), (x * 1.024, 1.15, .54)], .026, 8))
    o.ajouter("Clair", (.50, .33, .02), *barre([(-2.05, 2.30, 0), (2.05, 2.30, 0)], .048, 12))
    for x, d in ((-.85, .10), (.80, -.05)):
        for s in (-1, 1):
            o.ajouter("Metal", (.24, .23, .22), *barre([(x + s * .23, 2.28, 0), (x + s * .22, .52, d)], .0085, 5))
        o.ajouter("Sombre", PNEU, *boite((x, .50, d), (.48, .035, .19), .014))
        o.ajouter("Sombre", (.085, .060, .040), *tour([(.55, 0), (.48, .006), (.2, .009)], 16, "y", (x, 0, 0)))       # terre tassée sous les pieds
    m = o.marque()                                     # toboggan, à côté
    A_ = []
    for x, y in ((-.55, 1.45), (-.25, 1.43), (0, 1.33), (.9, .72), (1.6, .30), (1.95, .19), (2.25, .175)):
        A_.append([(x, y - .02, -.26), (x, y + .16, -.27), (x, y + .16, -.24), (x, y, -.22), (x, y, .22), (x, y + .16, .24), (x, y + .16, .27), (x, y - .02, .26)])
    o.ajouter("Clair", (.50, .035, .02), *anneaux_u(A_), lisse=30)
    for s in (-1, 1):
        o.ajouter("Metal", (.36, .36, .35), *barre(courbe([(-1.15, 0, s * .27), (-.62, 1.42, s * .27), (-.55, 2.02, s * .27), (-.30, 2.02, s * .27), (-.15, 1.55, s * .27)], 22), .021, 8))
        o.ajouter("Metal", (.36, .36, .35), *barre([(-.18, 1.40, s * .25), (-.05, 0, s * .34)], .021, 8))
        o.ajouter("Metal", (.36, .36, .35), *barre([(1.98, .18, s * .20), (2.0, 0, s * .22)], .021, 8))
    for k in range(5):
        t = (k + .7) / 5.4
        o.ajouter("Metal", (.36, .36, .35), *boite((-1.15 + .53 * t, 1.42 * t, 0), (.10, .025, .53), .006))
    o.deplacer(np.array([.4, 0, 2.7]), .12, m)


def anneaux_u(A_):
    """Volume tendu entre des sections non convexes : ses deux bouts sont fermés en éventail par bandes."""
    A_ = np.asarray(A_, "f8")
    n, m = A_.shape[:2]
    bout = np.array([(0, 1, 2), (0, 2, 3), (0, 3, 7), (3, 4, 7), (4, 5, 7), (5, 6, 7)])
    return O.orienter(A_.reshape(-1, 3), np.r_[O.bandes(n, m), bout[:, ::-1], bout + (n - 1) * m])


# ---------------------------------------------------------------- plantes
def auti(a, H):
    """Auti (Cordyline fruticosa) : cannes nues groupées, chacune finie par un plumet de longues feuilles pourpres."""
    al = a.al
    for k in range(9):
        az, r = k * 2.4 + al.uniform(-.3, .3), .06 + .26 * np.sqrt(k / 9)
        pied, h = np.array([np.cos(az) * r, 0, np.sin(az) * r]), H * (.66 if k == 0 else al.uniform(.22, .62))
        tete = pied + np.array([np.cos(az), 0, np.sin(az)]) * al.uniform(.02, .16) + [0, h, 0]
        a.branche(np.array([pied - [0, .15, 0], (pied + tete) / 2 + al.normal(0, .015, 3), tete]), np.array([.017, .014, .012]), cotes=6)
        n = int(al.integers(17, 26))
        s = np.arange(n) / n                           # 0 : la plus jeune, au centre
        t = k + np.arange(n) * 2.39996
        lever = np.radians(80 - 78 * s ** .8 + al.normal(0, 6, n))
        avant = np.stack([np.cos(lever) * np.cos(t), np.sin(lever), np.cos(lever) * np.sin(t)], 1)
        base = tete + np.stack([0 * s, .05 - .16 * s, 0 * s], 1)
        long = al.uniform(.34, .50, n) * (.72 + .4 * np.sin(np.pi * np.clip(s + .1, 0, 1)))
        vert = s > al.uniform(.62, .95)                # les vieilles feuilles reverdissent
        for q, nature in ((~vert, "verte"), (vert, "seche")):
            a.feuilles("auti", base[q], avant[q], np.stack([0 * s, 1 + 0 * s, 0 * s], 1)[q] + al.normal(0, .15, (q.sum(), 3)), long[q], long[q] * .27, nature, .25 + .7 * al.random(q.sum()), .18)
    return np.array([0, H * .55, 0]), (.6, H * .5, .6)


def buisson(a, H, R, n, forme, taille, brin, brins, part, fleurs=None, haut=.40):
    """Arbuste en dôme. part : (nature, proportion) des feuilles d'une seconde couleur ; fleurs : (forme, nombre, taille)."""
    al = a.al
    centre = np.array([0, H * .50, 0])
    p = A.dome(al, n, centre, R * .84, H * haut, H * .42, creux=.25, bosses=.22)
    for k in range(6):
        a.charpente(np.array([al.normal(0, .06), -.1, al.normal(0, .06)]), p[k::6], .030, .006, .7, k=(2, 2, 2))
    a.touffes(forme, p, brin, taille, .22, brins, tombe=.12, face=.55, galbe=.16, part=part)
    if fleurs:
        f, m, t = fleurs
        dehors = unite((p - centre) / np.square([R, H * .45, R]))
        q = al.choice(np.flatnonzero(dehors[:, 1] > -.35), m)
        axe = unite(dehors[q] + al.normal(0, .35, (m, 3)) + [0, .2, 0])
        coeur = p[q] + dehors[q] * al.uniform(.12, .24, (m, 1)) + al.normal(0, .07, (m, 3))
        avant = unite(np.cross(axe, al.normal(0, 1, (m, 3))))
        l = t * al.uniform(.8, 1.2, m)
        a.feuilles(f, coeur - avant * l[:, None] / 2, avant, axe, l, l, "fleur")
    return centre, (R, H * .45, R)


def liane(a, H, n, forme, taille, brin, brins, fleurs=None):
    """Liane sur un panneau de clôture de 2 m sur 1 m, étiré à la hauteur voulue par la table : elle passe par-dessus, retombe des deux côtés et laisse voir la clôture par endroits."""
    al = a.al
    d = al.uniform(0, 6.28, 5)
    x = al.uniform(-1.06, 1.06, n)
    plein = np.clip(.62 + .34 * np.sin(x * 2.3 + d[0]) + .16 * np.sin(x * 6.1 + d[1]), .12, 1) * np.clip((1.12 - np.abs(x)) * 5, .3, 1)      # jusqu'où elle descend
    t = al.uniform(0, 1, n) ** 1.7
    y, cote = 1.04 - plein * t, np.where(al.random(n) < .5, -1., 1.)
    gonfle = .05 + .13 * np.sin(np.pi * np.clip(1 - t * .8, 0, 1)) * (.6 + .4 * np.sin(x * 3.7 + d[2]))
    haut = t < .16
    y = np.where(haut, 1.02 + al.uniform(0, .15, n) * plein, y)
    p = np.stack([x, y, np.where(haut, al.uniform(-.11, .11, n), cote * gonfle)], 1)
    for k in range(4):
        pied = al.uniform(-.9, .9)
        a.charpente(np.array([pied, -.05, al.choice([-.10, .10])]), p[np.argsort(np.abs(x - pied))[: n // 5]][k % 2::2], .013, .004, .7, k=(2, 2, 2))
    a.touffes(forme, p, brin, taille, .15, brins, tombe=.30, face=.55, galbe=.16)
    if fleurs:
        f, m, g = fleurs
        q = al.choice(n, m)
        axe = unite(np.stack([al.normal(0, .3, m), .3 + al.random(m), np.where(haut[q], al.normal(0, .5, m), cote[q])], 1))
        coeur, avant, l = p[q] + axe * al.uniform(.08, .17, (m, 1)) + al.normal(0, .05, (m, 3)), unite(np.cross(axe, al.normal(0, 1, (m, 3)))), g * al.uniform(.8, 1.2, m)
        a.feuilles(f, coeur - avant * l[:, None] / 2, avant, axe, l, l, "fleur")
    return np.array([0, .75, 0]), (1.1, .5, .28)


# nom : (fonction, hauteur, arguments, graine, couleurs). Longueurs de feuilles : auti 30-60 cm, croton 8-25 cm, bougainvillier 4-10 cm, tiare tahiti 5-15 cm (flores, de mémoire)
PLANTES = {
    "auti": (auti, 1.55, (), 9401, A.c((.155, .012, .030), (.12, .095, .070), seche=(.050, .062, .018))),
    "croton": (buisson, 1.25, (.62, 70, "croton", (.17, .052), 9, 5, ("seche", .38)), 9402, A.c((.23, .185, .014), (.10, .08, .06), seche=(.25, .030, .010))),
    "bougainvillier": (buisson, 1.9, (1.25, 120, "bougainvillier", (.075, .05), 7, 7, None, ("bractees", 1500, .072)), 9403, A.c((.045, .092, .020), (.10, .075, .05), fleur=(.50, .018, .19))),
    "tiare": (buisson, 1.35, (.75, 95, "tiare", (.115, .055), 8, 6, None, ("etoile_tiare", 42, .085)), 9404, A.c((.034, .080, .018), (.10, .085, .07), fleur=(.70, .69, .58))),
    # posées sur les clôtures par 94a_abords.py
    "liane": (liane, 1.20, (165, "purau", (.088, .066), 7, 6), 9405, A.c((.046, .100, .018), (.09, .07, .05))),
    "liane_fleurie": (liane, 1.20, (150, "bougainvillier", (.070, .048), 7, 7, ("bractees", 620, .070)), 9406, A.c((.043, .090, .020), (.10, .075, .05), fleur=(.50, .022, .17))),
}


LIMBES = {"auti": "palme", "croton": "goyavier", "bougainvillier": "purau", "tiare": "mape", "liane": "purau", "liane_fleurie": "purau"}          # image des nervures (limbes.py)


def planter(nom):
    fonction, H, args, graine, couleurs = PLANTES[nom]
    a = A.Arbre(graine, 1.)
    a.nom = nom
    centre, axes = fonction(a, H, *args)
    parties = A.terminer(a, np.asarray(centre, "f8"), np.asarray(axes, "f8"))
    e = H / parties[0]["sommets"][:, 1].max()
    for p in parties:
        p["sommets"] = p["sommets"] * e
        p["couleur"], p["rugosite"] = couleurs["feuille" if p["nom"] == "Feuillage" else "ecorce"], .6
    parties[0]["sommets"][:, 1] = np.maximum(parties[0]["sommets"][:, 1], .015)
    ecrire_glb(SORTIE / f"{nom}.tmp", parties)
    O.deposer(SORTIE / f"{nom}.tmp", SORTIE / f"{nom}.glb")
    P = parties[0]["sommets"]
    return {"nom": nom, "fichier": f"{nom}.glb", "plante": True, "hauteur_m": round(float(P[:, 1].max()), 2), "rayon_m": round(float(np.percentile(np.hypot(P[:, 0], P[:, 2]), 98)), 2),
            "triangles": int(sum(len(p["triangles"]) for p in parties)), "couleurs": couleurs, "limbe": LIMBES[nom], "licence": O.LICENCE}


# ---------------------------------------------------------------- catalogue
# nom : (famille de 77_objets, fonction, arguments, dimensions visées, teintes de la planche), puis la palette d'instance de M_Objet (ue/habillage.py)
COQUES, VIVES, UNI = O.COQUES, O.VIVES, []
OBJETS = {
    "voilier_croisiere": ("bateau", voilier_croisiere, (), (12.4, None, None), COQUES), "yacht": ("bateau", yacht, (), (16., None, None), COQUES),
    "chaland": ("bateau", chaland, (), (14., None, None), O.teintes((1, (.06, .075, .085)))), "vaa": ("rue", vaa, (), (13.4, None, None), VIVES),
    "bitte": ("rue", bitte, (), (None,) * 3, UNI), "bitte_marina": ("rue", bitte_marina, (), (None,) * 3, UNI), "borne_ponton": ("rue", borne_ponton, (), (None,) * 3, UNI),
    "taquet_amarre": ("rue", taquet_amarre, (), (None,) * 3, UNI), "defense_pneu": ("quai", defense_pneu, (), (None,) * 3, UNI), "echelle_quai": ("quai", echelle, (), (None,) * 3, UNI),
    "bouee_couronne": ("rue", bouee_couronne, (), (None,) * 3, UNI), "casiers": ("rue", casiers, (), (None,) * 3, VIVES),
    "etendoir": ("quai", etendoir, (), (None,) * 3, UNI), "table_jardin": ("rue", table_jardin, (), (None,) * 3, COQUES), "barbecue": ("rue", barbecue, (), (None,) * 3, UNI),
    "jouets": ("rue", jouets, (), (None,) * 3, VIVES), "brouette": ("rue", brouette, (), (None,) * 3, VIVES), "parpaings": ("rue", parpaings, (), (None,) * 3, UNI),
    "pots": ("rue", pots, (), (None,) * 3, UNI), "banc_pierre": ("rue", banc_pierre, (), (None,) * 3, UNI), "jeux_enfants": ("quai", jeux_enfants, (), (None,) * 3, UNI),
}
PALETTE = {"voilier_croisiere": "bateau", "yacht": "bateau", "vaa": "bateau", "table_jardin": "bateau", "chaland": "cloture", "casiers": "conteneur", "jouets": "conteneur", "brouette": "conteneur"}      # sinon « autre » : blanc
O.OBJETS |= OBJETS


def fabriquer(nom):
    if nom in PLANTES:
        return planter(nom)
    famille, fonction, args, vise, couleurs = OBJETS[nom]
    o = O.Objet()
    fonction(o, *args)
    return O.finir(o, nom, {"famille": famille, "palette": PALETTE.get(nom, "autre"), "vise_m": vise, "teintes": couleurs, "licence": O.LICENCE})


def produire(voulus):
    SORTIE.mkdir(parents=True, exist_ok=True)
    f = SORTIE / "jardin.json"
    fiches = {x["nom"]: x for x in json.loads(f.read_text(encoding="utf-8"))["objets"]} if f.exists() and voulus else {}
    with ProcessPoolExecutor(3) as ex:
        fiches |= {x["nom"]: x for x in ex.map(fabriquer, voulus or [*OBJETS, *PLANTES])}
    liste = [fiches[n] for n in [*OBJETS, *PLANTES] if n in fiches]
    f.write_text(json.dumps({"unites": "mètres, Y vers le haut (glTF), avant vers +X", "proportions": "objets courants, écrites de mémoire, non mesurées", "objets": liste}, indent=1, ensure_ascii=False), encoding="utf-8")
    for x in liste:
        if not voulus or x["nom"] in voulus:
            print(f"{x['nom']:18}", x.get("dimensions_m") or (x["hauteur_m"], x["rayon_m"]), x["triangles"], ", ".join(x.get("matieres", ["Feuillage", "Ecorce"])))


def controler(voulus):
    r = {}
    for x in json.loads((SORTIE / "jardin.json").read_text(encoding="utf-8"))["objets"]:
        if x.get("plante") or voulus and x["nom"] not in voulus:
            continue
        d = O.fautes_de(x)
        if x["famille"] == "quai":                     # pend sous l'arête du quai, ou s'enfonce dans la terre
            d = [q for q in d if not q.startswith("base")]
        if d:
            r[x["nom"]] = d
    print("défauts :", json.dumps(r, ensure_ascii=False, indent=1) if r else "aucun")


def vignette(x):
    from PIL import Image, ImageDraw, ImageFont
    if x.get("plante"):
        A.VARIANTES[x["nom"]] = (None,) * 6
        A.COULEURS[None] = x["couleurs"]
        im = Image.fromarray(np.asarray(A.image(x["nom"], 1280, 960, .30)).astype("u1")).resize((640, 480), Image.LANCZOS)
        t = f"{x['nom']}  h {x['hauteur_m']} r {x['rayon_m']}  {x['triangles'] / 1000:.0f} k"
    else:
        c = [y["couleur"] for y in x["teintes"]]
        im = Image.fromarray(O.image(x["nom"], 1280, 960, .75, teinte=c[len(x["nom"]) % len(c)] if c else None).astype("u1")).resize((640, 480), Image.LANCZOS)
        t = f"{x['nom']}  {' x '.join(f'{v:.2f}' for v in x['dimensions_m'])}  {x['triangles'] / 1000:.1f} k"
    ImageDraw.Draw(im).text((6, 4), t, fill=(0, 0, 0), font=ImageFont.load_default(16))
    return im


def planche(voulus):
    from PIL import Image
    l = [x for x in json.loads((SORTIE / "jardin.json").read_text(encoding="utf-8"))["objets"] if not voulus or x["nom"] in voulus]
    with ProcessPoolExecutor(3) as ex:
        images = list(ex.map(vignette, l))
    c = min(3, len(images))
    page = Image.new("RGB", (c * 640, -(-len(images) // c) * 480), (255, 255, 255))
    for i, im in enumerate(images):
        page.paste(im, (i % c * 640, i // c * 480))
    PLANCHE.parent.mkdir(parents=True, exist_ok=True)
    page.save(PLANCHE)
    print(PLANCHE, page.size)


if __name__ == "__main__":
    noms = [x for x in sys.argv[1:] if x in OBJETS or x in PLANTES]
    for etape in [x for x in sys.argv[1:] if x not in noms] or ["produire", "controler", "planche"]:
        globals()[etape](noms)
