"""Fabrique les arbres de Papeete en géométrie pleine, à instancier en masse sous Nanite.

Usage : python scripts/75_arbres_tahiti.py [produire] [controler] [planche] [nom de modèle...]
Sans argument : tout. Aucune texture à trous : chaque feuille est une forme opaque. À moins de 3,6 m du sol, où on la frôle, son contour suit une
courbe à 0,8 mm près (limbes.py) ; plus haut il s'allège, et au-delà de 8 m il redescend à 4 à 20 triangles.
Deux matières par arbre, `Feuillage` et `Ecorce` ; couleurs de sommets (RGBA 8 bits linéaire) :
R teinte propre à la feuille, V occultation (0 au coeur), B nature (0 verte, 85 rousse ou sèche,
168 fleur, 255 fruit), A souplesse au vent. UV : position dans la feuille ; en mètres sur l'écorce.
Sur l'écorce : R clarté, V ciel vu, B terre du pied.
Normales du feuillage : celles de la feuille elle-même. UV1 : la direction du dehors de la couronne, que la matière mêle à la normale (octaèdre, repère d'Unreal).

La taille des feuilles vient de flores (REEL, avec les sources). Le reste des proportions (port, forme) est écrit
DE MÉMOIRE de la botanique courante, pas mesuré : à corriger sur photos de Papeete.
"""
import importlib
import json
import sys
from concurrent.futures import ProcessPoolExecutor

import numpy as np
from PIL import Image, ImageDraw, ImageFont
from scipy import ndimage as ndi

import limbes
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


COULEURS = {"manguier": c((.030, .062, .017), (.060, .046, .034)),
            "uru": c((.042, .100, .022), (.115, .098, .076), fruit=(.075, .105, .026)),
            "badamier": c((.052, .108, .024), (.080, .063, .047), seche=(.24, .055, .012)),
            "marumaru": c((.048, .090, .027), (.070, .060, .051)),
            "flamboyant": c((.055, .112, .024), (.105, .085, .064), fleur=(.50, .030, .006)),
            "bananier": c((.060, .120, .030), (.085, .095, .030), seche=(.155, .110, .062), fruit=(.16, .22, .03)),
            "foret": c((.032, .068, .019), (.11, .09, .07)),
            "fourre": c((.036, .080, .020), (.10, .08, .055)),
            "haie_fleurie": c((.036, .078, .021), (.09, .07, .05), fleur=(.52, .012, .022), fruit=(.55, .33, .04)),
            "cocotier": c((.048, .086, .022), (.190, .165, .135), seche=(.19, .12, .048), fruit=(.17, .17, .03))}

# Longueur et largeur d'une feuille adulte moyenne, en m. Chaque feuille en prend de 0,7 à 1,25 fois.
REEL = {
    "manguier": (.23, .057),          # 10-32 x 2-5,4 cm (ntbg.org), jusqu'à 30 x 7 (nparks.gov.sg) ; en rosettes au bout des rameaux, pendantes : Mangifera indica
    "uru": (.42, .315),               # 15-60 cm, 1 à 6 paires de lobes : ntbg.org et Ragone 2006, Artocarpus altilis (largeur : déduite)
    "badamier": (.22, .13),           # 15-25 x 10-14 cm : Wikipedia, Terminalia catappa
    "marumaru": (.32, .26),           # feuille composée de 25-40 cm, 2 à 6 paires de pennes : Little et Skolmen 1989, Samanea saman
    "flamboyant": (.40, .15),         # feuille composée de 30-50 cm, finement découpée : Wikipedia, Delonix regia (largeur : déduite)
    "purau": (.135, .125),            # 5-20 x 4,5-18 cm, en coeur : Australian Tropical Rainforest Plants, Hibiscus tiliaceus
    "mape": (.23, .095),              # 16-39 x 7-13 cm : Wikipedia, Inocarpus fagifer
    "falcata": (.30, .17),            # feuille composée de 20-40 cm, pennes de 5-10 cm : IUCN GISD, Falcataria moluccana
    "tulipier": (.46, .23),           # feuille pennée de 31-61 cm, folioles de 7,5-15 x 4-7,5 cm : USDA Forest Service, Spathodea campanulata
    "goyavier": (.12, .045),          # 7-15 x 3-5 cm : Morton 1987, Psidium guajava
    "jambosier": (.16, .032),         # 10-20 x 2-4 cm : Wikipedia, Syzygium jambos
    "hibiscus": (.09, .062),          # 5-12 x 3-8,5 cm : Flora of North America, Hibiscus rosa-sinensis
}
BANANIER = .55          # largeur du limbe, en m, qui va jusqu'à 2,7 x 0,6 m : Wikipedia, Banana
# Échelle médiane à laquelle 76_planter.py pose chaque modèle (instances_arbres.bin du 24/12/2026) : la feuille est divisée d'autant
POSE = {"manguier_a": .71, "manguier_b": .96, "manguier_c": 1.13, "uru_a": .69, "uru_b": 1.09, "badamier_a": .91, "badamier_b": 1.03,
        "marumaru_a": .88, "marumaru_b": 1., "flamboyant_fleuri": 1.01, "flamboyant_vert": .59, "foret_a": .74, "foret_b": 1.01, "foret_c": 1.05,
        "foret_d": 1.05, "foret_e": .99, "foret_f": 1.31, "haie_rouge": .66, "haie_rose": .97, "haie_verte": .63, "fourre_a": .87,
        "fourre_b": .88, "fourre_c": .88, "fourre_d": .86, "fourre_e": .88, "fourre_f": .89, "bananier_a": .84, "bananier_b": 1.22}


def limbe(bord, base=0., queue=0.):
    """Limbe à bord courbe, en éventail autour du milieu de la nervure. bord : (z, demi-largeur) de la base à la pointe ; queue : pétiole."""
    V = [[0, 0, base]] + [[-l, .32 * l, z] for z, l in bord] + [[0, 0, 1]] + [[l, .32 * l, z] for z, l in bord[::-1]] + [[0, 0, .5]]
    n = len(V) - 1
    T = [(n, i, (i + 1) % n) for i in range(n)]
    if queue:
        V += [[-.02, 0, base], [.02, 0, base], [0, 0, base - queue]]
        T += [(n + 1, n + 3, n + 2)]
    return V, T


def penne(paires, avance=.10):
    """Feuille deux fois composée : un triangle par penne, de part et d'autre d'un axe commun. Ses folioles, d'un centimètre, ne sont pas dessinées."""
    z = np.linspace(.08, .97, paires + 1)
    m = (z[1:] + z[:-1]) / 2
    l = .5 * np.sin(np.pi * np.clip(.16 + .74 * m, 0, 1)) ** .7
    V = [[0, 0, q] for q in z] + [[c * x, .05, min(q + avance, 1)] for q, x in zip(m, l) for c in (-1, 1)]
    return V, [t for i in range(paires) for t in ((i, paires + 1 + 2 * i, i + 1), (i, i + 1, paires + 2 + 2 * i))]


def plume(paires, avance=.10, large=.95):
    """Feuille deux fois composée vue de près : des pennes en fuseau, nombreuses et étroites, le long d'un axe. u, v : la place dans la penne."""
    z = np.linspace(.10, .95, paires)
    l = .5 * np.sin(np.pi * np.clip(.16 + .74 * z, 0, 1)) ** .7
    demi = large * (z[1] - z[0]) / 2
    V, T = [[-.025, 0, 0, .5, 0], [.025, 0, 0, .5, 0], [0, .02, 1, .5, 1]], [(0, 1, 2)]
    for q, x in zip(z, l):
        for c in (-1, 1):
            k = len(V)
            m, b = np.array([c * x * .48, .06, q + avance * .42]), np.array([0, 0, demi])
            V += [[0, 0, q, .5, 0], [*(m - b), 0, .5], [c * x, .03, min(q + avance, 1), .5, 1], [*(m + b), 1, .5]]
            T += [(k, k + 1, k + 2), (k, k + 2, k + 3)]
    return V, T


def pennee(paires):
    """Feuille composée : des folioles en losange plié le long d'un axe, et une au bout. u, v : la place dans la foliole."""
    V, T = [], []
    for z, c in [(.12 + .62 * i / (paires - 1), c) for i in range(paires) for c in (-1, 1)] + [(.76, 0)]:
        k, d = len(V), np.array([.46 * c, 0, .10] if c else [0, 0, .24])
        n = np.array([-d[2], 0, d[0]]) if c else np.array([.13, 0, 0])
        l = np.array([n[0] * .5 if c else n[0], .05, n[2] * .13 if c else 0])
        b, m = np.array([0, 0, z]), np.array([0, 0, z]) + .45 * d
        V += [[*b, .5, 0], [*(m - l * [1, -1, 1]), 0, .45], [*(b + d), .5, 1], [*(m + l), 1, .45]]
        T += [(k, k + 1, k + 2), (k, k + 2, k + 3)]
    return V, T


def lobee():
    """Uru : trois paires de lobes profonds et une pointe."""
    lobes = [((.12, .27), (.27, .38), (.31, .18)), ((.39, .40), (.55, .50), (.56, .21)), ((.65, .33), (.81, .38), (.80, .16))]
    V, T = [[0, 0, 0], [0, 0, .5], [0, 0, 1]], []
    for c in (-1, 1):
        k = len(V)
        V += [[c * l, .20 * l, z] for p in lobes for z, l in p]
        creux = 0
        for i in range(3):
            b, t, suivant = k + 3 * i, k + 3 * i + 1, k + 3 * i + 2
            T += [(creux, b, t), (creux, t, suivant), (1, creux, suivant)]
            creux = suivant
        T.append((1, creux, 2))
    return V, T


# Contour et pli des feuilles : x en travers (-.5 à .5), y relevé (part de la largeur), z de la base à la pointe
FEUILLES = {
    "lame": ([[0, 0, 0], [-.5, .14, .5], [0, -.04, 1], [.5, .14, .5]], [(0, 2, 1), (0, 3, 2)]),
    "lancee": ([[0, 0, 0], [-.42, .03, .22], [-.49, .03, .62], [0, 0, 1], [.49, .03, .62], [.42, .03, .22]], [(0, 1, 2), (0, 2, 3), (0, 3, 4), (0, 4, 5)]),
    "ovale": limbe([(.13, .36), (.42, .5), (.77, .33)]),
    "obovale": limbe([(.33, .25), (.68, .49), (.92, .38)]),
    "coeur": limbe([(.02, .29), (.19, .49), (.45, .47), (.75, .25)], base=.11, queue=.40),
    "dentee": limbe([(.14, .39), (.38, .5), (.70, .30)]),
    "pennee": pennee(5),
    "lobee": lobee(),
    "penne_4": penne(4, .14),
    "penne_5": penne(5, .11),
    "plume_7": plume(7),
    "plume_9": plume(9),
    # fleur vue de loin : cinq pétales évasés
    "fleur": ([[0, 0, .5]] + [[.5 * np.sin(a), .22, .5 + .5 * np.cos(a)] for k in np.arange(5) * 2 * np.pi / 5 for a in (k - .42, k + .42)],
              [(0, 1 + 2 * i, 2 + 2 * i) for i in range(5)]),
    # fleur d'hibiscus : cinq pétales en coupe, chacun passant sur le suivant, et le pistil. L'axe est le relevé, le coeur à mi-longueur
    "hibiscus": ([[r * np.cos(a) - t * np.sin(a), h, .5 + r * np.sin(a) + t * np.cos(a)] for a in np.arange(5) * 2 * np.pi / 5
                  for r, t, h in ((0, 0, 0), (.20, -.15, .14), (.20, .16, .18), (.37, -.23, .20), (.37, .23, .28), (.50, -.12, .20), (.50, .13, .24))],
                 [tuple(7 * k + i for i in t) for k in range(5) for t in ((0, 1, 2), (1, 3, 4), (1, 4, 2), (3, 5, 4), (5, 6, 4))]),
    "pistil": ([[0, .02, .5]] + [[.03 * np.cos(a), .46, .5 + .03 * np.sin(a)] for a in np.arange(3) * 2 * np.pi / 3] + [[0, .54, .5]],
               [(0, 1 + i, 1 + (i + 1) % 3) for i in range(3)] + [(4, 1 + (i + 1) % 3, 1 + i) for i in range(3)]),
}


# Les mêmes feuilles, vues de près : trois gabarits par espèce, à contour courbe. La colonne de droite : la forme sobre du haut des arbres
PRES = limbes.gabarits(REEL)
SOBRE = {"uru": "lobee", "manguier": "lancee", "goyavier": "lancee", "jambosier": "lancee", "croton": "lancee", "mape": "ovale", "tiare": "ovale", "badamier": "obovale", "purau": "coeur",
         "bougainvillier": "coeur", "hibiscus_f": "dentee", "tulipier": "pennee", "plume_7": "plume_7", "plume_9": "plume_9"}
# Image des nervures (limbes.py), par espèce ou par modèle
IMAGES = {"manguier": "manguier", "uru": "uru", "badamier": "badamier", "marumaru": "foliole", "flamboyant": "foliole", "bananier": "bananier", "foret": "mape", "fourre": "mape", "haie_fleurie": "hibiscus",
          "cocotier": "palme", "foret_a": "purau", "foret_d": "foliole", "foret_e": "purau", "foret_f": "foliole", "fourre_a": "goyavier", "fourre_b": "jambosier", "fourre_c": "purau", "fourre_e": "purau",
          "fourre_f": "foliole"}
FROLE, HAUT = 3., 6.5           # m au-dessus du sol, l'arbre une fois posé : de près en dessous, sobre au-dessus


class Arbre:
    """Accumule le bois et le feuillage, puis calcule normales et couleurs."""

    def __init__(self, graine, pose=1.):
        self.al = np.random.default_rng(graine)
        self.fe = np.random.default_rng(graine + 9000)          # choix du gabarit, à part : il ne déplace rien
        self.bo = np.random.default_rng(graine + 5000)          # hasard du bois, à part : retoucher un tronc ne déplace pas les feuilles
        self.col = None                    # haut du tronc : centre et rayon, d'où partent les maîtresses branches
        self.nom = ""
        self.pose = pose                   # échelle à laquelle l'arbre sera posé
        self.bois = m74.Maillage()
        self.vent = []                     # souplesse des sommets de l'écorce
        self.ton = np.zeros(0)             # clarté de chaque sommet de l'écorce
        self.lames = []                    # (P, uv, I, numéro de feuille par sommet, nature, vent)
        self.n_feuilles = 0

    # ---- bois
    def branche(self, C, r, cotes=None, r_tronc=None):
        cotes = cotes or (12 if r[0] > .2 else 7 if r[0] > .09 else 5 if r[0] > .035 else 3)
        m74.tube(self.bois, C, r, cotes, u_tours=2 * np.pi * r[0], v_pas=1.)
        w = np.clip(1 - r / (r_tronc or max(r[0], .2)), 0, 1) ** 3 * .75
        self.vent.append(np.repeat(w, cotes + 1))
        self.ton = np.r_[self.ton, np.repeat(np.clip(self.bo.normal(.5, .10, len(C)), 0, 1), cotes + 1)]

    def fut(self, C, R, cotes=28, contreforts=0., nb=6, noeuds=4):
        """Tronc : la ligne C et les rayons R, puis ce qui le sort du cône parfait. Des racines qui s'étalent au pied (contreforts : part du rayon), des
        cannelures qui les prolongent, des bosses, et les noeuds de branches perdues. Le creux entre deux racines est plus sombre."""
        bo, r = self.bo, float(np.median(R))
        y = np.maximum(C[:, 1], 0)[:, None]
        t = np.linspace(0, 2 * np.pi, cotes + 1)[None]
        angle = np.arange(nb) * 2 * np.pi / nb + bo.normal(0, .22, nb)
        d = (t[..., None] - angle + np.pi) % (2 * np.pi) - np.pi
        crete = (bo.uniform(.55, 1, nb) * np.exp(-(d * nb / 3.6) ** 2)).max(-1)               # 1 sur une racine, 0 entre deux
        pied, long = np.exp(-y / (.95 * r)), np.exp(-y / (4.5 * r))
        p = bo.uniform(0, 6.28, 4)
        onde = .040 * np.sin(2 * t + p[0] + .9 * y / r) + .028 * np.sin(3 * t + p[1] - .6 * y / r) + .016 * np.sin(5 * t + p[2] + .4 * y / r)
        rayon = R[:, None] * (1 + contreforts * pied * (1.35 * crete - .22) + .16 * long * (crete - .4) + onde)
        ton = .52 + .30 * (crete - .45) * long + 1.6 * onde + bo.normal(0, .015, (len(C), 1))
        for _ in range(noeuds):
            a, h = bo.uniform(0, 6.28), bo.uniform(1.6 * r, max(C[-1, 1], 2 * r))
            e = np.hypot(((t - a + np.pi) % (2 * np.pi) - np.pi) * r, C[:, 1:2] - h) / (r * bo.uniform(.30, .50))
            rayon += r * .13 * np.exp(-e ** 2) - r * .05 * np.exp(-(e / .35) ** 2)
            ton -= .32 * np.exp(-(e / .45) ** 2)
        P = C[:, None] + rayon[..., None] * np.stack([np.cos(t[0]), 0 * t[0], np.sin(t[0])], -1)
        P[:, -1], ton[:, -1] = P[:, 0], ton[:, 0]
        w = cotes + 1
        q = np.arange((len(C) - 1) * w).reshape(-1, w)[:, :-1].ravel()
        long = np.r_[0, np.cumsum(np.linalg.norm(np.diff(C, axis=0), axis=1))]
        self.bois.ajouter(P.reshape(-1, 3), np.stack(np.broadcast_arrays(t * r, long[:, None]), -1).reshape(-1, 2),
                          np.concatenate([np.stack([q, q + w + 1, q + 1], 1), np.stack([q, q + w, q + w + 1], 1)]))
        self.vent.append(np.zeros(P.shape[0] * w))
        self.ton = np.r_[self.ton, np.clip(ton, 0, 1).ravel()]

    def arc(self, a, b, ra, rb, monte=.7, n=6, evase=0., sens=None, tordu=0., enfoui=0., **k):
        """Branche courbe : elle monte d'abord, puis s'étale. evase : élargie à sa naissance, pour se fondre dans le tronc.
        sens : direction de la branche mère, que celle-ci prolonge avant de s'en écarter. tordu : ses détours, en part de la longueur ; les bouts ne bougent pas.
        enfoui : longueur prise dans le tronc, où la branche s'amincit pour n'en ressortir nulle part. Le bout est fermé en dôme : ouvert, il ferait un tuyau."""
        l = np.linalg.norm(b - a)
        ctrl = a + (b - a) * [.32, monte, .32] + self.al.normal(0, .06, 3) * l
        if sens is not None:
            ctrl = a + unite(.62 * sens + .38 * unite(ctrl - a)) * l * .42
        t = np.linspace(0, 1, n)[:, None]
        C = (1 - t) ** 2 * a + 2 * t * (1 - t) * ctrl + t ** 2 * b
        r = np.linspace(ra, rb, n) * (1 + evase * np.exp(-t[:, 0] * l / (2.2 * ra)))
        if tordu:
            for m in (2, 3):
                C = C + np.sin(m * np.pi * t) * self.bo.normal(0, 1, 3) * tordu * l * 1.6 / m
            r[1:-1] *= 1 + self.bo.normal(0, .05, n - 2)
        if enfoui:
            r *= .45 + .55 * np.clip(t[:, 0] * l / enfoui, 0, 1) ** .7
        bout = unite(b - ctrl)
        if rb > .03:
            u = np.array([.5, .87, 1.])
            self.branche(np.r_[C, b + bout * rb * u[:, None]], np.r_[r, rb * np.sqrt(1.0004 - u ** 2)], **k)
        else:
            self.branche(C, r, **k)
        return C

    def rameaux(self, a, b, r):
        """Brins en pointe, à trois pans, en bloc : a et b (n x 3)."""
        n = len(a)
        d = unite(b - a)
        x = unite(np.cross(d, [0.31, .9, .29]))
        y = np.cross(d, x)
        ang = np.arange(3) * 2 * np.pi / 3
        anneau = np.cos(ang)[None, :, None] * x[:, None] + np.sin(ang)[None, :, None] * y[:, None]
        P = np.concatenate([a[:, None] + anneau * r * 1.15, b[:, None]], 1).reshape(-1, 3)
        uv = np.tile(np.c_[np.r_[ang, ang[1]] * r, [0, 0, 0, 1]], (n, 1))
        uv[:, 1] *= np.repeat(np.linalg.norm(b - a, axis=1), 4)
        t = np.array([(0, 1, 3), (1, 2, 3), (2, 0, 3)])
        self.bois.ajouter(P, uv, (t[None] + 4 * np.arange(n)[:, None, None]).reshape(-1, 3))
        self.vent.append(np.tile([.4, .4, .4, .6], n))
        self.ton = np.r_[self.ton, np.repeat(self.bo.uniform(.3, .7, n), 4)]

    def charpente(self, depart, points, r_tronc, r_bout, monte, k=(4, 3, 3, 2)):
        """Relie chaque touffe au tronc : les touffes voisines partagent une branche, dont la section suit leur nombre."""
        total = len(points)

        def rayon(n):
            return max(r_bout, r_tronc * (n / total) ** .46)

        def croitre(p, pts, niveau, r, sens=None):
            if len(pts) <= 2:
                for q in pts:
                    self.arc(p, q, min(r, rayon(1) * 1.3), r_bout * .6, monte if niveau < 2 else .6, n=4 if niveau > 1 else 6, sens=sens, r_tronc=r_tronc)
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
                    croitre(p, g, niveau + 1, rayon(len(g)), sens)
                    continue
                q = p + (g.mean(0) - p) * (.52 if niveau == 0 else .45)
                r1 = min(r * .9, rayon(len(g)))
                p1, sens1 = p, sens
                if niveau == 0 and self.col is not None:                # la maîtresse branche sort du bord du tronc, qu'elle prolonge, et non d'un col étroit
                    v = unite((q - p) * [1, 0, 1])
                    p1 = p + v * max(self.col[1] - 1.15 * r1, 0) * .7 - [0, 1.3 * r1, 0]
                    sens1 = unite(.55 * v + [0, 1, 0])
                # Au nœud, la branche la plus grosse garde presque la section de la mère : pas de marche
                C = self.arc(p1, q, r1, r1 * .80, monte if niveau < 2 else .6, n=18 if niveau == 0 else 11 if niveau == 1 else 6,
                             evase=.30 if niveau == 0 else .18, sens=sens1, tordu=.034 if niveau < 2 else .040,
                             enfoui=1.5 * r1 if niveau == 0 and self.col is not None else 0., r_tronc=r_tronc)
                croitre(q, g, niveau + 1, r1 * .80, unite(C[-1] - C[-2]))

        croitre(depart, points, 0, r_tronc)

    # ---- feuilles
    def feuilles(self, forme, base, avant, haut, long, large, nature="verte", teinte=-1., galbe=0.):
        """n feuilles d'un coup : base, direction de la pointe, côté vers lequel la face regarde.
        galbe : la pointe retombe d'autant, en part de la longueur ; chaque feuille a alors son pli, sa largeur et sa courbure."""
        n = len(base)
        if not n:
            return
        avant = unite(avant)
        cote = unite(np.cross(avant, haut))
        dessus = np.cross(cote, avant)
        long, large, teinte = np.broadcast_to(long, n)[:, None], np.broadcast_to(large, n)[:, None], np.broadcast_to(teinte, n)
        if galbe:
            largeur, biais, pli, chute = (f(a, b, (n, 1)) for f, a, b in ((self.al.uniform, .86, 1.14), (self.al.normal, 0, .05), (self.al.uniform, .2, 1.9), (self.al.uniform, .1, 1.9)))
        for q, (V, T) in self.gabarits(forme, base[:, 1] * self.pose):
            m, k = len(q), len(V)
            x, y, z = V[None, :, 0] * large[q], V[None, :, 1] * large[q], V[None, :, 2] * long[q]
            if galbe:
                z2 = np.clip(V[None, :, 2], 0, 1) ** 2
                x = x * largeur[q] + biais[q] * long[q] * z2
                y = y * pli[q] - galbe * chute[q] * long[q] * z2
            P = base[q, None] + cote[q, None] * x[..., None] + dessus[q, None] * y[..., None] + avant[q, None] * z[..., None]
            I = (T[None] + k * np.arange(m)[:, None, None]).reshape(-1, 3)
            uv = np.tile(V[:, 3:] if V.shape[1] > 3 else np.c_[V[:, 0] + .5, V[:, 2]], (m, 1))
            self.ajouter_lames(P.reshape(-1, 3), uv, I, np.repeat(np.arange(m), k), nature, np.tile(.65 + .35 * np.clip(V[:, 2], 0, 1), m), np.repeat(teinte[q], k))

    def gabarits(self, forme, hauteur):
        """(rangs des feuilles, gabarit) : de près au ras du sol, plus simple en montant. hauteur : au-dessus du sol, en m, l'arbre une fois posé."""
        if forme not in PRES:
            return [(np.arange(len(hauteur)), tuple(np.array(x, t) for x, t in zip(FEUILLES[forme], ("f8", "i8"))))]
        g, tire, r = PRES[forme], self.fe.random(len(hauteur)), []
        niveau = np.zeros(len(hauteur), int) if "moyen" not in g else np.digitize(hauteur, (FROLE, HAUT if forme in SOBRE else 1e9))
        for i, l in enumerate((g["fin"], g.get("moyen"), g.get("haut") or ([FEUILLES[SOBRE[forme]]] if forme in SOBRE else None))):
            for j, (V, T) in enumerate(l or ()):
                q = np.flatnonzero((niveau == i) & ((tire * len(l)).astype(int) == j))
                if len(q):
                    r.append((q, (np.array(V, "f8"), np.array(T))))
        return r

    def ajouter_lames(self, P, uv, I, feuille, nature, vent, teinte=-1.):
        self.lames.append((P, uv, I, feuille + self.n_feuilles, np.full(len(P), NATURE[nature]), vent, np.broadcast_to(teinte, len(P))))
        self.n_feuilles += int(feuille.max()) + 1

    def touffes(self, forme, centres, par_brin, taille, rayon, brins=5, *, tombe=.2, face=.8, bout=.75, galbe=.15, nature="verte", part=None):
        """Autour de chaque centre : des brins ligneux, et les feuilles en spirale sur le dernier `bout` de ces brins, les plus jeunes à la pointe.
        taille : une feuille moyenne une fois l'arbre posé (REEL). `part` : (nature, proportion) des feuilles d'une autre couleur."""
        al, n = self.al, len(centres)
        long, large = np.array(taille) / self.pose
        d = unite(al.normal(0, 1, (n, brins, 3)) + [0, .35, 0])
        bouts = centres[:, None] + d * rayon * al.uniform(.6, 1.15, (n, brins, 1))
        a = np.repeat(centres, brins, axis=0)
        b = bouts.reshape(-1, 3)
        self.rameaux(a, b, .004 + rayon * .006)
        i, rang = np.repeat(np.arange(len(b)), par_brin), np.tile(np.arange(par_brin), len(b))
        total = len(i)
        s = (rang + al.random(total)) / par_brin                    # 0 : la plus basse du brin ; 1 : la pointe
        base = a[i] + (b[i] - a[i]) * (1 - bout * (1 - s))[:, None]
        axe = unite(b[i] - a[i])
        u = unite(np.cross(axe, [.31, .9, .29]))
        tour = (rang * 2.39996 + al.uniform(0, 2 * np.pi, len(b))[i] + al.normal(0, .35, total))[:, None]
        travers = np.cos(tour) * u + np.sin(tour) * np.cross(axe, u)
        avant = unite(travers + axe * (.9 * s * al.uniform(.3, 1.3, total))[:, None] - [0, 1, 0] * (tombe * al.uniform(.4, 1.6, total))[:, None])
        haut = unite(al.normal(0, 1 - face + .05, (total, 3)) + [0, 1, 0])
        if nature == "fleur":
            self.feuilles(forme, base, avant, haut, long * al.uniform(.85, 1.15, total), large, nature)
            return
        jeune = .35 * s + .65 * al.random(total)
        t = np.clip(1.30 - .56 * jeune + al.normal(0, .05, total), .7, 1.25)
        nat = np.full(total, nature, dtype=object)
        if part:
            nat[(al.random(total) < part[1]) & (s < .65)] = part[0]
        for v in np.unique(nat.astype(str)):
            q = nat == v
            self.feuilles(forme, base[q], avant[q], haut[q], long * t[q], large * t[q], v, jeune[q], galbe)

    def boules(self, centres, rayons):
        """Fruits (et noix) : icosaèdres subdivisés du cocotier, rangés dans le feuillage."""
        for p in centres:
            m = m74.Maillage()
            m74.noix(m, p, np.array(rayons), self.al)
            P, uv, I = m.P[0], m.uv[0], m.I[0]
            self.ajouter_lames(P, uv, I, np.zeros(len(P), int), "fruit", np.full(len(P), .35))


def octaedre(d):
    """Direction (repère glTF) en deux nombres, dans le repère d'Unreal : (0, 0) regarde le ciel. Constante sur une feuille : rien n'est interpolé."""
    x, y, z = d[:, 0], d[:, 2], d[:, 1]
    p = np.stack([x, y], 1) / (np.abs(x) + np.abs(y) + np.abs(z))[:, None]
    return np.where(z[:, None] < 0, (1 - np.abs(p[:, ::-1])) * np.where(p < 0, -1, 1), p)


def vers_le_vide(milieu, aire, volume):
    """Direction où le feuillage s'éclaircit, à l'échelle d'une touffe. Prise sur la couronne entière, elle ferait de chaque arbre une boule lisse."""
    l = np.ptp(milieu, axis=0).max()
    pas, flou = max(.12, l / 48), np.clip(l * .09, .25, .8)
    v = (milieu - milieu.min(0)) / pas + 4
    g = np.zeros(np.ceil(v.max(0)).astype(int) + 5)
    np.add.at(g, tuple(v.astype(int).T), aire)
    g = ndi.gaussian_filter(g, flou / pas)
    p = -np.stack([ndi.map_coordinates(d, v.T - .5, order=1) for d in np.gradient(g)], 1)
    p /= np.percentile(np.linalg.norm(p, axis=1), 70) + 1e-9
    return unite(p / np.maximum(np.linalg.norm(p, axis=1), 1)[:, None] + .35 * volume + [0, .2, 0])


def terminer(a, centre, axes):
    """Deux parties prêtes pour le GLB. Normales : celles de la feuille. Le volume de la touffe part dans UV1 : la matière en met 55 %, moins de près."""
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
    aire = np.zeros(nf)
    np.add.at(aire, fid[I[:, 0]], np.linalg.norm(faces, axis=1) / 2)
    volume = vers_le_vide(milieu, aire, unite((milieu - centre) / np.square(axes)))
    somme = np.zeros((nf, 3))
    np.add.at(somme, fid[I[:, 0]], faces)
    retourne = (somme * volume).sum(1) < 0
    # le sens des triangles suit le volume : la face avant regarde vers l'extérieur
    I = np.where(retourne[fid[I[:, 0]]][:, None], I[:, ::-1], I)
    faces = np.cross(P[I[:, 1]] - P[I[:, 0]], P[I[:, 2]] - P[I[:, 0]])
    Nf = np.zeros_like(P)
    for k in range(3):
        np.add.at(Nf, I[:, k], faces)
    # les fruits sont des volumes : leur normale vient de leur centre
    if (nature == NATURE["fruit"]).any():
        s = nature[I[:, 0]] == NATURE["fruit"]
        dehors = unite(P - milieu[fid])
        inverse = (dehors[I[:, 0]] * faces).sum(1) < 0
        I[s & inverse] = I[s & inverse][:, ::-1]
        f = nature == NATURE["fruit"]
        Nf[f] = dehors[f]
    N = unite(Nf)

    # occultation : surface de feuillage traversée vers le ciel ou vers les côtés, la plus faible des sorties
    pas = max(.3, np.ptp(milieu, axis=0).max() / 24)
    v = ((milieu - milieu.min(0)) / pas).astype(int)
    grille = np.zeros(v.max(0) + 1)
    np.add.at(grille, tuple(v.T), aire / pas ** 2)
    sorties = []
    for axe, sens, k in ((1, -1, .68), (0, -1, .86), (0, 1, .86), (2, -1, .86), (2, 1, .86)):
        g = np.flip(grille, axe) if sens < 0 else grille
        cumul = np.cumsum(g, axis=axe) - g / 2
        cumul = np.flip(cumul, axe) if sens < 0 else cumul
        sorties.append(np.exp(-k * cumul[tuple(v.T)]))
    occ = np.clip(np.max(sorties, axis=0) * 1.25, 0, 1)

    teinte = al.random(nf)
    C = np.c_[np.where(imposee < 0, teinte[fid], imposee) * 255, occ[fid] * 255, nature, vent * 255].round().astype("u1")
    feuillage = {"nom": "Feuillage", "sommets": P, "triangles": I, "uv": uv, "uv1": octaedre(volume)[fid], "normales": N, "couleurs": C, "voix": 1 / np.bincount(fid)[fid]}

    bois = a.bois.partie("Ecorce", "écorce")
    Pb = bois["P"].astype("f8")
    dist = np.sqrt((((Pb - centre) / axes) ** 2).sum(1))
    ouvert = np.clip(.25 + .75 * dist, .25, 1)
    if a.col is not None or a.nom.startswith("badamier"):          # sous sa couronne, un tronc ne voit le ciel que de côté
        ouvert = np.where(Pb[:, 1] < centre[1], np.minimum(ouvert, .42 + .5 * np.clip(np.hypot(Pb[:, 0], Pb[:, 2]) / axes[0], 0, 1)), ouvert)
    assert len(a.ton) == len(Pb), a.nom
    Cb = np.c_[np.clip(a.ton, 0, 1) * 255, ouvert * 255, np.clip(1 - Pb[:, 1] / .55, 0, 1) * 255, np.concatenate(a.vent) * 255]          # bleu : la terre qui rejaillit au pied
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
SOUS_TERRE = .5         # m de tronc sous le sol : encore 40 cm une fois l'arbre réduit, pour qu'un creux du sol n'en montre pas le dessous


def tronc(a, hauteur, r, penche=.03, pied=1.7):
    """Tronc court jusqu'à la fourche : racines étalées au pied, un peu tordu, renflé là où partent les branches et refermé en dôme entre elles."""
    n = 26
    s = np.r_[0, np.linspace(.03, 1, n - 1) ** 1.25]
    d = a.al.normal(0, penche * hauteur, 2) * 1.5
    e = a.bo.normal(0, .5 * penche * hauteur, 2)
    x, z = (d[i] * np.sin(s * np.pi) + e[i] * np.sin(2 * s * np.pi) for i in (0, 1))
    C = np.stack([x, s * hauteur, z], 1)
    R = r * (1 - .20 * np.sin(s * np.pi / 2) + .26 * np.exp(-(1 - s) * hauteur / (1.3 * r)))
    t = np.array([.40, .70, .90, 1.])
    a.fut(np.r_[[C[0] - [0, SOUS_TERRE, 0]], C, C[-1] + np.c_[0 * t, .55 * r * t, 0 * t]], np.r_[R[0], R, R[-1] * np.sqrt(1.0004 - t ** 2)], contreforts=1.15 * (pied - .55), nb=int(a.bo.integers(5, 8)))
    a.col = C[-1], R[-1]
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
    a.touffes("manguier", p, *TOUFFES[a.nom], tombe=.55, face=.45, bout=.45, galbe=.30)
    return centre, (R, H * .45, R)


def uru(a, H, R, n):
    fourche = tronc(a, H * .27, .025 * H, pied=1.35)
    centre = np.array([0, H * .63, 0])
    p = dome(a.al, n, centre, R * .9, H * .33, H * .27, creux=.3, bosses=.3)
    a.charpente(fourche, p, .030 * H, .028, .7, k=(4, 3, 2))
    a.touffes("uru", p, *TOUFFES[a.nom], tombe=.3, face=.55, bout=.55, galbe=.16)
    dehors = unite(p - centre)
    a.boules((p + dehors * .45)[a.al.permutation(n)[:24]] - [0, .3, 0], (.10, .115, .10))
    return centre, (R, H * .33, R)


def badamier(a, H, R, etages):
    al = a.al
    s = np.r_[0, np.linspace(.02, 1, 27) ** 1.35]
    f = a.bo.normal(0, .008 * H, (2, 2))
    C = np.stack([(f[0, i] * np.sin(2 * np.pi * s) + f[1, i] * np.sin(3 * np.pi * s)) if i < 2 else s * H * .93 for i in (0, 2, 1)], 1)
    a.fut(np.r_[[C[0] - [0, SOUS_TERRE, 0]], C], (.024 * H * (1 - .8 * np.r_[0, s]) + .03) * 1.04, cotes=24, contreforts=.95, nb=6)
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
    a.touffes("badamier", p, *TOUFFES[a.nom], tombe=.02, face=.85, bout=.5, galbe=.14, part=("seche", .12))
    return np.array([0, H * .55, 0]), (R, H * .3, R)


def marumaru(a, H, R, n):
    fourche = tronc(a, H * .16, .036 * H, penche=.02, pied=1.45)
    p = ombrelle(a.al, n, R * .94, H - .35, H * .25, H * .11)
    a.charpente(fourche, p, .034 * H, .025, .80, k=(4, 3, 3, 2))
    a.touffes("penne_4", p, *TOUFFES[a.nom], tombe=.12, face=.72, galbe=.16)
    return np.array([0, H * .66, 0]), (R, H * .28, R)


def flamboyant(a, H, R, n, fleuri):
    fourche = tronc(a, H * .22, .032 * H, penche=.05, pied=1.5)
    p = ombrelle(a.al, n, R * .93, H - .3, H * .25, H * .10)
    a.charpente(fourche, p, .030 * H, .020, .78, k=(4, 3, 3, 2))
    a.touffes("plume_7" if fleuri else "plume_9", p, *TOUFFES[a.nom], tombe=.1, face=.72, galbe=.22)
    if fleuri:
        d = p[a.al.random(n) < .74] + [0, .44, 0]
        a.touffes("fleur", d, 15, (.11, .11), .46, 4, tombe=0, face=.8, nature="fleur")          # 8-11 cm : Wikipedia, Delonix regia
    else:                                             # hors floraison : quelques longues gousses brunes
        q = p[a.al.permutation(n)[:int(n * .2)]] - [0, .25, 0]
        a.feuilles("lame", q, np.tile([0, -1., 0], (len(q), 1)) + a.al.normal(0, .1, (len(q), 3)), a.al.normal(0, 1, (len(q), 3)),
                   .45, .06, "seche")
    return np.array([0, H * .68, 0]), (R, H * .27, R)


def foret(a, H, R, n, forme="purau", lobes=6, etale=(.45, .8), gros=(.30, .52), etage=(-.15, .1), plat=.8, fut=.42):
    """Couronne en masses inégales sur un long fût. Le port (étalé en parasol, étagé, touffu) vient des proportions des masses."""
    al = a.al
    fourche = tronc(a, H * fut, .015 * H, penche=.035, pied=1.6)
    centre = np.array([0, H * (.71 if fut > .35 else .62), 0])
    masses = [(centre + [0, H * etage[1], 0], R * (gros[0] + gros[1]) * .64)]
    for k in range(lobes):
        az = k * 2 * np.pi / lobes + al.uniform(-.4, .4)
        d = R * al.uniform(*etale)
        masses.append((centre + [np.cos(az) * d, H * al.uniform(*etage), np.sin(az) * d], R * al.uniform(*gros)))
    part = np.array([r ** 2 for _, r in masses])
    p = np.concatenate([dome(al, max(8, int(n * q)), np.zeros(3), r, r * plat, r * plat * .8, creux=.25) + m
                        for (m, r), q in zip(masses, part / part.sum())])
    p[:, [0, 2]] -= p[:, [0, 2]].mean(0)
    a.arc(fourche, centre + [0, H * .10, 0], .011 * H, .05, monte=.7, r_tronc=.015 * H)
    a.charpente(fourche, p, .013 * H, .016, .72, k=(5, 3, 2))
    a.touffes(forme, p, *TOUFFES[a.nom], tombe=.3, face=.6, galbe=.16)
    return centre, (R, H * .29, R)


def haie(a, H, R, n, fleurs):
    al = a.al
    centre = np.array([0, H * .52, 0])
    p = dome(al, n, centre, R * .85, H * .40, H * .42, creux=.25, bosses=.14)
    for k in range(7):
        a.charpente(np.array([al.normal(0, .08), 0, al.normal(0, .08)]), p[k::7], .045, .006, .7, k=(2, 2, 2))
    a.touffes("hibiscus_f", p, *TOUFFES[a.nom], tombe=.2, face=.55, galbe=.16)
    dehors = unite((p - centre) / np.square([R, H * .45, R]))
    if fleurs:
        q = al.choice(np.flatnonzero(dehors[:, 1] > -.3), fleurs, replace=False)
        coeur, axe = p[q] + dehors[q] * al.uniform(.15, .23, (fleurs, 1)), unite(dehors[q] + al.normal(0, .3, (fleurs, 3)) + [0, .2, 0])
        avant, taille = unite(np.cross(axe, al.normal(0, 1, (fleurs, 3)))), al.uniform(.10, .135, fleurs) / a.pose
        a.rameaux(p[q], coeur, .004)               # le pédoncule : sans lui, une fleur flotterait hors des feuilles
        coeur = coeur - avant * taille[:, None] / 2
        a.feuilles("fleur_hibiscus", coeur, avant, axe, taille, taille, "fleur")
        a.feuilles("colonne", coeur, avant, axe, taille, taille, "fruit")
    return centre, (R, H * .45, R)


def fourre(a, H, R, n, forme, masses=5):
    """Sous-bois : une masse de feuilles posée au sol, irrégulière, sans tronc visible. Le nombre de masses grandit avec la hauteur, pas la feuille."""
    al = a.al
    centre = np.array([0, H * .42, 0])
    q = min(1, 5 / masses) ** .5
    monte = np.linspace(.40 * q, 1 - .62 * q, masses) if masses > 5 else np.full(5, .40)
    p = np.concatenate([dome(al, n // masses, np.zeros(3), R * k, H * h * q, H * .40 * q, creux=.2, bosses=.25) + [np.cos(z) * R * d, H * y, np.sin(z) * R * d]
                        for z, d, k, h, y in zip(np.arange(masses) * (1.257 if masses == 5 else 2.4) + al.uniform(-.4, .4, masses), al.uniform(.35, .65, masses) * (1.25 - .5 * monte),
                                                 al.uniform(.45, .65, masses), al.uniform(.35, .6, masses), monte)])
    p[:, [0, 2]] -= p[:, [0, 2]].mean(0)
    p[:, 1] = np.maximum(p[:, 1], .12)
    for k in range(6):
        a.charpente(np.array([al.normal(0, R * .3), 0, al.normal(0, R * .3)]), p[k::6], .04 * max(1, H / 3.2), .007, .7, k=(2, 2, 2))
    a.touffes(forme, p, *TOUFFES[a.nom], tombe=.35, face=.6, galbe=.16)
    return centre, (R, H * .55, R)


def bananier(a, H, pieds):
    al = a.al
    for i in range(pieds):
        az = i * 2 * np.pi / pieds + al.uniform(-.4, .4)
        base = np.array([np.cos(az), 0, np.sin(az)]) * (al.uniform(.3, .55) if i else 0)
        h = H * (.58 if i == 0 else al.uniform(.34, .55))
        sommet = base * 1.5 + [0, h, 0]
        a.arc(base, sommet, .13 * h / 2.5 + .02, .06, monte=.6, n=8, r_tronc=.2, cotes=18)
        nb = int(al.integers(8, 11))
        for j in range(nb):
            age = j / (nb - 1)
            morte = j == nb - 1 or (j == nb - 2 and i % 2 == 0)
            feuille_bananier(a, sommet - [0, .25 * age, 0], az + j * 2.4 + al.uniform(-.3, .3),
                             np.radians(-55 if morte else 82 - 62 * age), np.radians(35 if morte else 40 + 75 * age),
                             H * (.29 if morte else .37) * al.uniform(.85, 1.1), BANANIER / 2 / a.pose * (.65 if morte else 1), age, morte)
        if i == 0:                                    # un régime et sa fleur violette, sur le pied principal
            d = np.array([np.cos(az + 1), 0, np.sin(az + 1)])
            queue = a.arc(sommet - [0, .1, 0], sommet + d * .55 - [0, .85, 0], .04, .02, monte=-.4, n=6, r_tronc=.2)
            for y in np.linspace(0, .42, 5):
                ang = np.arange(9) * 2 * np.pi / 9 + y * 7
                a.boules(queue[-2] + [0, .3 - y, 0] + np.stack([np.cos(ang), 0 * ang, np.sin(ang)], 1) * .11, (.035, .10, .035))
    return np.array([0, H * .62, 0]), (H * .45, H * .4, H * .45)


def feuille_bananier(a, depart, az, lever, chute, L, demi, age, morte):
    """Pétiole, nervure courbe et limbe découpé en lambeaux : les déchirures du vent."""
    al = a.al
    n = 30
    s = np.linspace(0, 1, n)
    el = lever - chute * s ** 1.6
    T = np.stack([np.cos(el) * np.cos(az), np.sin(el), np.cos(el) * np.sin(az)], 1)
    C = depart + np.r_[[[0, 0, 0]], np.cumsum(T[:-1] * L * 1.2 / (n - 1), axis=0)]
    lat = np.array([-np.sin(az), 0, np.cos(az)])
    haut = unite(np.cross(lat, T))
    nature = "seche" if morte else "verte"
    m = m74.Maillage()                                 # la nervure est de la feuille, vert pâle, pas du bois : le milieu de l'image du limbe
    m74.tube(m, C[::2] - haut[::2] * np.linspace(.016, .004, len(C[::2]))[:, None], .005 + .033 * (1 - s[::2]) ** 1.3, 8)
    a.ajouter_lames(m.P[0], np.c_[np.full(len(m.P[0]), .5), 4 * m.uv[0][:, 1]], m.I[0], np.zeros(len(m.P[0]), int), nature, np.full(len(m.P[0]), .5), .5)
    largeur = demi * np.clip(np.sin(np.pi * np.clip((s - .1) / .9, 0, 1) ** .75), .0, 1) ** .45
    largeur[s > .99] = demi * .08
    teinte = al.random()
    for cote in (-1, 1):
        roulis = al.uniform(-.2, .25) + (.35 if age < .2 else 0)
        dechire = al.uniform(.2, 1.0, n) * (.15 + .85 * age)
        angle = roulis - (al.random(n) < .22 * (.3 + age)) * al.uniform(.3, 1.1, n) - (1.2 if morte else 0)
        lambeaux = []                                  # (premier rang, pli, ouverture de la déchirure) : les lanières d'un même lambeau pendent ensemble
        for i in range(3, n - 1):
            if i == 3 or al.random() < .28 * (.3 + age):
                lambeaux.append((i, angle[i], al.uniform(.05, .35) * dechire[i]))
        for (i, pli, trou), fin in zip(lambeaux, [x[0] for x in lambeaux[1:]] + [n - 1]):
            lambeau(a, C, T, lat * cote, haut, largeur, s, i, fin, pli, trou if i > 3 else 0., cote, nature, teinte)


def lambeau(a, C, T, lat, haut, largeur, s, i, fin, pli, trou, cote, nature, teinte):
    """Un morceau de limbe entre deux déchirures : bombé en travers, d'un seul tenant, le bord libre gondolé et les coins ronds. i, fin : ses rangs sur la nervure."""
    fe, j = a.fe, np.arange(i, fin + 1)
    t = np.array([0, .22, .48, .74, .92, 1.])
    m, k = len(j), len(t)
    direction = unite(lat * np.cos(pli) + haut[j] * np.sin(pli) + T[j] * .22)
    dehors = unite(np.cross(direction, T[j])) * cote                           # le dessus du limbe
    large = largeur[j]
    P = C[j][:, None] + direction[:, None] * (large[:, None] * t)[..., None]
    bombe = .10 * np.sin(np.pi * t ** .8) + .035 * t ** 2 * np.sin(j[:, None] * fe.uniform(.9, 1.5) + fe.uniform(0, 6.28))
    P += dehors[:, None] * (bombe * large[:, None])[..., None]
    ecart = np.linalg.norm(C[min(i + 1, len(C) - 1)] - C[i])
    bord = np.clip((t - fe.uniform(.05, .45)) / .6, 0, 1) ** 1.3                # la déchirure s'ouvre vers le bord, souvent sans atteindre la nervure
    if trou:
        P[0] += T[i] * (bord * ecart * (.12 + 1.6 * trou))[:, None]
    P[0, -1] -= direction[0] * large[0] * .05 - T[i] * ecart * .16             # coins ronds
    P[-1, -1] -= direction[-1] * large[-1] * .05 + T[fin] * ecart * .16
    q = (np.arange(m - 1)[:, None] * k + np.arange(k - 1)).ravel()
    I = np.concatenate([np.stack([q, q + 1, q + k + 1], 1), np.stack([q, q + k + 1, q + k], 1)])
    uv = np.stack(np.broadcast_arrays(.5 + .5 * cote * t, 4 * s[j][:, None]), -1).reshape(-1, 2)            # l'image se répète quatre fois en long
    a.ajouter_lames(P.reshape(-1, 3), uv, I, np.zeros(m * k, int), nature, np.tile(.5 + .5 * t, m), teinte)


def stipe(a, h, rt, ecart, cotes=16, racines=84):
    """Tronc de cocotier : cicatrices de palmes de 3 à 10 mm, inégales et de travers, et pied renflé pris dans un manchon de racines.
    ecart(y) : décalage de l'axe en x et z. Rend la cime."""
    al = np.random.default_rng(int(h * 1000))      # à part : la couronne ne dépend pas du tronc
    fut = lambda y: rt * (.82 + .25 * (1 - y / h) + .9 * np.exp(-y / (rt * 2.6)))

    def peau(r, y, t, ton):
        """Surface autour de l'axe : r, y (rang, méridien), ton (clarté). Le dernier méridien double le premier."""
        (n, w), (x, z) = r.shape, ecart(y)
        P = np.stack([x + r * np.cos(t), y, z + r * np.sin(t)], -1)
        q = np.arange((n - 1) * w).reshape(-1, w)[:, :-1].ravel()
        a.bois.ajouter(P.reshape(-1, 3), np.stack([np.broadcast_to(t * rt, r.shape), y], -1).reshape(-1, 2),
                       np.concatenate([np.stack([q, q + w + 1, q + 1], 1), np.stack([q, q + w, q + w + 1], 1)]))
        a.vent.append(np.repeat(np.clip(1 - r.mean(1) / rt, 0, 1) ** 3 * .75, w))
        a.ton = np.r_[a.ton, np.broadcast_to(ton, r.shape).ravel()]

    y0 = np.cumsum(al.uniform(.06, .15, int(h / .1) + 9))
    y0 = np.r_[0, y0[y0 < h - .05]]
    k, pas, t = len(y0), np.diff(np.r_[y0, h]), np.linspace(0, 2 * np.pi, cotes + 1)
    # trois rangs de sommets par cicatrice : l'arête, plus sombre, son revers, puis le fût
    rangs = lambda x: np.r_[0, np.repeat(x, 3), 0][:, None]
    y = np.r_[-SOUS_TERRE, (y0[:, None] + pas[:, None] * [0, .3, .75]).ravel(), h][:, None]
    sol = np.maximum(y, 0)
    relief = rangs(al.uniform(.003, .010, k)) * np.r_[0, np.tile([1, .25, 0], k), 0][:, None] * (1 + .5 * np.sin(t + rangs(al.uniform(0, 6.28, k))))
    travers = rangs(np.minimum(al.uniform(0, .02, k), .2 * pas)) * np.sin(t + rangs(al.uniform(0, 6.28, k))) * np.clip(sol / .3, 0, 1) * np.clip((h - sol) / .3, 0, 1)
    f = al.uniform(0, 6.28, 5)
    bosses = .03 * np.exp(-sol / .35) * sum(np.sin(m * t + p) for m, p in zip((3, 5, 8), f)) + .012 * np.sin(2.1 * sol + f[3]) * np.sin(t + f[4])
    peau(fut(sol) * (1 + bosses) + relief, y + travers, t, np.r_[.4, (al.normal(.52, .07, k)[:, None] + [-.22, 0, .05]).ravel(), .5][:, None])

    # manchon : une crête par racine, un creux sombre entre deux ; chacune sort du fût à sa hauteur et s'écarte au sol
    n = 2 * racines
    crete, t = np.arange(n) % 2 == 0, np.arange(n + 1) * 2 * np.pi / n
    t[:-1] += al.normal(0, .25 * np.pi / n, n)
    t[-1] = t[0] + 2 * np.pi
    houle = 1 + sum(.35 * np.sin(m * t[:-1] + p) for m, p in zip((2, 5), f))
    haut = (al.uniform(.10, .16, n) * houle + .02 * crete).clip(.04, .26)
    loin = (al.uniform(.03, .06, n) * houle + .015 * crete).clip(.01, .12)
    y = np.array([1, .7, .35, 0, 0])[:, None] * haut + np.array([0, 0, 0, .012, -.15])[:, None]
    r = fut(y.clip(0)) * 1.04 + np.array([-.03, .003, .30, .85, 1.1])[:, None] * loin * [[0], [1], [1], [1], [1]] + np.array([-.03, .011, .012, .008, 0])[:, None] * np.where(crete, 1, [[1], [-1], [-.8], [-.6], [0]])
    boucle = lambda x: np.c_[x, x[:, :1]][::-1]        # de bas en haut, comme le fût : les faces regardent dehors
    peau(boucle(r), boucle(y), t, boucle(np.where(crete, al.uniform(.15, .5, n), 0) * np.ones((5, 1))))
    x, z = ecart(h)
    return np.array([x, h, z])


def cocotier(a, H, penche, n_palmes, l_palme, n_noix, galbe):
    """Celui de 74_modeles, sans texture : mêmes palmes, noix dégagées, stipe à part."""
    al = a.al
    h = H - l_palme * .72                              # la couronne monte au-dessus du stipe ; l'échelle finale ajuste
    rt = .15 + .002 * H
    az = al.uniform(0, 2 * np.pi)
    sommet = stipe(a, h, rt, lambda y: [penche * (1 - (1 - y / h) ** galbe) * v for v in (np.cos(az), np.sin(az))])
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


# Par touffe : feuilles par brin, taille réelle, longueur des brins en m, nombre de brins. Réglé pour que la couronne vue du ciel garde
# la surface, les trous et la clarté qu'elle avait avec des feuilles deux fois trop grandes. Espèces de forêt et de sous-bois : déduites
TOUFFES = {
    "manguier_a": (12, REEL["manguier"], .62, 10), "manguier_b": (14, REEL["manguier"], .64, 12), "manguier_c": (18, REEL["manguier"], .52, 13),
    "uru_a": (8, REEL["uru"], .34, 6), "uru_b": (11, REEL["uru"], .60, 7),
    "badamier_a": (12, REEL["badamier"], .42, 7), "badamier_b": (12, REEL["badamier"], .42, 7),
    "marumaru_a": (8, REEL["marumaru"], .68, 5), "marumaru_b": (9, REEL["marumaru"], .72, 5),
    "flamboyant_fleuri": (7, REEL["flamboyant"], .48, 5), "flamboyant_vert": (6, REEL["flamboyant"], .38, 3),
    "foret_a": (10, REEL["purau"], .43, 5), "foret_b": (10, REEL["mape"], .49, 7), "foret_c": (12, REEL["mape"], .50, 7),
    "foret_d": (9, REEL["falcata"], .42, 6), "foret_e": (12, REEL["purau"], .54, 8), "foret_f": (6, REEL["tulipier"], .38, 7),
    "haie_rouge": (6, REEL["hibiscus"], .22, 7), "haie_rose": (6, REEL["hibiscus"], .22, 8), "haie_verte": (6, REEL["hibiscus"], .22, 7),
    "fourre_a": (15, REEL["goyavier"], .35, 12), "fourre_b": (16, REEL["jambosier"], .27, 11), "fourre_c": (11, REEL["purau"], .46, 9),
    "fourre_d": (9, REEL["mape"], .48, 9), "fourre_e": (10, REEL["purau"], .56, 10), "fourre_f": (8, REEL["tulipier"], .34, 5),
}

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
    "bananier_b": ("bananier", [5], 4.7, bananier, (8,), 602),
    "foret_a": ("foret", [3], 8.5, foret, (3.3, 310), 701),
    "foret_b": ("foret", [3], 11.5, foret, (4.0, 400, "mape"), 702),
    "foret_c": ("foret", [3], 14.5, foret, (4.7, 470, "mape"), 703),
    "foret_d": ("foret", [3], 13.0, foret, (6.4, 560, "penne_5", 9, (.35, .86), (.20, .36), (-.05, .07), .42), 704),           # étalé, comme les falcatas
    "foret_e": ("foret", [3], 9.5, foret, (4.6, 460, "purau", 10, (.30, .78), (.24, .44), (-.24, .14), .85, .30), 705),      # touffu, branchu bas
    "foret_f": ("foret", [3], 17.0, foret, (6.8, 640, "tulipier", 11, (.25, .82), (.22, .38), (-.24, .12), .9), 706),           # haut, étagé
    "haie_rouge": ("haie_fleurie", [5], 1.6, haie, (.95, 130, 22), 801),
    "haie_rose": ("haie_fleurie", [5], 2.3, haie, (1.25, 190, 45), 802),
    "haie_verte": ("haie_fleurie", [5], 1.7, haie, (1.0, 170, 0), 803),
    "fourre_a": ("fourre", [5], 2.4, fourre, (2.1, 190, "goyavier"), 811),
    "fourre_b": ("fourre", [5], 1.6, fourre, (1.93, 200, "jambosier"), 812),
    "fourre_c": ("fourre", [5], 3.2, fourre, (2.3, 210, "purau"), 813),
    "fourre_d": ("fourre", [5], 4.6, fourre, (2.5, 260, "mape", 7), 814),              # sous-étage : jeunes arbres feuillus jusqu'au sol
    "fourre_e": ("fourre", [5], 6.6, fourre, (2.8, 330, "purau", 10), 815),
    "fourre_f": ("fourre", [5], 9.2, fourre, (3.1, 400, "tulipier", 14), 816),
    "cocotier_8": ("cocotier", [0], 8.0, cocotier, (1.0, 22, 3.7, 15, 2.0), 901),
    "cocotier_11": ("cocotier", [0], 11.0, cocotier, (2.4, 25, 4.0, 18, 2.6), 902),
    "cocotier_14": ("cocotier", [0], 14.0, cocotier, (.5, 28, 4.1, 21, 1.6), 903),
    "cocotier_18": ("cocotier", [0], 18.0, cocotier, (2.8, 23, 4.0, 12, 3.0), 904),
}


def couleurs_de(nom):
    espece = VARIANTES[nom][0]
    k = dict(COULEURS[espece])
    if nom == "haie_rose":
        k["fleur"] = (.62, .08, .24)                   # hibiscus rose
    return k


def silhouette(P, I, pas=.08):
    """Le feuillage vu du ciel : centres (x, z) des mailles pleines."""
    o = P[:, [0, 2]].min(0) - pas
    n = (np.ptp(P[:, [0, 2]], axis=0) / pas).astype(int) + 3
    z = np.full((n[1], n[0]), -np.inf)
    S = np.c_[(P[:, [0, 2]] - o) / pas, P[:, 1]][I].astype("f8")
    projeter(S, S[..., 2:], z, np.zeros((*z.shape, 1)))
    j, i = np.nonzero(np.isfinite(z))
    return np.c_[i + .5, j + .5] * pas + o


def aire_vue_du_ciel(P, I):
    return float(len(silhouette(P, I)) * .08 ** 2)


def pied(P):
    """Rayon du bois à la hauteur du sol : ce que la pente ne doit pas dégager."""
    k = P[:, 1] < .35
    return round(float(np.hypot(*P[k][:, [0, 2]].T).max()), 2) if k.any() else 0.


def libre(y, voix):
    """Hauteur libre sous le feuillage : le centième le plus bas. Chaque feuille a une voix, quel que soit son nombre de points."""
    k = np.argsort(y)
    return float(np.interp(.01, np.cumsum(voix[k]) / voix.sum(), y[k]))


def fabriquer(nom):
    espece, formes, H, fonction, args, graine = VARIANTES[nom]
    a = Arbre(graine, POSE.get(nom, 1.))
    a.nom = nom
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
            "aire_m2": round(aire_vue_du_ciel(parties[0]["sommets"], parties[0]["triangles"]), 2), "pied_m": pied(parties[1]["sommets"]),
            "libre_m": round(libre(parties[0]["sommets"][:, 1], parties[0]["voix"]), 2),
            "centre_xz_m": np.round(milieu, 2).tolist(), "triangles": int(sum(len(p["triangles"]) for p in parties)), "limbe": IMAGES.get(nom) or IMAGES[espece],
            "couleurs": couleurs_de(nom), "licence": LICENCE}


def produire():
    SORTIE.mkdir(parents=True, exist_ok=True)
    limbes.ecrire_images(SORTIE, REEL)
    f = SORTIE / "modeles.json"
    voulus = [n for n in sys.argv[1:] if n in VARIANTES] or list(VARIANTES)         # refaire un seul modèle laisse les autres en place
    fiches = {x["nom"]: x for x in json.loads(f.read_text(encoding="utf-8"))["arbres"]} if f.exists() else {}
    with ProcessPoolExecutor(3) as ex:
        fiches |= {x["nom"]: x for x in ex.map(fabriquer, voulus)}
    fiches = [fiches[n] for n in VARIANTES if n in fiches]
    doc = {"unites": "mètres, Y vers le haut (glTF), pied à l'origine",
           "couleurs_de_sommets": "R teinte par feuille, V occultation, B nature (0 verte, 85 rousse/sèche, 168 fleur, 255 fruit), A vent",
           "proportions": "feuilles : tailles de flores (REEL dans 75_arbres_tahiti.py) ; port et silhouette écrits de mémoire, non mesurés", "arbres": fiches}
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
        petit = f["espece"] in ("bananier", "haie_fleurie", "cocotier")
        if not (f["triangles"] < 700000 if petit else 60000 <= f["triangles"] <= 2500000):
            fautes.append((f["nom"], "triangles", f["triangles"]))
        if f["espece"] != "cocotier" and np.hypot(*f["centre_xz_m"]) > .1 * f["rayon_m"]:
            fautes.append((f["nom"], "couronne décentrée", f["centre_xz_m"]))
        bas = min(x["POSITION"][:, 1].min() for x in g.values())
        if bas < (-.2 if f["espece"] in ("bananier", "haie_fleurie") else -.65):          # troncs et sous-bois plongent sous le sol : ils suivent mieux la pente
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
