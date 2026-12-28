"""Ce que les gens accrochent aux bâtiments : linge, chaises et plantes de balcon, paraboles, antennes, stores de boutique, coffrets, câbles,
boîtes aux lettres, hublots de porte, affichettes, tags et fresques abstraits.

Tout est déduit : rien n'est relevé. La fréquence du linge, des plantes, des paraboles et des stores est comptée sur soixante vues de rue libres de
2025 (docs/habillage.md) ; celle des coffrets, boîtes aux lettres et hublots est supposée ; tags et fresques : un par quartier. Chaque objet s'appuie sur ce que
dessinent déjà la matière des murs (ue/bati.py) et 87_volumes.py : même tirage, donc même place. Rien n'est posé par terre, ni à moins de 4 m au-dessus d'une chaussée.
Sorties : produits/modeles/bati/*.glb et bati.json, Donnees/instances_bati.bin, produits/gltf/habillage/SM_{bati,tags}_*.glb,
produits/gltf/habillage_{bati,tags}.json, docs/rapports/bati.json
Usage : python scripts/93_bati.py [modeles] [pose]        après 76, 78, 79, 81, 83, 87, 89, 91 et 93_bati_images.py ; trois minutes
"""
import importlib
import json
import struct
import sys
from collections import Counter

import geopandas as gpd
import numpy as np
import shapely
from scipy.sparse import coo_matrix
from scipy.sparse.csgraph import connected_components

from commun import CARRE, CARRE_X0, CARRE_Y0, ORIGINE, PRODUITS, RAPPORTS, en_metres
from maillage import Sol, ecrire_glb, lire_glb

V = importlib.import_module("87_volumes")
R = V.R
SORTIE = PRODUITS / "modeles" / "bati"
H = V.hasard
MONUMENTS = importlib.import_module("80_monuments").SANS_AJOUT           # modelés un par un : rien n'y est ajouté
# Distance d'effacement, en mètres
MODELES = {"linge_a": 170, "linge_b": 190, "linge_c": 170, "habit_a": 130, "habit_b": 130, "chaise": 110, "table": 90, "plante_a": 150, "plante_b": 160, "jardiniere": 130,
           "parabole": 240, "antenne": 260, "coffret": 90, "boites": 80, "hublot": 100}
# Part des tableaux de balcon, comptée sur environ soixante-dix travées ; les chaises et les nattes, à peine visibles d'en bas, sont supposées
BALCONS = (("linge", .09), ("corde", .07), ("plantes", .11), ("chaises", .12), ("parabole", .015), ("natte", .03))
VERS_SATELLITE = np.radians(90. - 300.)        # azimut 300°, 52° au-dessus de l'horizon : satellite à 177° O, le plus reçu dans les îles
QUARTIER = 500.                                # m : un tag ou une fresque, pas plus, par case de ce côté
BAS_PAYS = 45.                                 # m : aucune vue ne montre de tag au-dessus
PASSE = 2.15                                   # m : hauteur libre sous un store


# ---------------------------------------------------------------- modèles : mètres, Y vers le haut, devant vers +X
def modeles():
    O = importlib.import_module("77_objets")
    ALU, GRIS, NOIR, ROUILLE = (.42, .43, .43), (.36, .36, .35), (.03, .03, .032), (.16, .085, .05)
    liste = []

    class Modele:
        def __init__(self, nom):
            self.nom, self.m = nom, {}

        def plus(self, P, I, rvb, teint=0., mat="Bati", lisse=40):
            P, N, I = O.lisser(np.asarray(P, "f8"), np.asarray(I, "i8"), lisse)
            c = np.broadcast_to(np.r_[np.asarray(rvb, "f8"), teint] if np.ndim(rvb) == 1 else rvb, (len(P), 4))
            self.m.setdefault(mat, []).append((P, N, I, c))

        def nappe(self, G, rvb, teint=1., epais=.012):
            """Tissu : grille de points n x m x 3, fermée par une seconde peau. rvb et teint : une valeur, ou une par colonne."""
            n, m = G.shape[:2]
            a = np.arange(n * m).reshape(n, m)
            I = np.concatenate([np.stack([a[:-1, :-1], a[1:, :-1], a[1:, 1:]], -1).reshape(-1, 3), np.stack([a[:-1, :-1], a[1:, 1:], a[:-1, 1:]], -1).reshape(-1, 3)])
            nor = np.cross(np.gradient(G, axis=0), np.gradient(G, axis=1))
            nor /= np.maximum(np.linalg.norm(nor, axis=2), 1e-9)[..., None]
            c = np.broadcast_to(np.concatenate([np.broadcast_to(rvb, (m, 3)), np.broadcast_to(np.reshape(teint, (-1, 1)), (m, 1))], 1), (n, m, 4)).reshape(-1, 4)
            tour = np.concatenate([a[0], a[1:, -1], a[-1, -2::-1], a[-2:0:-1, 0]])
            for s in (1, -1):
                self.m.setdefault("Bati", []).append(((G + s * nor * epais / 2).reshape(-1, 3), (s * nor).reshape(-1, 3), I[:, ::s], c))
            P = np.concatenate([(G + nor * epais / 2).reshape(-1, 3)[tour], (G - nor * epais / 2).reshape(-1, 3)[tour]])       # l'ourlet
            k, i = len(tour), np.arange(len(tour))
            j = (i + 1) % k
            self.m["Bati"].append((*[(p, q, t) for p, q, t in [O.lisser(P, np.r_[np.c_[i, i + k, j + k], np.c_[i, j + k, j]], 60)]][0], None))
            p = self.m["Bati"][-1]
            self.m["Bati"][-1] = (*p[:3], np.broadcast_to(c[tour[0]], (len(p[0]), 4)))

        def poser(self, forme, rvb, **k):
            self.plus(*forme, rvb, **k)

        def finir(self):
            parts = []
            for mat, l in self.m.items():
                debut = np.cumsum([0] + [len(p) for p, *_ in l[:-1]])
                parts.append({"nom": mat, "sommets": np.concatenate([p for p, *_ in l]), "normales": np.concatenate([n for _, n, _, _ in l]),
                              "triangles": np.concatenate([i + d for (_, _, i, _), d in zip(l, debut)]), "rugosite": .75, "couleur": (1, 1, 1),
                              "couleurs": np.round(np.clip(np.concatenate([c for *_, c in l]), 0, 1) * 255).astype("u1")})
            SORTIE.mkdir(parents=True, exist_ok=True)
            ecrire_glb(SORTIE / f"{self.nom}.tmp", parts)
            O.deposer(SORTIE / f"{self.nom}.tmp", SORTIE / f"{self.nom}.glb")
            b = np.concatenate([p["sommets"] for p in parts])
            liste.append({"nom": self.nom, "fichier": f"{self.nom}.glb", "dimensions_m": np.round(np.ptp(b, axis=0), 3).tolist(), "bas_m": round(float(b[:, 1].min()), 3),
                          "triangles": int(sum(len(p["triangles"]) for p in parts)), "matieres": [p["nom"] for p in parts]})

    # Linge à cheval sur une rampe : le haut de la rampe est à l'origine
    def linge(nom, large, devant, derriere, selle, graine, bandes):
        rng, o = np.random.default_rng(graine), Modele(nom)
        z = np.linspace(-large / 2, large / 2, int(large / .045) + 1)
        s = np.concatenate([np.linspace(-derriere, 0, 9)[:-1], np.linspace(0, 1, 7), 1 + np.linspace(0, devant, 14)[1:]])
        ph = rng.uniform(0, 6.28, 4)
        G = np.zeros((len(s), len(z), 3))
        for k, v in enumerate(s):
            if v < 0:
                x, y, a = -selle - .006, v, -v
            elif v <= 1:
                x, y, a = selle * np.cos(np.pi * (1 - v)), .014 + .010 * np.sin(np.pi * v), 0.
            else:
                x, y, a = selle + .006, -(v - 1), v - 1
            pli = (.020 * np.sin(z * 17 + ph[0]) + .014 * np.sin(z * 31 + ph[1]) + .012 * np.sin(z * 7 + ph[2])) * min(a * 3.2, 1.)
            G[k] = np.c_[x + np.sign(x) * (.020 * min(a * 3, 1) + pli + .012), np.full(len(z), y) - .035 * a * np.sin(z * 2.2 + ph[3]), z * (1 - .05 * min(a, 1))]
        motif = np.floor((z / large + .5) * 9) % 2 if bandes else np.zeros(len(z))
        o.nappe(G, (.66, .65, .62), 1. - .85 * motif)
        o.finir()
    linge("linge_a", .62, .58, .40, .035, 1, True)
    linge("linge_b", 1.45, .74, .52, .035, 2, False)
    linge("linge_c", 1.05, .66, .48, .095, 3, True)

    # Vêtements sur une corde : la corde passe à l'origine
    def etoffe(o, profil, centre, graine, teint=1., rvb=(.66, .65, .62)):
        """profil : (hauteur, demi-largeur) du haut vers le bas."""
        rng, p = np.random.default_rng(graine), np.array(profil, "f8")
        ph = rng.uniform(0, 6.28, 3)
        u = np.linspace(-1, 1, 15)
        G = []
        for y, w in p:
            z = centre + u * w
            G.append(np.c_[.022 * np.sin(z * 26 + ph[0]) * min(-y * 3, 1) + .018 * np.sin(z * 11 + ph[1] + y * 4) + .03 * y * np.sin(ph[2]), np.full(15, y) - .012 * np.cos(u * np.pi * 2), z])
        o.nappe(np.array(G), rvb, teint)
        for s in (-.8, .8):                                                                      # pinces
            o.poser(O.boite((0, .012, centre + s * p[0, 1]), (.018, .055, .016)), (.34, .20, .09))
    o = Modele("habit_a")
    etoffe(o, [(0, .21), (-.05, .40), (-.13, .41), (-.22, .38), (-.23, .245), (-.35, .235), (-.50, .24), (-.66, .25)], 0, 11)
    o.finir()
    o = Modele("habit_b")
    etoffe(o, [(0, .20), (-.12, .21), (-.24, .215)], 0, 12)
    etoffe(o, [(-.23, .098), (-.40, .10), (-.62, .105)], -.115, 13)
    etoffe(o, [(-.23, .098), (-.40, .10), (-.62, .105)], .115, 14)
    o.finir()

    # Chaise de jardin en plastique, d'un seul moule
    o, P = Modele("chaise"), (.62, .62, .60)
    o.poser(O.boite((.01, .425, 0), (.44, .025, .43), .010), P, teint=1)
    for z in (-1, 1):
        o.poser(O.barre([(.20, .42, z * .19), (.235, .20, z * .215), (.25, 0, z * .225)], [.022, .019, .017], 6), P, teint=1)
        o.poser(O.barre([(-.20, .42, z * .19), (-.25, .18, z * .215), (-.27, 0, z * .225)], [.022, .019, .017], 6), P, teint=1)
        o.poser(O.barre(O.courbe([(.235, .42, z * .225), (.245, .60, z * .245), (.17, .655, z * .25), (-.10, .665, z * .245), (-.265, .70, z * .20)], 12), .017, 6), P, teint=1)
        o.poser(O.barre([(-.20, .42, z * .195), (-.265, .66, z * .20), (-.30, .82, z * .165)], [.020, .019, .018], 6), P, teint=1)
    o.poser(O.barre(O.courbe([(-.30, .82, -.165), (-.315, .865, -.09), (-.32, .875, 0), (-.315, .865, .09), (-.30, .82, .165)], 11), .019, 6), P, teint=1)
    for z in np.linspace(-.125, .125, 5):
        o.poser(O.barre([(-.205, .43, z), (-.262, .66, z), (-.315, .86, z)], .0135, 5), P, teint=1)
    o.finir()
    o = Modele("table")
    o.poser(O.tour([(.36, .700), (.375, .708), (.375, .722), (.365, .728)], 28), P, teint=1)
    for a in np.arange(4) * np.pi / 2 + .785:
        c, s = np.cos(a), np.sin(a)
        o.poser(O.barre([(.22 * c, .70, .22 * s), (.25 * c, .35, .25 * s), (.30 * c, 0, .30 * s)], [.022, .018, .016], 6), P, teint=1)
    o.poser(O.tour([(.030, .728), (.034, .76), (.030, .80), (.012, .845), (.012, .88)], 12, centre=(.12, 0, .08)), (.10, .16, .07))
    o.poser(O.tour([(.032, .728), (.036, .80), (.034, .81)], 12, centre=(-.10, 0, -.12)), (.55, .54, .50))
    o.finir()

    # Plantes en pot
    def feuille(base, cap, longueur, large, monte, tombe, n=7):
        """Ruban plié sur sa nervure, qui monte puis retombe."""
        t = np.linspace(0, 1, n)
        r, y = longueur * t * (1 - .25 * t * tombe), monte * longueur * t - tombe * longueur * t ** 2.2
        w = large * np.sin(np.pi * np.clip(t * .94 + .06, 0, 1)) ** .7
        d, l = np.array([np.cos(cap), 0, np.sin(cap)]), np.array([-np.sin(cap), 0, np.cos(cap)])
        axe = np.asarray(base) + r[:, None] * d + np.c_[0 * t, y, 0 * t]
        return np.stack([axe + l * w[:, None] + [0, 1, 0] * (w * .35)[:, None], axe, axe - l * w[:, None] + [0, 1, 0] * (w * .35)[:, None]], 1)

    def pot(o, r, h, rvb):
        o.poser(O.tour([(r * .74, 0), (r * .98, h * .86), (r * 1.08, h * .87), (r * 1.08, h), (r * .95, h), (r * .90, h * .88)], 18), rvb)
        o.poser(O.tour([(r * .90, h * .84), (r * .90, h * .87)], 14), (.045, .032, .022))
    o, rng = Modele("plante_a"), np.random.default_rng(21)
    pot(o, .17, .28, (.30, .115, .055))
    for k in range(46):
        a, h = k * 2.4, .28 + .42 * (k / 46) ** .8
        v = rng.uniform(.75, 1.25)
        o.nappe(feuille((.03 * np.cos(a), h, .03 * np.sin(a)), a, rng.uniform(.20, .34), rng.uniform(.030, .048), rng.uniform(.5, 1.3), rng.uniform(.5, 1.1), 6),
                (np.array([.060, .150, .035]) if k % 5 else np.array([.24, .085, .035])) * v, 0., .004)
    for s in (0, 2.1, 4.2):
        o.poser(O.barre([(0, .24, 0), (.05 * np.cos(s), .72, .05 * np.sin(s))], .010, 5), (.09, .065, .035))
    o.finir()
    o, rng = Modele("plante_b"), np.random.default_rng(22)
    pot(o, .19, .32, (.42, .41, .38))
    for k in range(9):
        a, h = k * 2.4 + rng.uniform(-.2, .2), rng.uniform(.95, 1.35)
        out = rng.uniform(.22, .48)
        t = np.linspace(0, 1, 13)
        tige = np.c_[out * t ** 1.8 * np.cos(a), .30 + h * t - .22 * h * t ** 4, out * t ** 1.8 * np.sin(a)]
        o.poser(O.barre(tige, np.linspace(.0095, .006, 13), 5), (.14, .17, .045))
        for i in range(4, 13):
            for s in (-1, 1):
                o.nappe(feuille(tige[i], a + s * (1.25 - .06 * i), .30 * (1 - .06 * abs(i - 7)), .014, .28, .55, 4), np.array([.075, .165, .040]) * rng.uniform(.8, 1.25), 0., .004)
    o.finir()
    o, rng = Modele("jardiniere"), np.random.default_rng(23)
    o.poser(O.boite((0, .085, 0), (.17, .17, .72), .012), (.33, .13, .065))
    for k in range(60):
        z, a = rng.uniform(-.32, .32), rng.uniform(0, 6.28)
        o.nappe(feuille((.02 * np.cos(a), .16, z), a, rng.uniform(.13, .24), rng.uniform(.016, .026), rng.uniform(.4, 1.3), rng.uniform(.6, 1.6), 5), np.array([.065, .155, .045]) * rng.uniform(.7, 1.3), 0., .004)
    for k in range(16):
        c = np.array([rng.uniform(-.09, .11), rng.uniform(.20, .31), rng.uniform(-.33, .33)])
        for i in range(5):
            o.nappe(feuille(c, i * 1.2566, .038, .012, .5, .3, 4), [(.55, .05, .06), (.60, .34, .42), (.62, .60, .56)][k % 3], 0., .004)
    o.finir()

    # Parabole : le pied à l'origine, contre son support
    o, e = Modele("parabole"), np.radians(52.)
    c, s = np.cos(e), np.sin(e)
    tourner = lambda P: np.c_[P[:, 0] * c - P[:, 1] * s, P[:, 0] * s + P[:, 1] * c, P[:, 2]]
    r = np.linspace(0, .33, 7)
    P, I = O.tour([*[(q, .30 * q * q) for q in r[1:]], (.338, .30 * .33 ** 2 + .004), (.330, .30 * .33 ** 2 - .008), *[(q, .30 * q * q - .012) for q in r[:0:-1]]], 30, "x")
    centre = np.array([.16, .38, 0])
    o.plus(tourner(P) + centre, I, (.50, .50, .48))
    o.plus(*(lambda q: (tourner(q[0]) + centre, q[1]))(O.barre([(.02, -.31, 0), (.18, -.26, 0), (.37, -.10, 0)], .009, 6)), GRIS)
    o.plus(*(lambda q: (tourner(q[0]) + centre, q[1]))(O.tour([(.030, 0), (.030, .05), (.022, .06), (.022, .11)], 12, "x", (.33, -.09, 0))), (.50, .50, .48))
    o.poser(O.barre([(0, -.05, 0), (0, .30, 0), (.10, .36, 0)], .017, 8), GRIS)
    o.poser(O.boite((.0, .02, 0), (.05, .16, .10)), GRIS)
    o.finir()
    # Antenne de télévision en râteau, sur son mât
    o = Modele("antenne")
    o.poser(O.barre([(0, -.15, 0), (0, 2.1, 0)], .017, 8), ALU)
    o.poser(O.barre([(-.42, 1.98, 0), (.62, 1.98, 0)], .011, 6), ALU)
    for i, x in enumerate(np.linspace(-.30, .58, 10)):
        l = .17 - .006 * i if i else .28
        o.poser(O.barre([(x, 1.98, -l), (x, 1.98, l)], .0075, 5), ALU)
    for y in (-.12, .12):
        for i in range(3):
            o.poser(O.barre([(-.42 - .02 * i, 1.98 + y * (1 + .5 * i), -.26), (-.42 - .02 * i, 1.98 + y * (1 + .5 * i), .26)], .0075, 5), ALU)
    o.poser(O.barre(O.courbe([(.02, 1.90, 0), (.05, 1.2, .02), (.02, .5, 0), (.03, -.05, 0)], 9), .008, 5), NOIR)
    o.finir()
    # Coffret de compteur : le mur est en x = 0, le milieu à l'origine
    o = Modele("coffret")
    o.poser(O.boite((.08, 0, 0), (.16, .46, .32), .012), (.42, .42, .40))
    o.poser(O.boite((.163, -.01, 0), (.010, .40, .27), .003), (.38, .38, .365))
    o.poser(O.boite((.170, .07, 0), (.006, .13, .16)), (.05, .055, .06))
    o.poser(O.boite((.172, -.12, .10), (.012, .03, .018)), NOIR)
    for z in (-.07, .06):
        o.poser(O.barre([(.05, .22, z), (.05, .62, z)], .013, 6), (.30, .30, .295))
    o.poser(O.barre([(.05, -.22, 0), (.05, -.60, 0)], .016, 6), (.30, .30, .295))
    o.finir()
    # Boîtes aux lettres : deux rangs de trois, dans un cadre
    o = Modele("boites")
    o.poser(O.boite((.10, 0, 0), (.20, .56, .84), .006), (.20, .20, .20))
    for i in range(3):
        for j in range(2):
            y, z = -.13 + .26 * j, -.27 + .27 * i
            o.poser(O.boite((.203, y, z), (.012, .24, .25), .003), (.62, .61, .58), teint=1)
            o.poser(O.boite((.211, y + .075, z), (.012, .035, .17), .003), ALU)
            o.poser(O.boite((.211, y - .02, z), (.006, .035, .075)), (.60, .60, .58))
            o.poser(O.tour([(.009, 0), (.009, .008)], 8, "x", (.208, y - .08, z + .08)), ALU)
    o.finir()
    # Hublot de porte : allumé la nuit comme les autres lampes
    o = Modele("hublot")
    o.poser(O.tour([(.105, 0), (.112, .010), (.108, .035), (.090, .045)], 22, "x"), (.40, .40, .385))
    o.poser(O.tour([(.088, .040), (.080, .070), (.050, .092), (.015, .098)], 22, "x"), (1., .80, .55), teint=1, mat="Lampe")
    for z in (-.035, .035):
        o.poser(O.barre(O.courbe([(.040, -.098, z), (.090, -.05, z), (.103, 0, z), (.090, .05, z), (.040, .098, z)], 9), .0075, 5), (.40, .40, .385))
    o.finir()
    (SORTIE / "bati.json").write_text(json.dumps({"objets": liste}, indent=1, ensure_ascii=False), encoding="utf-8")
    assert [o["nom"] for o in liste] and set(o["nom"] for o in liste) == set(MODELES)
    for o in liste:
        print(o["nom"], o["dimensions_m"], o["triangles"])


# ---------------------------------------------------------------- pose
class Pose:
    def __init__(self):
        self.i, self.noms = [], list(MODELES)
        self.compte, self.refus = Counter(), Counter()

    def objet(self, nom, p, cap, teinte=0., large=1., haut=1.):
        """p : est, nord, altitude. cap : direction du devant, en radians depuis l'est."""
        self.i.append((self.noms.index(nom), 100 * (p[0] - ORIGINE[0]), 100 * (ORIGINE[1] - p[1]), 100 * p[2], -np.degrees(cap), large, haut, np.clip(teinte, 0, .999)))
        self.compte[nom] += 1


def fleurs_des_monuments():
    """Les jardinières de la mairie, dessinées vides par 80_monuments.py : le bac de terre cuite est caché dans le leur."""
    p = np.load(R.S.SORTIE / "fleurs_monuments.npy")
    t = np.zeros(len(p), importlib.import_module("76_planter").T_INSTANCE)
    t["modele"] = list(MODELES).index("jardiniere")
    t["x"], t["y"], t["z"] = 100 * (p[:, 0] - ORIGINE[0]), 100 * (ORIGINE[1] - p[:, 1]), 100 * p[:, 2] - 17.5
    t["lacet"], t["large"], t["haut"] = -np.degrees(p[:, 3]), 1., 1.7 + .2 * (np.arange(len(p)) % 3)
    t["z"] -= 17. * (t["haut"] - 1)
    return t


def lieu(m, u, v, w):
    return np.r_[m["a"] + m["t"] * u + m["n"] * w, m["z0"] + v]


def pied_en(m, u):
    return m["pied"][0] + (m["pied"][1] - m["pied"][0]) * np.clip(u / m["L"], 0, 1)


# Teintes de la palette de ue/habillage.py (M_Bati) : 16 cases
teinte = lambda k: (k + .5) / 16
LINGE = [0, 0, 1, 1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11]
PLASTIQUE = [0, 0, 0, 0, 1, 12, 4]
TOILES = [((.62, .60, .55), (.40, .05, .035)), ((.62, .60, .55), (.05, .13, .30)), ((.62, .60, .55), (.05, .20, .11)), ((.64, .60, .50), (.60, .24, .04)), ((.55, .48, .35),) * 2, ((.045, .10, .20),) * 2,
          ((.36, .045, .035),) * 2, ((.045, .13, .085),) * 2, ((.60, .25, .05),) * 2, ((.05, .05, .052),) * 2, ((.62, .55, .30), (.60, .58, .52))]
PAILLE = (112, 84, 48)


def balcon(P, vol, m, baies):
    """Rampe, corde à linge, plantes et sièges, travée par travée, sur les balcons de 87_volumes.py."""
    T, hf, wb, L, B = m["teinte"], m["hf"], m["wb"], m["L"], V.BALCON
    cap, pied = np.arctan2(m["n"][1], m["n"][0]), m["pied"].max()
    plein, cloisons = m["r3"] < .45, H(4., 21., T) < .7
    niveau = max(int(np.ceil((pied - .6) / hf)), 0)
    g = int(m["a"][0] * 7 + m["a"][1] * 13) % 251                     # deux bâtiments de même teinte ne se ressemblent plus
    for k in range(niveau + 1, m["etages"]):
        z = k * hf
        if z - pied < 2.3 or z < m["bas"] + .3:
            continue
        for i in range(m["nb"]):
            cime = V.sommet(m, i * wb, (i + 1) * wb)
            if cime < z + V.SUR_BALCON:                               # pas de mur ici, donc pas de balcon
                continue
            dessus = (k + 1) * hf - .16 if k + 1 < m["etages"] and cime > (k + 1) * hf + V.SUR_BALCON else None
            h = lambda c: H(i + .5, k * 3 + c + .5, (T * 7 + g) % 251)
            x, a, genre = h(140.), 0., None
            for nom, part in BALCONS:
                a += part
                if x < a:
                    genre = nom
                    break
            if genre is None:
                continue
            bache, clim = H(i + .5, k + 40.5, T) < .10 and not plein, H(i + .5, k + 40.5, T) > .72
            u0, u1 = i * wb + (1.20 if clim else .22), (i + 1) * wb - .22
            if u1 - u0 < .7:
                continue
            c = [0, 0, 0]
            if genre == "linge" and not bache:
                n = 1 + (h(150.) < .4 and u1 - u0 > 2.2)
                for j in range(n):
                    nom = "linge_c" if plein else "linge_b" if h(151. + j) < .5 else "linge_a"
                    d = {"linge_a": .33, "linge_b": .75, "linge_c": .55}[nom]
                    if u1 - u0 < 2 * d:
                        continue
                    a, b = u0 + (u1 - u0) * j / n + d, u0 + (u1 - u0) * (j + 1) / n - d
                    P.objet(nom, lieu(m, a + (b - a) * h(153. + j) if b > a else (u0 + u1) / 2, z + (.98 if plein else 1.02), B - .05), cap, teinte(LINGE[int(h(155. + j) * len(LINGE))]))
            elif genre == "corde" and dessus is not None and u1 - u0 > 1.4:
                y = min(dessus - z - .30, 2.05)
                if y < 1.7:
                    continue
                for u in (u0, u1):
                    vol.tige(lieu(m, u, z + y, .78), lieu(m, u, dessus, .78), .009, V.ZINC)
                vol.tige(lieu(m, u0, z + y, .78), lieu(m, u1, z + y, .78), .0085, V.BLANC)
                u, j = u0 + .30, 0
                while u < u1 - .30:
                    nom = "habit_a" if h(160. + j) < .55 else "habit_b"
                    P.objet(nom, lieu(m, u, z + y, .78), cap + (np.pi if h(170. + j) < .5 else 0), teinte(LINGE[int(h(165. + j) * len(LINGE))]), .85 + .3 * h(175. + j), .85 + .3 * h(175. + j))
                    u, j = u + .52 + .45 * h(180. + j) ** 2, j + 1
            elif genre == "plantes":
                u, j = u0 + .28, 0
                while u < u1 - .25 and j < 1 + int(h(190.) * 3.5):
                    nom = "plante_b" if h(191. + j) < .3 else "plante_a"
                    e = .75 + .4 * h(195. + j)
                    P.objet(nom, lieu(m, u, z + .02, B - .42 if nom == "plante_a" else B - .62), h(197. + j) * 6.28, 0., e, e)
                    u, j = u + .55 + .5 * h(199. + j), j + 1
                if plein and u1 - u0 > 1.1:
                    for j in range(1 + (h(205.) < .5 and u1 - u0 > 2)):
                        P.objet("jardiniere", lieu(m, u0 + .5 + j * .85, z + .98, B - .05), cap, 0.)
            elif genre == "chaises":
                t = teinte(PLASTIQUE[int(h(210.) * len(PLASTIQUE))])
                u = u0 + .35 + (u1 - u0 - .7) * h(211.) * .4
                P.objet("chaise", lieu(m, u, z + .02, .55), cap + (h(212.) - .5) * 1.2, t)
                if u + 1.55 < u1 and h(213.) < .6:
                    P.objet("table", lieu(m, u + .72, z + .02, .58), h(214.) * 6.28, t, .80)
                    P.objet("chaise", lieu(m, u + 1.42, z + .02, .55), cap + .9 + h(215.) * .8, t)
            elif genre == "parabole" and np.cos(VERS_SATELLITE - cap) > .25:
                P.objet("parabole", lieu(m, (u0 + u1) / 2, z + (.60 if plein else .70), B + .03), VERS_SATELLITE)
            elif genre == "natte" and dessus is not None and dessus - z > 2.2:
                q = .55 + .75 * h(220.)
                vol.boite(m, u0 - .05, u1 + .05, dessus - q, dessus - .02, B - .165, B - .150, PAILLE)
                vol.boite(m, u0 - .05, u1 + .05, dessus - q - .03, dessus - q, B - .175, B - .14, (84, 62, 36))
                P.compte["nattes"] += 1


def loggia(P, m, baies):
    """Les garde-corps dessinés au nu du mur : on n'y pose que du linge, dont on voit le pan de devant."""
    cap, g = np.arctan2(m["n"][1], m["n"][0]), int(m["a"][0] * 7 + m["a"][1] * 13) % 251
    niveau = int(np.ceil((m["pied"].max() - .6) / m["hf"]))
    for i, e, nature, u, large, v, haut in baies:
        if nature != 3 or (e == niveau and V.RDC.get(m["fiche"]) == 4) or (m["balcon"] and e > niveau) or v + 1.06 - pied_en(m, u) < 2.2:
            continue
        h = lambda c: H(i + .5, e * 3 + c + .5, (m["teinte"] * 7 + g) % 251)
        if h(140.) < .09:
            nom = "linge_b" if h(151.) < .5 and large > 1.8 else "linge_a"
            P.objet(nom, lieu(m, u + large * (.3 + .4 * h(153.)), v + 1.06, -.030), cap, teinte(LINGE[int(h(155.) * len(LINGE))]))


def porte(P, m, i, u, large, v, haut):
    cap = np.arctan2(m["n"][1], m["n"][0])
    h = lambda c: H(i + .5, c + .5, (m["teinte"] * 11 + int(m["a"][0] * 5 + m["a"][1] * 3)) % 251)
    droite, gauche = m["wb"] - (u - i * m["wb"]) - large, u - i * m["wb"]
    if h(230.) < .55 and droite > .40 and v + 2.1 < V.sommet(m, u + large, u + large + .4):
        P.objet("hublot", lieu(m, u + large + .27, v + 1.92, 0), cap)
    if h(231.) < .45 and gauche > .50:
        P.objet("coffret", lieu(m, u - .36, v + 1.35, 0), cap)
    if m["genre"] == 1 and droite > .95:
        P.objet("boites", lieu(m, u + large + .52, v + 1.15, 0), cap, teinte([0, 1, 12, 4][int(h(233.) * 4)]))


def store(P, tas, vol, m, i0, i1, v, saillie, h):
    """Banne de toile : coffre au mur, deux bras, toile en pente rayée ou unie, lambrequin droit ou festonné."""
    u0, u1 = i0 * m["wb"] + .22, (i1 + 1) * m["wb"] - .22
    clair, fonce = TOILES[int(h(241.) * len(TOILES))]
    chute = saillie * np.tan(np.radians(16 + 6 * h(242.)))
    n = max(int(round((u1 - u0) / .17)), 6)
    x = np.linspace(u0, u1, n + 1)
    vol.boite(m, u0 - .04, u1 + .04, v - .13, v + .01, 0, .12, V.BLANC)
    y1 = v - .06 - chute
    for u in (u0 + .25, u1 - .25):
        vol.tige(lieu(m, u, v - .45, .02), lieu(m, u, y1 - .03, saillie - .03), .014, V.BLANC)
    vol.tige(lieu(m, u0, y1 - .02, saillie), lieu(m, u1, y1 - .02, saillie), .020, V.BLANC)
    d = np.linspace(0, 1, 5)
    creux = .045 * np.sin(np.pi * d)                                  # la toile pend un peu entre le mur et sa barre
    droit, bas = h(243.) < .45, .20
    n3, t3 = np.r_[m["n"], 0], np.r_[m["t"], 0]
    for k in range(n):
        c = np.r_[np.array(clair if k % 2 else fonce) * 255, 0].round().astype("u1")
        for s in (0, 1):                                               # dessus, dessous
            a = np.concatenate([[lieu(m, q, v - .06 - chute * e - f - s * .008, .10 + (saillie - .10) * e) for q in (x[k], x[k + 1])] for e, f in zip(d, creux)])
            i = 2 * np.arange(4)
            tri = np.concatenate([np.stack([i, i + 1, i + 3], 1), np.stack([i, i + 3, i + 2], 1)])
            nor = np.cross(t3, a[2] - a[0])
            nor *= np.sign(nor[2]) * (1 - 2 * s) / np.linalg.norm(nor)
            if np.cross(a[1] - a[0], a[3] - a[0]) @ nor < 0:
                tri = tri[:, ::-1]
            tas.ajouter("Bati", a, tri, np.tile(nor, (10, 1)), np.zeros((10, 2)), c)
        q = np.linspace(0, 1, 6)
        fond = np.full(6, bas) if droit else bas * (.62 + .38 * np.sin(np.pi * q))
        for s in (0, 1):
            a = np.concatenate([[lieu(m, x[k] + (x[k + 1] - x[k]) * e, y1 + .01, saillie + .012 - s * .008) for e in q], [lieu(m, x[k] + (x[k + 1] - x[k]) * e, y1 - f, saillie + .012 - s * .008) for e, f in zip(q, fond)]])
            i = np.arange(5)
            tri = np.concatenate([np.stack([i, i + 1, i + 7], 1), np.stack([i, i + 7, i + 6], 1)])
            nor = n3 * (1 - 2 * s)
            if np.cross(a[1] - a[0], a[7] - a[0]) @ nor < 0:
                tri = tri[:, ::-1]
            tas.ajouter("Bati", a, tri, np.tile(nor, (12, 1)), np.zeros((12, 2)), c)
    P.compte["stores"] += 1
    return v - .06 - chute - bas


def panneau(tas, bas, haut, n, uv, fresque, passe):
    """Bande plaquée contre un mur : bas et haut, deux lignes de k points. uv : (u0, u1, v0, v1) dans l'atlas."""
    k = len(bas)
    s = np.r_[0, np.cumsum(np.linalg.norm(np.diff(bas[:, :2], axis=0), axis=1))]
    s /= s[-1]
    P = np.concatenate([bas, haut])
    i = np.arange(k - 1)
    tri = np.concatenate([np.c_[i, i + 1, i + k], np.c_[i + 1, i + k + 1, i + k]])
    if np.cross(P[1] - P[0], P[k] - P[0]) @ np.r_[n, 0] < 0:
        tri = tri[:, ::-1]
    u = uv[0] + (uv[1] - uv[0]) * s
    tas.ajouter("Tag", P, tri, np.tile(np.r_[n, 0], (2 * k, 1)), np.concatenate([np.c_[u, np.full(k, uv[3])], np.c_[u, np.full(k, uv[2])]]), (255 * fresque, int(255 * passe), 0, 255))


def case_tag(k):
    return (k % 4) / 4 + .002, (k % 4 + 1) / 4 - .002, (k // 4) / 4 + .002, (k // 4 + 1) / 4 - .002


def murets():
    """Faces verticales des murs de clôture de 78b_limites.py : deux lignes, le bas et le haut, et la normale."""
    for t in json.loads((PRODUITS / "gltf" / "habillage_murs.json").read_text(encoding="utf-8"))["tuiles"]:
        x = V.lire(PRODUITS / "gltf" / t["fichier"]).get("MurCloture")
        if x is None:
            continue
        S, I, N = x["POSITION"] + (t["est"], t["nord"], 0), x["I"], x["NORMAL"]
        n = len(S)
        _, qui = connected_components(coo_matrix((np.ones(2 * len(I)), (np.r_[I[:, 0], I[:, 1]], np.r_[I[:, 1], I[:, 2]])), (n, n)), directed=False)
        for q in np.split(np.argsort(qui, kind="stable"), np.flatnonzero(np.diff(np.sort(qui))) + 1):
            k = len(q) // 2
            if len(q) % 2 or k < 3 or abs(N[q[0], 2]) > .1 or q[-1] - q[0] != len(q) - 1:
                continue
            b, h = S[q[:k]], S[q[k:]]
            if np.abs(b[:, :2] - h[:, :2]).max() > .01 or np.median(h[:, 2] - b[:, 2]) < .9:
                continue
            yield b, h, N[q[:k], :2]


def pose():
    g = gpd.read_file(PRODUITS / "batiments.gpkg")
    formes, hauts = g.geometry.values, g.z_toit.values
    arbre = shapely.STRtree(formes)
    rue = shapely.from_wkb((R.S.SORTIE / "chaussee.wkb").read_bytes())
    shapely.prepare(rue)
    c, k = shapely.get_coordinates(shapely.get_parts(shapely.boundary(rue)), return_index=True)
    k = np.flatnonzero(k[1:] == k[:-1])
    route = shapely.STRtree(shapely.linestrings(np.stack([c[k], c[k + 1]], 1)))             # bord par bord : dix fois plus vite que le contour entier
    monument = g.id_bati.isin(MONUMENTS).values
    dalles = np.concatenate([shapely.polygons((lire_glb(PRODUITS / "gltf" / t["fichier"])[..., :2] + (t["est"], t["nord"]))[:, [0, 1, 2, 0]])
                             for t in json.loads((PRODUITS / "gltf" / "habillage_auvents.json").read_text(encoding="utf-8"))["tuiles"]])
    dalles = shapely.STRtree(dalles[shapely.area(dalles) > .2])
    # Ce qui se dresse sur le trottoir : un store ne passe pas au travers
    W = importlib.import_module("91_trottoirs")
    debout = np.concatenate([W.instances(n)[1] for n in ("mobilier", "osm", "rue", "rue_osm", "limites", "arbres") if (W.V.DONNEES_UE / f"instances_{n}.bin").exists()])
    debout = shapely.STRtree(shapely.points(debout))
    sol = Sol()
    P, vol, tas, tags = Pose(), V.Volumes(), R.Tas("bati"), R.Tas("tags")
    aveugles, passages, bords = [], [], []

    def loin_de_rue(points):
        q = shapely.points(np.asarray(points)[..., :2])
        d = np.full(len(q), 99.)
        i, e = route.query_nearest(q, max_distance=30., return_distance=True, all_matches=False)
        d[i[0]] = e
        d[shapely.contains(rue, q)] = 0.
        return d
    for t in json.loads((PRODUITS / "gltf" / "batiments.json").read_text(encoding="utf-8"))["tuiles"]:
        x, centre = V.lire(PRODUITS / "gltf" / t["fichier"]), np.array([t["est"], t["nord"], 0.])
        if "Mur" not in x or "Toit" not in x:
            continue
        liste = [m for m in V.murs(x["Mur"], centre) if m["L"] > 1.2 and m["rive"] > 2. and m["genre"] < 3]
        if not liste:
            continue
        milieu = np.array([m["a"] + m["t"] * m["L"] / 2 for m in liste])
        n = np.array([m["n"] for m in liste])
        dr = loin_de_rue(milieu + n * .5)
        qui = np.full(len(liste), -1)
        i, j = arbre.query(shapely.points(milieu - n * .12), predicate="intersects")
        qui[i] = j
        cote = loin_de_rue(milieu - n * .5)
        for m, k, d, c0 in zip(liste, qui, dr, cote):
            if k < 0 or monument[k] or d > 28 or m["z0"] < -50:
                continue
            m["bati"], m["style"] = k, V.STYLES.get(m["fiche"], 0)
            if m["style"] == 8:
                continue
            dessus = shapely.LineString([m["a"] + m["t"] * .3 + m["n"] * .5, m["a"] + m["t"] * max(m["L"] - .3, .31) + m["n"] * .5])
            colle = arbre.query(dessus, predicate="intersects")
            if len(colle) and shapely.length(shapely.intersection(dessus, shapely.union_all(formes[colle]))) > .3 * m["L"]:
                continue
            baies = V.travees(m)
            debout_ = m["bas"] < .6 + m["pied"].min()
            if m["balcon"]:
                balcon(P, vol, m, baies)
            loggia(P, m, baies)
            if not debout_:
                continue
            auvent = bool(len(dalles.query(shapely.Point(m["a"] + m["t"] * m["L"] / 2 + m["n"] * .5), predicate="intersects")))
            niveau = int(np.ceil((m["pied"].max() - .6) / m["hf"]))
            graine = int(m["a"][0] * 7 + m["a"][1] * 13) % 251
            bas = [b for b in baies if b[5] < pied_en(m, b[3]) + 2.3 and b[5] + b[6] > pied_en(m, b[3]) + .1]
            boutiques = sorted(b[0] for b in bas if b[2] in (4, 5) and m["genre"] == 1)
            for b in bas:
                if b[2] == 2:
                    porte(P, m, b[0], *b[3:])
            # Stores : quatre groupes de deux travées sur dix là où 87 n'a pas mis de bandeau
            for i0 in sorted({b // 2 for b in boutiques}):
                h = lambda c: H(i0 + .5, c + .5, (m["teinte"] * 5 + graine) % 251)
                ici = [b for b in bas if b[0] // 2 == i0 and b[2] in (4, 5)]
                if auvent or m["balcon"] or m["hf"] <= 2.9 or H(i0 + .5, 80.5, m["teinte"]) < .45 or h(240.) > .42 or d > 14:
                    continue
                v = min(b[5] + b[6] for b in ici)
                a, b_ = min(b[0] for b in ici), max(b[0] for b in ici)
                haut_sol = max(pied_en(m, a * m["wb"]), pied_en(m, (b_ + 1) * m["wb"]))
                for saillie in (1.35, 1.1, .85):
                    bord = np.array([lieu(m, u, 0, saillie) for u in np.linspace(a * m["wb"] + .2, (b_ + 1) * m["wb"] - .2, 5)])
                    emprise = shapely.Polygon([lieu(m, a * m["wb"] + .2, 0, .15)[:2], lieu(m, (b_ + 1) * m["wb"] - .2, 0, .15)[:2], bord[-1][:2], bord[0][:2]])
                    libre = v - .06 - saillie * np.tan(np.radians(22)) - .20 - haut_sol
                    if libre < PASSE:
                        cause = "trop_bas"
                    elif loin_de_rue(bord).min() < .45:
                        cause = "chaussee"
                    elif len(debout.query(emprise, predicate="dwithin", distance=.35)):
                        cause = "objet_debout"
                    elif len(arbre.query(emprise.buffer(.1), predicate="intersects")) > 0:
                        cause = "batiment"
                    else:
                        bout = store(P, tas, vol, m, a, b_, v, saillie, h)
                        passages.append(bout - haut_sol)
                        bords.append(loin_de_rue(bord).min())
                        break
                else:
                    P.refus[f"store_{cause}"] += 1
            # Affichettes sur les piles entre deux vitrines
            for b in boutiques:
                h = lambda c: H(b + .5, c + .5, (m["teinte"] * 3 + graine) % 251)
                if b and h(250.) < .12 and d < 12:
                    u, w, y = b * m["wb"], .25, pied_en(m, b * m["wb"]) + 1.25 + .3 * h(251.)
                    k = int(h(252.) * 8)
                    c = case_tag(14 + k // 4)
                    q, e = k % 4, .125
                    uv = (c[0] + (q % 2) * e, c[0] + (q % 2) * e + e - .004, c[2] + (q // 2) * e, c[2] + (q // 2) * e + e - .004)
                    panneau(tags, np.array([lieu(m, u - w / 2, y, .006), lieu(m, u + w / 2, y, .006)]), np.array([lieu(m, u - w / 2, y + w, .006), lieu(m, u + w / 2, y + w, .006)]), m["n"], uv, 0, 0.)
                    P.compte["affichettes"] += 1
            # Câble agrafé sous la dalle ou au-dessus des fenêtres, puis descente jusqu'au coffret
            h = lambda c: H(7.5, c + .5, (m["teinte"] * 9 + graine) % 251)
            marquise = m["genre"] == 0 and H(7., 21., m["teinte"]) < .16
            if m["genre"] < 2 and m["style"] not in (4, 5) and m["L"] > 5 and d < 16 and h(260.) < .22 and not marquise and not auvent:
                sol_ = m["pied"].max()
                v = max([b[5] + b[6] for b in bas] or [sol_ + 2.3]) + .20
                bord0 = min([b[3] - V.volets(m, b) for b in bas] or [m["L"]])
                if v < V.sommet(m, 0, m["L"]) - .30 and (m["genre"] == 0 or v < (max(niveau, 0) + 1) * m["hf"] - .13) and bord0 > .52:
                    u = np.linspace(.26, m["L"] - .15, max(int(m["L"] / 1.2), 3))
                    y = v + .018 * np.cos(np.arange(len(u)) * 2.6)
                    for a, b, c, e in zip(u[:-1], u[1:], y[:-1], y[1:]):
                        vol.tige(lieu(m, a, c, .016), lieu(m, b, e, .016), .0085, (18, 18, 19))
                    pied = pied_en(m, .26)
                    vol.tige(lieu(m, .26, y[0], .016), lieu(m, .26, pied + 1.96, .016), .0085, (18, 18, 19))
                    P.objet("coffret", lieu(m, .26, pied + 1.36, 0), np.arctan2(m["n"][1], m["n"][0]))
                    P.compte["cables_m"] += m["L"]
            # Pans sans ouverture, pour les tags
            if d < 9 and d < c0 and m["z0"] < BAS_PAYS and m["style"] not in (5,):
                pris = sorted((b[3] - .12, b[3] + b[4] + .12) for b in bas)
                a = .12
                for u0, u1 in [*pris, (m["L"] - .12, 0)]:
                    if u0 - a > 2.4:
                        aveugles.append((m, a, u0))
                    a = max(a, u1)
        toits(P, x["Toit"], centre, arbre, g)
    print(json.dumps(dict(P.compte), ensure_ascii=False), flush=True)
    rng = np.random.default_rng(9340)
    # Murets qui donnent sur la rue, en tronçons droits
    pans, longs = [], 0.
    for b, h, n in murets():
        s = np.r_[0, np.cumsum(np.linalg.norm(np.diff(b[:, :2], axis=0), axis=1))]
        droit = np.flatnonzero((n[1:] * n[:-1]).sum(1) < .9985)
        marche = np.flatnonzero(np.abs(np.diff(h[:, 2])) > .10)
        for q in np.split(np.arange(len(b)), np.unique(np.r_[droit, marche]) + 1):
            if len(q) < 2 or s[q[-1]] - s[q[0]] < 2.2 or b[q, 2].max() > BAS_PAYS:
                continue
            c = (b[q[0]] + b[q[-1]]) / 2
            nn = n[q[0]]
            d1, d2 = loin_de_rue([c[:2] + nn * 1., c[:2] - nn * 1.])
            if d1 > 7 or d1 > d2:
                continue
            if len(arbre.query(shapely.Point(c[:2] + nn * .8), predicate="intersects")):
                continue
            pied = b[q].copy()                                        # le mur descend sous le trottoir : on peint au-dessus du sol
            pied[:, 2] = np.fmax(pied[:, 2], np.fmax(sol(pied[:, :2] + nn * .15), sol(pied[:, :2] + nn * .6)))
            pans.append((pied, h[q], nn, s[q[-1]] - s[q[0]]))
            longs += s[q[-1]] - s[q[0]]
    facades = sum(b - a for _, a, b in aveugles)
    prises = []

    def libre_ici(p):
        """Un par quartier, et jamais deux de part et d'autre d'une limite."""
        c = tuple(np.floor((p[:2] - (CARRE_X0, CARRE_Y0)) / QUARTIER).astype(int))
        if any(c == e or np.hypot(*(p[:2] - q)) < QUARTIER / 2 for e, q in prises):
            return False
        prises.append((c, p[:2]))
        return True

    def tronçon(b, h, a, l):
        """La part du muret entre a et a + l, avec ses points intermédiaires."""
        s = np.r_[0, np.cumsum(np.linalg.norm(np.diff(b[:, :2], axis=0), axis=1))]
        x = np.unique(np.r_[a, s[(s > a) & (s < a + l)], a + l])
        return tuple(np.stack([np.interp(x, s, e[:, k]) for k in range(3)], 1) for e in (b, h))
    grands = [i for i, p in enumerate(pans) if p[3] > 7. and np.min(p[1][:, 2] - p[0][:, 2]) > 1.45]
    for i in rng.permutation(grands)[:len(grands) // 12]:                 # une partie seulement : le reste des quartiers aura un tag
        b, h, n, l = pans[i]
        haut = float(np.min(h[:, 2] - b[:, 2])) - .20
        long = min(l - .3, 4 * (haut - .1))                       # la bande garde ses proportions, 4 pour 1
        if not libre_ici((b[0] + b[-1]) / 2):
            continue
        a = (l - long) * rng.random()
        b, h = tronçon(b, h, a, long)
        k = rng.integers(4)
        o = np.r_[n * .008, 0]
        panneau(tags, b + o + (0, 0, .22), h + o - (0, 0, .05), n, (.002, .998, k / 4 + .002, (k + 1) / 4 - .002), 1, rng.uniform(.0, .7))
        P.compte["fresques"] += 1
    ordre = [("muret", i) for i in range(len(pans))] + [("mur", i) for i in range(len(aveugles))]
    poids = np.array([pans[i][3] if q == "muret" else (aveugles[i][2] - aveugles[i][1]) * .35 for q, i in ordre])
    for e in rng.choice(len(ordre), min(len(ordre), 4000), False, poids / poids.sum()):
        q, i = ordre[e]
        k, passe = int(rng.choice(14, p=[.08] * 10 + [.05] * 4)), rng.uniform(.1, .9)
        if q == "muret":
            b, h, n, l = pans[i]
            t = min(float(np.min(h[:, 2] - b[:, 2])) - .30, l - .2, rng.uniform(1.2, 2.2))
            if t < .7 or not libre_ici((b[0] + b[-1]) / 2):
                continue
            b, h = tronçon(b, h, (l - t) * rng.random(), t)
            y = .22 + max(float(np.min(h[:, 2] - b[:, 2])) - .27 - t, 0) * rng.random()
            o = np.r_[n * .008, 0]
            panneau(tags, b + o + (0, 0, y), b + o + (0, 0, y + t), n, case_tag(k), 0, passe)
        else:
            m, u0, u1 = aveugles[i]
            t = min(rng.uniform(1.3, 2.4), u1 - u0 - .1, V.sommet(m, u0, u1) - m["pied"].max() - .4)
            u = u0 + (u1 - u0 - t) * rng.random()
            y = max(pied_en(m, u), pied_en(m, u + t)) + rng.uniform(.10, .45)
            if t < .9 or not libre_ici(lieu(m, u, 0, 0)):
                continue
            panneau(tags, np.array([lieu(m, u, y, .008), lieu(m, u + t, y, .008)]), np.array([lieu(m, u, y + t, .008), lieu(m, u + t, y + t, .008)]), m["n"], case_tag(k), 0, passe)
        P.compte[f"tags_{q}"] += 1
    if not vol.boites:
        vol.boites.append((0,) * 15)
    vol.ecrire(tas)
    W2 = importlib.import_module("76_planter")
    i = np.array([tuple(q) for q in P.i], W2.T_INSTANCE)
    # Hors du carré, plus bas que le sol, à portée de voiture ou d'épaule (25 cm, plus 21 cm pour l'objet le plus saillant) : l'objet n'est pas posé
    p = en_metres(i)
    air = i["z"] / 100. - sol(p)
    garde = (np.abs(p - (CARRE_X0 + CARRE / 2, CARRE_Y0 + CARRE / 2)) <= CARRE / 2).all(1) & (air >= 0) & ((air > 4.) | (loin_de_rue(p) >= .3))
    garde &= (air > 2.4) | (aux_passants(p, W) >= .46)
    P.refus["objets_hors_carre_sol_chaussee_ou_passants"] = int((~garde).sum())
    i = np.concatenate([i[garde], fleurs_des_monuments()])
    for k, n in enumerate(MODELES):
        P.compte[n] = int((i["modele"] == k).sum())
    W2.ecrire_instances("bati", [(f"Bati/SM_{n}", float(d)) for n, d in MODELES.items()], i)
    r = {"objets": {k: int(round(v)) for k, v in sorted(P.compte.items())}, "refuses": dict(P.refus), "instances": len(i),
         "murets_sur_rue_km": round(longs / 1000, 1), "pans_aveugles_sur_rue_km": round(facades / 1000, 1),
         "triangles_bati": int(tas.ecrire()), "triangles_tags": int(tags.ecrire()), "controle": controler(i, list(MODELES), arbre, formes, hauts, loin_de_rue, sol, W, passages, bords)}
    (RAPPORTS / "bati.json").write_text(json.dumps(r, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
    print(json.dumps(r, indent=1, ensure_ascii=False))


def toits(P, x, centre, arbre, g):
    """Antennes et paraboles de toit : une maison sur sept et une sur dix, un immeuble sur trois. Le pied entre de 15 cm dans la couverture."""
    S, I = x["POSITION"] + centre, x["I"]
    t = S[I]
    n = np.cross(t[:, 1] - t[:, 0], t[:, 2] - t[:, 0])
    aire = np.linalg.norm(n, axis=1) / 2
    c = t.mean(1)
    du = np.full(len(t), -1)
    i, j = arbre.query(shapely.points(c[:, :2]), predicate="intersects")
    du[i] = j
    bon = (aire > 2.) & (n[:, 2] / np.maximum(2 * aire, 1e-9) > .75) & (du >= 0)
    for b in np.unique(du[bon]):
        f, k = g.facade.iloc[b], np.flatnonzero(bon & (du == b))
        if g.id_bati.iloc[b] in MONUMENTS or f not in ("maison", "immeuble") or c[k, 2].max() - g.z_sol.iloc[b] < 2.4:
            continue
        h = lambda e: H(2.5, e + .5, int(b) % 251)
        for nom, part, e in (("antenne", .14 if f == "maison" else .33, 1.), ("parabole", .10 if f == "maison" else .25, 5.)):
            if h(e) < part:
                q = t[k[np.argsort(-c[k, 2])[int(h(e + 1) * min(len(k), 4))]]]
                w = np.array([.25 + .5 * h(e + 2), .2, .2])
                p = (q * (w / w.sum())[:, None]).sum(0)
                P.objet(nom, p + (0, 0, 0 if nom == "antenne" else .03), h(e + 3) * 6.28 if nom == "antenne" else VERS_SATELLITE + .06 * (h(e + 3) - .5), 0., 1., .75 + .5 * h(e + 4) if nom == "antenne" else 1.)
                P.compte[f"{nom}_de_toit"] += 1


def aux_passants(p, W):
    """Distance de chaque point à la bande où marchent les passants de 91_trottoirs.py : leur ligne, plus l'écart qu'ils s'autorisent. 99 m au-delà de 5 m."""
    f = W.SORTIE.read_bytes()
    na, np_ = struct.unpack_from("<2I", f, 8)
    k = np.frombuffer(f, np.dtype([(c, "<u4") for c in "pnabg"] + [("l", "<f4"), ("f", "<f4")]), na, 28)
    l = np.frombuffer(f, "<f4", 5 * np_, 28 + 28 * na).reshape(-1, 5).astype("f8")
    fin = np.zeros(np_, bool)
    fin[(k["p"] + k["n"] - 1).astype(int)] = True
    j = np.flatnonzero(~fin[:-1])
    a, b = (l[e, :2] * (1, -1) + ORIGINE[:2] for e in (j, j + 1))
    d = np.full(len(p), 99.)
    (i, q), e = shapely.STRtree(shapely.linestrings(np.stack([a, b], 1))).query_nearest(shapely.points(p), max_distance=5., return_distance=True, all_matches=False)
    d[i] = e - np.maximum(l[j, 3], l[j, 4])[q]
    return d


def controler(i, noms, arbre, formes, hauts, loin_de_rue, sol, W, passages, bords):
    """Relit les objets écrits : hauteur au-dessus du sol, distance à la chaussée, au mur, et aux lignes de marche."""
    p = en_metres(i)
    z = i["z"] / 100.
    m = np.array(noms)[i["modele"]]
    air = z - sol(p)
    q = shapely.points(p)
    d = np.full(len(q), 99.)
    a, b = arbre.query(q, predicate="dwithin", distance=3.)
    np.minimum.at(d, a, shapely.distance(q[a], formes[b]))
    toit = np.isin(m, ["antenne", "parabole"]) & (d < .001)
    r = loin_de_rue(p)
    bas = (air < 2.4) & ~toit
    ecart = aux_passants(p[bas], W)
    fin = {"hors_du_carre": int((~((np.abs(p - (CARRE_X0 + CARRE / 2, CARRE_Y0 + CARRE / 2)) <= CARRE / 2).all(1))).sum()),
           "sur_la_chaussee": int((r <= 0).sum()), "a_moins_de_4_m_du_sol_et_30_cm_de_la_chaussee": int(((r < .3) & (air < 4) & ~toit).sum()),
           "distance_au_batiment_max_m": round(float(d[~toit].max()), 2), "sous_le_sol": int((air < 0).sum()),
           "bas_les_plus_saillants": "coffret 0,17 m, boîtes aux lettres 0,21 m, hublot 0,10 m", "objets_a_hauteur_de_passant": int(bas.sum()),
           "dont_a_moins_de_46_cm_d_un_passant": int((ecart < .46).sum()),
           "stores_hauteur_libre_min_m": round(float(min(passages or [0])), 2), "stores_chaussee_min_m": round(float(min(bords or [0])), 2)}
    return fin


if __name__ == "__main__":
    for f in sys.argv[1:] or ("modeles", "pose"):
        globals()[f]()
