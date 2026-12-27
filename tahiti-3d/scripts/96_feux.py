"""Feux tricolores : carrefours, phases, lignes d'arrêt, mâts et modèles.

Relevé : quels carrefours ont des feux (OpenStreetMap, © contributeurs OpenStreetMap, ODbL, via Overture Maps). Un point y désigne un carrefour, pas un mât.
Déduit : les phases et leurs durées, la place et le nombre des mâts, la ligne d'arrêt. Modèles : d'après les vues de rue libres de 2019, avenue du Prince Hinoi.
Rien n'entre dans vie.bin ni dans vie_trottoirs.bin, tirés de la BD carto : tout ce qui vient d'OpenStreetMap reste dans des fichiers à part.

carrefours : rattache les feux, calcule les phases, pose les mâts et les lignes d'arrêt.
modeles    : mât droit, potence, poteau et boîtier pour piétons.
controler  : relit vie_feux.bin, seconde par seconde : jamais deux flux en conflit au vert ou à l'orange, ni une voiture au vert sur un passage au vert.
Sorties : Donnees/vie_feux.bin (format : ecrire()), Donnees/instances_feux.bin (sans la vie : feux éteints), produits/gltf/habillage_feux.json,
          produits/modeles/feux/, docs/rapports/feux.json
À lancer en dernier, après 92b_poser_rue.py et 94b_jardin_poser.py : les mâts évitent ce qui est posé. Usage : python scripts/96_feux.py [carrefours] [modeles] [controler]      sans argument : tout
"""
import importlib
import json
import struct
import sys
from itertools import combinations, product

import numpy as np
import shapely
from scipy.sparse import coo_matrix
from scipy.sparse.csgraph import connected_components
from scipy.spatial import cKDTree

from commun import ORIGINE, PRODUITS, RAPPORTS
from maillage import Sol

S, V, O, R = (importlib.import_module(n) for n in ("36_sol", "88_vie", "83_mobilier_osm", "78_rues"))
SORTIE = V.DONNEES_UE / "vie_feux.bin"

LOIN = 38.                      # m du point d'OpenStreetMap au carrefour, au plus
COURTE = 14.                    # m : une voie plus courte entre deux raccords est dans le carrefour, on ne s'y arrête pas
ETENDUE = 42.                   # m du milieu du carrefour, au plus
MEME = 9.                       # m entre les milieux de deux groupes de trajectoires qui se croisent : le même carrefour
VERT_S = {1: 9., 2: 11., 3: 14., 4: 18., 5: 18.}      # s de vert, selon la rue la plus importante de la phase (88_vie.RANG)
ORANGE_S, ROUGE_S = 3., 1.      # orange ; puis rouge partout
PIETON_S, MARCHE = 6., 1.1      # s de vert au moins pour les piétons ; m/s, le passant le plus lent de TahitiPietons
BANDES, RECUL = 2., 1.2         # m : demi-longueur des bandes d'un passage ; de là à la ligne d'arrêt
FILE_M = 6., 10., 15., 20.      # m avant la ligne : de là, les conducteurs doivent voir leur feu
AMORCE = .3                     # m : ligne d'une amorce de voie
MODELES = ["feu_droit", "feu_potence", "feu_poteau_pieton", "feu_boitier_pieton"]
VOITURE, PIETON = 0, 1


# ---------------------------------------------------------------- lecture
T_ELEMENT = np.dtype([("point", "<u4"), ("points", "<u4"), ("suite", "<u4"), ("suites", "<u4"), ("conflit", "<u4"), ("conflits", "<u4"), ("long", "<f4"), ("oppose", "<i4"),
                      ("raccord", "u1"), ("rang", "u1"), ("drapeaux", "u1"), ("classe", "u1")])
T_CONFLIT = np.dtype([("autre", "<u4"), ("s0", "<f4"), ("s1", "<f4"), ("t0", "<f4"), ("t1", "<f4"), ("soeurs", "<u4")])
T_ARETE = np.dtype([("point", "<u4"), ("points", "<u4"), ("a", "<u4"), ("b", "<u4"), ("traversee", "<u4"), ("long", "<f4"), ("foule", "<f4")])


def tables(f, tete, types):
    d, o, r = f.read_bytes(), 4 * tete, []
    for n, (t, k) in zip(struct.unpack_from(f"<{len(types)}I", d, o - 4 * len(types)), types):
        a = np.frombuffer(d, t, n * k, o)
        o += a.nbytes
        r.append(a.reshape(-1, k) if k > 1 else a)
    return r


class Reseau:
    """Voies, raccords et croisements de vie.bin ; passages de vie_trottoirs.bin. Mètres depuis ORIGINE, y vers le nord."""

    def __init__(self):
        self.E, P, s, self.C = tables(V.DONNEES_UE / "vie.bin", 8, [(T_ELEMENT, 1), ("<f4", 5), (np.dtype([("k", "<u4"), ("w", "<f4")]), 1), (T_CONFLIT, 1), ("<f4", 10), ("<f4", 6)])[:4]
        self.p = [P[e["point"]:e["point"] + e["points"], :2] * (1., -1.) for e in self.E]
        self.suites = [s["k"][e["suite"]:e["suite"] + e["suites"]].astype(int) for e in self.E]
        self.origine = np.full(len(self.E), -1)
        for i, l in enumerate(self.suites):
            if not self.E["raccord"][i]:
                self.origine[l] = i
        self.vif = (self.E["raccord"] == 1) & (self.origine >= 0)                       # les autres raccords, aucune voie n'y mène
        self.avant = {}
        for i in np.flatnonzero(self.vif):
            self.avant.setdefault(int(self.suites[i][0]), []).append(int(i))
        self.A, Q = tables(V.DONNEES_UE / "vie_trottoirs.bin", 7, [(T_ARETE, 1), ("<f4", 5), ("<u4", 2), ("<u4", 1), ("<f4", 6)])[:2]
        self.traversees = {i: Q[a["point"]:a["point"] + a["points"], :2] * (1., -1.) for i, a in enumerate(self.A) if a["traversee"]}

    def conflits(self, i):
        e = self.E[i]
        return self.C[e["conflit"]:e["conflit"] + e["conflits"]]

    def lieu(self, i, s):
        """Point et direction à l'abscisse s."""
        q = self.p[i]
        u = np.linspace(0, self.E["long"][i], len(q))
        a, b = (np.array([np.interp(np.clip(s + e, 0, u[-1]), u, q[:, c]) for c in (0, 1)]) for e in (-.6, .6))
        return np.array([np.interp(s, u, q[:, c]) for c in (0, 1)]), (b - a) / max(np.hypot(*(b - a)), 1e-6)


# ---------------------------------------------------------------- carrefours
def noeuds(r):
    """Numéro de carrefour de chaque raccord : ceux qui partagent un bout de voie, puis les groupes qui se croisent au même endroit (deux rues sans virage possible)."""
    n, k = len(r.E), np.flatnonzero(r.vif)
    a, b = np.concatenate([k, k]), np.concatenate([n + r.origine[k], 2 * n + np.array([r.suites[i][0] for i in k])])
    m = connected_components(coo_matrix((np.ones(len(a)), (a, b)), (3 * n, 3 * n)), directed=False)[1][:n]
    milieu = np.array([p.mean(0) for p in r.p])
    centre = np.c_[[np.bincount(m[k], milieu[k, c], 3 * n) for c in (0, 1)]].T / np.maximum(np.bincount(m[k], minlength=3 * n), 1)[:, None]
    qui = np.repeat(np.arange(n), r.E["conflits"])
    autre = r.C["autre"][np.concatenate([np.arange(e["conflit"], e["conflit"] + e["conflits"]) for e in r.E]).astype(int)].astype(int)
    v = r.vif[qui] & r.vif[autre]
    a, b = m[qui[v]], m[autre[v]]
    v = np.hypot(*(centre[a] - centre[b]).T) < MEME
    m = connected_components(coo_matrix((np.ones(v.sum()), (a[v], b[v])), (3 * n, 3 * n)), directed=False)[1][m]
    return np.where(r.vif, m, -1)


def croisement(r, membres):
    """Vrai si deux flux venus de deux directions s'y coupent : sinon c'est un simple changement de voie."""
    dedans = set(membres.tolist())
    for i in membres:
        a = r.p[i][1] - r.p[i][0]
        for c in r.conflits(i):
            j = c["autre"]
            if j in dedans and not c["soeurs"]:
                b = r.p[j][1] - r.p[j][0]
                if abs(a[0] * b[1] - a[1] * b[0]) > .5 * np.hypot(*a) * np.hypot(*b):
                    return True
    return False


def zone(r, noeud, graine):
    """Tous les raccords du carrefour : ceux du nœud, et des nœuds voisins reliés par une voie où l'on ne peut pas s'arrêter."""
    milieu = np.concatenate([r.p[i] for i in np.flatnonzero(noeud == graine)]).mean(0)
    pris = {graine}
    while True:
        dedans = np.flatnonzero(np.isin(noeud, list(pris)))
        voies = {int(v) for i in dedans for v in (r.suites[i][0], r.origine[i])}
        courtes = [v for v in voies if r.E["long"][v] < COURTE and np.hypot(*(r.p[v].mean(0) - milieu)) < ETENDUE]
        voisins = {int(noeud[k]) for v in courtes for k in [*r.suites[v], *avant(r, v)]} - pris
        if not voisins:
            return set(dedans.tolist()), milieu
        pris |= voisins


def avant(r, v):
    """Raccords qui mènent à la voie v."""
    return r.avant.get(int(v), [])


def bras(r, dedans):
    """Voies qui arrivent, réunies par rue ; pour chacune, ce qu'elle parcourt dans le carrefour et les voies où elle en sort. Puis les amorces : quelques mètres de voie où personne n'arrive."""
    origines = {int(r.origine[i]) for i in dedans}
    sorties = {int(r.suites[i][0]) for i in dedans}
    interieures = {v for v in origines & sorties if r.E["long"][v] < COURTE}
    amorces = {v for v in origines - interieures if r.E["long"][v] < 25 and not avant(r, v)}
    entrees = sorted(origines - interieures - amorces)
    bouts = {v: r.lieu(v, float(r.E["long"][v])) for v in entrees}
    groupes = []
    for v in entrees:
        p, t = bouts[v]
        for g in groupes:
            if any(np.hypot(*(p - bouts[w][0])) < 5.5 and t @ bouts[w][1] > .85 for w in g):
                g.append(v)
                break
        else:
            groupes.append([v])
    l = []
    for g in groupes:
        flux, fin, pile = set(), set(), list(g)
        while pile:
            v = pile.pop()
            for k in r.suites[v]:
                if k in dedans and k not in flux:
                    flux.add(int(k))
                    w = int(r.suites[k][0])
                    if w in interieures and w not in flux:
                        flux.add(w)
                        pile.append(w)
                    elif w not in interieures:
                        fin.add(w)
        l.append({"voies": g, "flux": flux, "sorties": fin, "classe": int(max(r.E["classe"][v] for v in g))})
    return l, amorces


def se_genent(r, a, b):
    """Deux bras dont les voitures se coupent, se rejoignent ou se frôlent dans le carrefour."""
    if a["flux"] & b["flux"]:
        return True
    return any(int(c["autre"]) in b["flux"] for i in a["flux"] for c in r.conflits(i))


def partager(n, genes):
    """Le moins de phases possible, chacune faite de bras qui ne se gênent pas ; à égalité, les phases les mieux remplies."""
    libres = [g for k in range(n, 0, -1) for g in combinations(range(n), k) if not any((a, b) in genes for a, b in combinations(g, 2))]
    meilleur = [None]

    def chercher(reste, faits):
        if not reste:
            if meilleur[0] is None or len(faits) < len(meilleur[0]):
                meilleur[0] = faits
            return
        if meilleur[0] is not None and len(faits) + 1 >= len(meilleur[0]):
            return
        x = min(reste)
        for g in libres:
            if x in g and set(g) <= reste:
                chercher(reste - set(g), [*faits, g])
    chercher(set(range(n)), [])
    return meilleur[0]


def passages_du(r, dedans, l):
    """Passages piétons que franchissent les voitures du carrefour, avant leur ligne ou en sortant : {arête: bras qui le franchissent}."""
    proches = {}
    traits = {k: shapely.LineString(q) for k, q in r.traversees.items()}
    par_bras = [(b["flux"], b["voies"], b["sorties"]) for b in l]
    tout = np.concatenate([r.p[i] for i in dedans])
    arbre = cKDTree(tout)
    for k, t in traits.items():
        if arbre.query(shapely.get_coordinates(t))[0].min() > 18:
            continue
        qui, seul = set(), True
        for n, (flux, voies, sorties) in enumerate(par_bras):
            for v in [*flux, *voies, *sorties]:
                li = shapely.LineString(r.p[v])
                if not li.intersects(t):
                    continue
                s = li.project(shapely.intersection(li, t).centroid)
                if v in voies and r.E["long"][v] - s > 16 or v in sorties and s > 16:
                    seul = False                                       # trop loin du carrefour : un passage ordinaire
                else:
                    qui.add(n)
        # Une voiture venue d'ailleurs que du carrefour y passe aussi : pas de feu pour ce passage
        if qui and seul:
            autres = {v for b in l for v in b["sorties"]}
            if all(set(map(int, avant(r, v))) <= dedans for v in autres if shapely.LineString(r.p[v]).intersects(t)):
                proches[k] = qui
    return proches


def ligne_d_arret(r, v, passages):
    """Abscisse de la ligne d'arrêt sur la voie v : avant les bandes du passage, et avant ce que frôlent ceux qui tournent."""
    L = float(r.E["long"][v])
    s = L - .4
    li = shapely.LineString(r.p[v])
    for k in passages:
        t = shapely.LineString(r.traversees[k])
        if li.intersects(t):
            u = li.project(shapely.intersection(li, t).centroid)
            if L - u < 16:
                s = min(s, u - BANDES - RECUL)
    for c in r.conflits(v):
        if r.E["raccord"][c["autre"]] and c["s1"] > L - 8 and c["s0"] > 3:
            s = min(s, float(c["s0"]) - .5)
    return max(s, .5)


def fenetres(cycle, occupe):
    """Moments du cycle où aucun des bras donnés ne roule : [(début, durée)]."""
    q = np.arange(0, cycle, .5)
    libre = np.ones(len(q), bool)
    for a, d in occupe:
        libre &= ~(((q - a) % cycle) < d)
    if libre.all():
        return [(0., cycle)]
    k = int(np.argmin(libre))
    b = np.flatnonzero(np.diff(np.r_[0, np.roll(libre, -k), 0]))
    return [((q[(i + k) % len(q)]), (j - i) * .5) for i, j in zip(b[::2], b[1::2])]


def regler(r, l, passages):
    """Phases du carrefour : début et durée du vert de chaque bras et de chaque passage, et durée du cycle."""
    genes = {(a, b) for a, b in combinations(range(len(l)), 2) if se_genent(r, l[a], l[b])}
    phases = sorted(partager(len(l), genes), key=lambda g: -max(l[k]["classe"] for k in g))
    degager = {k: float(r.A["long"][k]) / MARCHE + 1 for k in passages}
    for a_part in (False, True):                                        # une phase pour les piétons seuls, s'il en faut une
        t, vert = 0., {}
        for g in phases:
            d = max(VERT_S[l[k]["classe"]] for k in g)
            for k in g:
                vert[k] = (t, d)
            t += d + ORANGE_S + ROUGE_S
        if a_part:
            t += PIETON_S + max(degager.values()) + ROUGE_S
        pieds = {}
        for k, qui in passages.items():
            # Le bonhomme ne passe au vert que quand le dernier à passer à l'orange a quitté le carrefour, et au rouge assez tôt pour finir de traverser
            f = max(fenetres(t, [(vert[b][0], vert[b][1] + ORANGE_S + ROUGE_S) for b in qui]), key=lambda x: x[1], default=(0., 0.))
            pieds[k] = (float(f[0]), float(f[1] - degager[k]))
        # Deux passages qui partent ensemble et finissent à moins de 3 s d'écart s'arrêtent ensemble : un seul poteau sert aux deux
        pieds = {k: (a, min(e for b, e in pieds.values() if b == a and e > d - 3)) for k, (a, d) in pieds.items()}
        if all(d >= PIETON_S - .6 for _, d in pieds.values()):
            break
    return t, vert, pieds, genes, phases


# ---------------------------------------------------------------- mâts et lignes
def instances(nom):
    f = V.DONNEES_UE / f"instances_{nom}.bin"
    if not f.exists():
        return np.zeros(0, str), np.zeros((0, 2))
    return importlib.import_module("91_trottoirs").instances(nom)[:2]


class Place:
    """Où planter un mât : au bord de la chaussée, hors des murs, des arbres, du mobilier et des lignes de marche."""

    def __init__(self, r):
        self.contour = shapely.from_wkb((S.SORTIE / "chaussee.wkb").read_bytes())
        shapely.prepare(self.contour)
        self.bati, self.sol, self.pris = np.asarray(S.lire("bati")) > 0, Sol(), []
        # Le feu qu'avait posé 83_mobilier_osm.py est remplacé : il ne gêne pas
        noms = {f.stem.removeprefix("instances_") for f in V.DONNEES_UE.glob("instances_*.bin")} - {"feux", "circulation", "voisins", "bati"}
        self.gene = cKDTree(np.concatenate([p[n != "feu_tricolore"] if len(n) else p for n, p in map(instances, sorted(noms))]))
        self.feuillage = cKDTree(instances("arbres")[1])
        n, _, t = importlib.import_module("91_trottoirs").instances("mobilier")
        auto = np.isin(n, list(V.VEHICULES))
        self.garees = shapely.STRtree(shapely.transform(V.boites(t[auto], n[auto])[2], lambda c: c + V.COIN))
        A, Q = tables(V.DONNEES_UE / "vie_trottoirs.bin", 7, [(T_ARETE, 1), ("<f4", 5), ("<u4", 2), ("<u4", 1), ("<f4", 6)])[:2]
        self.marche = cKDTree(np.concatenate([V.reechantillonner(Q[a["point"]:a["point"] + a["points"], :2] * (1., -1.), .4)[0] for a in A if not a["traversee"]]) + ORIGINE)

    def route(self, p):
        return bool(shapely.contains_xy(self.contour, *p))

    def bord(self, p, d, loin=9.):
        """Distance de p, sur la chaussée, au bord dans la direction d ; None s'il est trop loin."""
        for s in np.arange(.2, loin, .1):
            if not self.route(p + d * s) and not self.route(p + d * (s + .35)):
                return float(s)
        return None

    def libre(self, p, serre=False):
        i, j = self.sol_case(p)
        a = np.arange(8) * np.pi / 4
        mur = self.bati[self.sol_case(p + .38 * np.c_[np.cos(a), np.sin(a)])] if serre else self.bati[i - 1:i + 2, j - 1:j + 2]
        return (not mur.any() and shapely.distance(self.contour, shapely.Point(p)) > .28 and self.gene.query(p)[0] > .55
                and self.feuillage.query(p)[0] > 1.4 and not len(self.garees.query(shapely.Point(p), "dwithin", .45))
                and self.marche.query(p)[0] > .42 and all(np.hypot(*(p - q)) > .8 for q in self.pris))

    def vu(self, p, yeux):
        """Aucun mur entre ce mât et les conducteurs de la file, à 60 cm près."""
        for o in yeux:
            w = (p - o)[::-1] * (-.6, .6) / np.hypot(*(p - o))
            if any(self.bati[self.sol_case(o + (p + k * w - o) * np.arange(0, 1, .015)[:, None])].any() for k in (-1, 0, 1)):
                return False
        return True

    @staticmethod
    def sol_case(p):
        return importlib.import_module("91_trottoirs").case(np.asarray(p))

    def poser(self, p, dehors, long_, cotes=(.62, .48, .8, 1., 1.25), glisse=(0., .5, -.5, 1., -1., 1.5, -1.5, 2.2, -2.2), yeux=(), serre=False):
        """Première place libre près de p, un point du bord ; dehors : vers le trottoir ; long_ : le long de la rue."""
        for g in glisse:
            for c in cotes:
                q = p + long_ * g + dehors * c
                if not self.route(q) and self.libre(q, serre) and self.vu(q, yeux):
                    self.pris.append(q)
                    return q
        return None


def lignes_du_bras(r, b, passages):
    """Même ligne pour toutes les voies d'une rue : la plus en retrait. {voie: abscisse}, et son milieu."""
    s = {v: ligne_d_arret(r, v, passages) for v in b["voies"]}
    p, t = {}, {}
    for v in s:
        p[v], t[v] = r.lieu(v, s[v])
    d = np.mean(list(t.values()), 0)
    d /= np.hypot(*d)
    recul = min(p[v] @ d for v in s)
    for v in s:
        s[v] = max(.5, s[v] - (p[v] @ d - recul))
    return s, d


def planter(r, place, l, passages, groupe_bras, groupe_passage, pieds, rng):
    """Mâts d'un carrefour : (x, y, cap, modèle, groupe). Un à droite de chaque bras, potence s'il a deux voies ou plus ; un de plus sur le terre-plein ; un boîtier ou un poteau à chaque bout de passage."""
    mats, traits, manque, poteaux = [], [], [], []
    for n, b in enumerate(l):
        s, d = lignes_du_bras(r, b, passages)
        droite = np.array([d[1], -d[0]])
        cap = lambda: np.arctan2(-d[1], -d[0]) + rng.normal(0, .035)
        # Une petite rue, une façade ou un angle de mur à droite de la ligne : ligne et mât reculent ensemble. Sinon ils restent là, et le mât va en face
        reculs = (0., *np.arange(1., min(15., min(s.values()) - 6)))
        for serre, recul in [(a, x) for a in (False, True) for x in reculs] + [(True, 0.)]:
            pts = {v: r.lieu(v, s[v] - recul)[0] + ORIGINE + d * .35 for v in s}
            ordre = sorted(pts, key=lambda v: -(pts[v] @ droite))                 # de la droite vers la gauche
            e = place.bord(pts[ordre[0]], droite, 9. if recul else 13.)
            yeux = [r.lieu(ordre[0], max(s[ordre[0]] - recul - x, 0.))[0] + ORIGINE for x in FILE_M]
            q = place.poser(pts[ordre[0]] + droite * e, droite, d, yeux=yeux, serre=serre) if e else None
            if q is not None:
                break
        b["lignes"] = s = {v: x - recul for v, x in s.items()}
        if q is not None:
            mats.append((*q, cap(), "feu_potence" if len(s) > 1 else "feu_droit", groupe_bras[n]))
        a = pts[ordre[-1]]
        g = place.bord(a, -droite, 9. if q is None else 4.5)
        if g and (len(s) > 1 or q is None):                                       # un second mât sur un terre-plein assez large ; en face, si une façade bouche la droite
            fin = next((x for x in np.arange(.4, 9., .1) if place.route(a - droite * (g + x))), None)
            if fin and fin > .8 or q is None:
                h = place.poser(a - droite * g, -droite, d, (min(.62, fin / 2), .5) if fin else (.62, .48, .8, 1., 1.25), yeux=yeux)
                if h is not None:
                    mats.append((*h, cap(), "feu_droit", groupe_bras[n]))
        if not any(m[4] == groupe_bras[n] for m in mats):                         # caché par un angle de mur : un feu quand même à la ligne, et son rappel de l'autre côté du carrefour, face à la file
            q, h = place.poser(pts[ordre[0]] + droite * e, droite, d, serre=True) if e else None, None
            for x, cote in product(np.arange(12., 44., 2.), (droite, -droite)):
                p = pts[ordre[0]] + d * x
                g = place.bord(p, cote, 10.) if place.route(p) else None
                h = place.poser(p + cote * g, cote, d, yeux=yeux) if g else None
                if h is not None:
                    break
            mats += [(*z, cap(), "feu_droit", groupe_bras[n]) for z in (q, h) if z is not None]
            if h is None:
                manque.append(f"bras {n} mal vu" if q is not None else n)
        # Ligne d'effet des feux : tirets de 50 cm, large de 15 cm, sur les voies qui arrivent
        u0, u1 = -1.35 if len(s) > 1 or not e else -min(e - .15, 1.6), (pts[ordre[0]] - pts[ordre[-1]]) @ droite + 1.35
        if e:
            u0 = -min(e - .15, 1.6)
        u = np.arange(0, u1 - u0 - .3, 1.)
        for x in u:
            c = pts[ordre[0]] - droite * (u0 + x)
            traits.append((c, -droite, min(.5, u1 - u0 - x)))
    for k in passages:
        t = r.traversees[k] + ORIGINE
        fin = V.reechantillonner(t, .1)[0]
        sur = np.flatnonzero(shapely.contains_xy(place.contour, *fin.T))
        if not len(sur):
            manque.append(f"passage {k}")
            continue
        bouts = fin[sur[0]], fin[sur[-1]]
        d = (bouts[1] - bouts[0]) / np.hypot(*(bouts[1] - bouts[0]))
        for p, sens in ((bouts[0], 1.), (bouts[1], -1.)):
            cap = np.arctan2(*(sens * d)[::-1])
            pres = [m for m in mats if m[3] in ("feu_droit", "feu_potence") and np.hypot(m[0] - p[0], m[1] - p[1]) < 4.2]
            if pres:
                m = min(pres, key=lambda m: np.hypot(m[0] - p[0], m[1] - p[1]))
                mats.append((m[0], m[1], cap, "feu_boitier_pieton", groupe_passage[k]))
                continue
            if any(np.hypot(*(p - q)) < 4 and np.cos(cap - c) > .8 and pieds[k] == pieds[autre] for q, c, autre in poteaux):
                continue                                                      # le poteau du passage voisin, au même vert, suffit
            large = np.array([-d[1], d[0]])
            q = place.poser(p, -sens * d, large, glisse=(1.9, -1.9, 2.3, -2.3, 2.8, -2.8, 1.5, -1.5, 3.4, -3.4, 4.2, -4.2, 5., -5.))
            if q is None:
                manque.append(f"passage {k}")
            else:
                mats.append((*q, cap, "feu_poteau_pieton", groupe_passage[k]))
                poteaux.append((p, cap, k))
    return mats, traits, manque


def carrefours():
    r, rng = Reseau(), np.random.default_rng(96)
    n = noeuds(r)
    points = O.releves()["feu_tricolore"] - ORIGINE
    membres = np.flatnonzero(n >= 0)
    q, qui = np.concatenate([r.p[i] for i in membres]), np.concatenate([np.full(len(r.p[i]), n[i]) for i in membres])
    proches = {int(k) for l in cKDTree(q).query_ball_point(points, LOIN) for k in np.unique(qui[l])}
    vrais = {k for k in proches if croisement(r, np.flatnonzero(n == k))}
    par, seuls = {}, []
    for f in points:
        d = np.where(np.isin(qui, list(vrais)), np.hypot(*(q - f).T), np.inf)
        k = int(d.argmin())
        (par.setdefault(int(qui[k]), []) if d[k] < LOIN else seuls).append(f)
    place = Place(r)
    table, groupes, lignes, reglees, mats, traits, fiche, zones, deja = [], [], [], [], [], [], [], [], set()
    for graine, f in par.items():
        dedans, milieu = zone(r, n, graine)
        if dedans & deja:                                              # deux points d'un même carrefour étendu
            next(x for x, z in zip(fiche, zones) if z & dedans)["points_osm"] += len(f)
            continue
        deja |= dedans
        zones.append(dedans)
        l, amorces = bras(r, dedans)
        passages = passages_du(r, dedans, l)
        cycle, vert, pieds, genes, phases = regler(r, l, passages)
        c = len(table)
        table.append((cycle, cycle * (c * .618034 % 1)))
        gb = {k: len(groupes) + k for k in range(len(l))}
        groupes += [(c, *vert[k], VOITURE) for k in range(len(l))]
        gp = {k: len(groupes) + i for i, k in enumerate(passages)}
        groupes += [(c, *pieds[k], PIETON) for k in passages]
        m, t, manque = planter(r, place, l, passages, gb, gp, pieds, rng)
        mats += m
        traits += t
        lignes += [(v, s, gb[k]) for k, b in enumerate(l) for v, s in b["lignes"].items()]
        lignes += [(v, AMORCE, gb[0]) for v in amorces]                # aucune voiture n'y naît : elle partirait au rouge
        reglees += [(k, gp[k]) for k in passages]
        fiche.append({"est_nord": np.round(milieu + ORIGINE, 1).tolist(), "points_osm": len(f), "bras": len(l), "phases": len(phases), "cycle_s": round(cycle, 1), "verts_s": [round(vert[k][1], 1) for k in range(len(l))],
                      "passages": {str(k): [round(pieds[k][0], 1), round(pieds[k][1], 1)] for k in passages}, "mats": len(m), "sans_place": manque})
    for f in seuls:
        mats.append((*(f + ORIGINE), 0., "feu_droit", -1))
    octets = ecrire(r, table, groupes, lignes, reglees, mats, place.sol)
    peints = peindre(traits, place.sol)
    b = {"source": "© contributeurs OpenStreetMap, ODbL, via Overture Maps", "points_osm": len(points), "carrefours": len(table), "points_sans_carrefour": len(seuls), "bras": sum(x["bras"] for x in fiche), "lignes_d_arret": len(lignes),
         "passages_regles": len(reglees), "mats": {m: sum(x[3] == m for x in mats) for m in MODELES}, "triangles_des_lignes": peints, "octets": octets, "detail": fiche}
    return b


def ecrire(r, table, groupes, lignes, reglees, mats, sol):
    """« TFEU », version, nombre d'éléments de vie.bin et d'arêtes de vie_trottoirs.bin (pour ne pas les mélanger avec d'autres), puis cinq tables précédées de leurs longueurs :
    carrefours (cycle, décalage), groupes (carrefour, début du vert, durée, genre), lignes d'arrêt (élément, abscisse, groupe), passages (arête, groupe), mâts (x, y, z, lacet, modèle, groupe).
    Mètres depuis ORIGINE, y vers le sud ; lacet en degrés, comme Unreal ; secondes."""
    z = sol(np.array([m[:2] for m in mats]))
    assert np.isfinite(z).all(), "mât hors du relief"
    m = [(x - ORIGINE[0], ORIGINE[1] - y, h - .02, -np.degrees(cap), MODELES.index(nom), g) for (x, y, cap, nom, g), h in zip(mats, z)]
    t = [np.array(table, "<f4").reshape(-1, 2), np.array(groupes, [("c", "<u4"), ("a", "<f4"), ("d", "<f4"), ("g", "<u4")]), np.array(sorted(lignes), [("e", "<u4"), ("s", "<f4"), ("g", "<u4")]),
         np.array(sorted(reglees), "<u4").reshape(-1, 2), np.array(m, [(c, "<f4") for c in "xyzl"] + [("m", "<u4"), ("g", "<i4")])]
    SORTIE.write_bytes(struct.pack("<4s8I", b"TFEU", 1, len(r.E), len(r.A), *map(len, t)) + b"".join(x.tobytes() for x in t))
    # Sans la vie, les mâts restent en place, éteints : la teinte de l'instance dit la lampe allumée, 0 pour aucune
    P = importlib.import_module("76_planter")
    q = np.zeros(len(m), P.T_INSTANCE)
    for i, (x, y, h, lacet, k, _) in enumerate(m):
        q[i] = (k, 100 * x, 100 * y, 100 * h, lacet, 1., 1., 0.)
    P.ecrire_instances("feux", [(f"Feux/SM_{n}", 0.) for n in MODELES], q)
    return SORTIE.stat().st_size


def peindre(traits, sol):
    tas = R.Tas("feux")
    for c, u, long_ in traits:
        n = np.array([-u[1], u[0]])
        p = c + u * np.linspace(0, long_, 3)[:, None]
        b = [p + n * .075, p - n * .075]
        R.ruban(tas, "Marquage", b, [sol(x) + R.SOULEVE for x in b], R.HAUT, np.linspace(0, long_, 3), (0, .15), (255, 255, 255, 255))
    return tas.ecrire()


# ---------------------------------------------------------------- modèles
NOIR, MAT = (.016, .017, .018), (.17, .175, .18)
# Une lampe se reconnaît à sa couleur : rouge 100, orange 110, vert 010 ; le bleu en plus pour les piétons. M_Feu (ue/feux.py) l'allume selon l'instance
ROUGE_C, ORANGE_C, VERT_C, PIETON_C = (1, 0, 0), (1, 1, 0), (0, 1, 0), (0, 0, 1)


def modeles():
    M = importlib.import_module("77_objets")
    M.SORTIE = PRODUITS / "modeles" / "feux"
    M.SORTIE.mkdir(parents=True, exist_ok=True)

    def pied(o, haut, r, r2=None):
        o.ajouter("Metal", MAT, *M.barre([(0, 0, 0), (0, haut, 0)], [r, r2 or r], 16))
        o.ajouter("Metal", MAT, *M.tour([(r + .09, 0), (r + .09, .02), (r + .03, .035), (r + .012, .24)], 20))
        o.ajouter("Metal", MAT, *M.tour([((r2 or r) + .004, haut), ((r2 or r) - .02, haut + .03)], 16))
        for a in np.arange(4) * np.pi / 2 + .785:                              # boulons du pied
            o.ajouter("Metal", M.ACIER, *M.tour([(.012, .02), (.012, .042)], 6, centre=((r + .065) * np.cos(a), 0, (r + .065) * np.sin(a))))
        o.ajouter("Metal", MAT, *M.boite((-r - .004, .62, 0), (.012, .30, .085), .003))                    # trappe

    def tete(o, y, z=0., x=.20, pas=.31, rayon=.102):
        """Trois lampes, du rouge au vert, chacune sous sa visière."""
        k = rayon / .102
        haut = 2 * pas + .36 * k
        o.ajouter("Sombre", NOIR, *M.boite((x - .02, y, z), (.16 * k, haut, .30 * k), .035 * k))
        for i, c in enumerate((ROUGE_C, ORANGE_C, VERT_C)):
            h = y + (1 - i) * pas
            o.ajouter("Sombre", NOIR, *M.tour([(.121 * k, x + .055 * k), (.121 * k, x + .068 * k), (.106 * k, x + .070 * k), (.104 * k, x + .055 * k)], 28, "x", (0, h, z)))
            o.ajouter("Lampe", c, *M.galet((x + .058 * k, h, z), (.022 * k, rayon, rayon), 2, 24))
            A = []
            for d in (0, .19 * k):
                b = np.linspace(-.25, np.pi + .25, 17)
                q = .118 * k - .05 * d
                A.append([(x + .05 * k + d * (.55 + .45 * np.sin(max(0, min(np.pi, j)))), h + (q + e) * np.sin(j), z + (q + e) * np.cos(j)) for e, s in ((0, 1), (-.006 * k, -1)) for j in b[::s]])
            o.ajouter("Sombre", NOIR, *M.anneaux(A), lisse=50)

    def attache(o, y, z=0., x=.07):
        o.ajouter("Metal", M.ACIER, *M.boite((x, y, z), (.14, .035, .05), .006))

    def bas(o, y=1.42):
        """Petit répétiteur à hauteur d'œil du conducteur arrêté."""
        o.ajouter("Sombre", NOIR, *M.boite((.105, y, 0), (.085, .335, .125), .02))
        for i, c in enumerate((ROUGE_C, ORANGE_C, VERT_C)):
            o.ajouter("Lampe", c, *M.galet((.150, y + (1 - i) * .10, 0), (.010, .033, .033), 2, 16))
            o.ajouter("Sombre", NOIR, *M.anneaux([[(.145 + d, y + (1 - i) * .10 + (.041 + e) * np.sin(j), (.041 + e) * np.cos(j)) for e, s in ((0, 1), (-.004, -1)) for j in np.linspace(0, np.pi, 11)[::s]] for d in (0, .045)]), lisse=50)

    def silhouette(o, couleur, x, y, marche):
        """Bonhomme allumé, 15 cm de haut, sur sa plaque de verre."""
        c = tuple(a + b for a, b in zip(couleur, PIETON_C))
        e = .0045
        membres = ([[(-.017, .115), (.017, .115), (.013, .055), (-.013, .055)], [(-.004, .060), (.014, .060), (.038, .004), (.024, .000)], [(-.014, .060), (.004, .060), (-.018, .000), (-.032, .004)],
                    [(.012, .113), (.018, .104), (.043, .070), (.034, .066)], [(-.012, .113), (-.018, .104), (-.041, .076), (-.034, .070)]] if marche else
                   [[(-.022, .115), (.022, .115), (.018, .055), (-.018, .055)], [(.002, .058), (.018, .058), (.016, .000), (.004, .000)], [(-.018, .058), (-.002, .058), (-.004, .000), (-.016, .000)],
                    [(.022, .114), (.029, .108), (.030, .058), (.022, .058)], [(-.022, .114), (-.029, .108), (-.030, .058), (-.022, .058)]])
        for p in membres:
            o.ajouter("Lampe", c, *M.prisme([(u, y + v) for u, v in p], x, x + e, "x"))
        o.ajouter("Lampe", c, *M.tour([(.0145, x), (.0145, x + e)], 18, "x", (0, y + .134, .002 if marche else 0)))

    def boitier(o, y, x=.135):
        """Feu des piétons, rouge en haut, vert en bas."""
        o.ajouter("Sombre", NOIR, *M.boite((x, y, 0), (.13, .47, .235), .02))
        for h, c, marche in ((y + .108, ROUGE_C, False), (y - .108, VERT_C, True)):
            o.ajouter("Verre", (.018, .019, .020), *M.boite((x + .0655, h, 0), (.008, .186, .186), .002))
            silhouette(o, c, x + .070, h - .075, marche)
            o.ajouter("Sombre", NOIR, *M.boite((x + .10, h + .101, 0), (.085, .006, .215), .002))
            for s in (-1, 1):
                o.ajouter("Sombre", NOIR, *M.boite((x + .092, h + .02, s * .105), (.068, .165, .005), .002))
        for h in (y - .16, y + .16):
            attache(o, h, x=.05)

    def appel(o, y=1.06):
        """Bouton d'appel, face au trottoir."""
        o.ajouter("Sombre", (.50, .30, .015), *M.boite((-.085, y, 0), (.06, .17, .09), .012))
        o.ajouter("Metal", M.ALU, *M.tour([(.020, -.115), (.017, -.122)], 16, "x", (0, y - .03, 0)))

    def feu_droit(o):
        pied(o, 3.62, .052)
        tete(o, 3.05)
        attache(o, 2.70), attache(o, 3.40)
        bas(o)

    def feu_potence(o):
        pied(o, 5.62, .082, .064)
        o.ajouter("Metal", MAT, *M.barre([(0, 5.50, 0), (0, 5.62, .55), (0, 5.88, 2.6), (0, 6.02, 4.42)], [.052, .048, .043, .038], 14))
        o.ajouter("Metal", MAT, *M.tour([(.078, 5.41), (.078, 5.60)], 16))
        tete(o, 5.86, 4.32, .17)
        attache(o, 5.98, 4.32)
        tete(o, 3.05, x=.225)
        attache(o, 2.70, x=.09), attache(o, 3.40, x=.09)
        bas(o)

    def feu_poteau_pieton(o):
        pied(o, 2.62, .045)
        boitier(o, 2.30)
        appel(o)

    def feu_boitier_pieton(o):
        boitier(o, 2.24, .155)
        for h in (2.08, 2.40):
            o.ajouter("Metal", M.ACIER, *M.tour([(.088, h - .018), (.088, h + .018), (.060, h + .018), (.060, h - .018)], 18, ferme=True))
        appel(o)

    fiches = []
    for f in (feu_droit, feu_potence, feu_poteau_pieton, feu_boitier_pieton):
        o = M.Objet()
        f(o)
        fiches.append(M.finir(o, f.__name__, {"famille": "rue", "vise_m": (None, None, None), "teintes": [], "licence": M.LICENCE}))
    (M.SORTIE / "feux.json").write_text(json.dumps({"objets": fiches}, indent=1, ensure_ascii=False), encoding="utf-8")
    return {f["nom"]: {"triangles": f["triangles"], "dimensions_m": f["dimensions_m"], "defauts": [x for x in M.fautes_de(f) if "boitier" not in f["nom"] or not x.startswith("base")]} for f in fiches}


# ---------------------------------------------------------------- contrôle
def controler():
    """Relit vie_feux.bin et refait les croisements depuis les trajectoires, sans se fier aux phases calculées."""
    r = Reseau()
    d = SORTIE.read_bytes()
    ne, na = struct.unpack_from("<2I", d, 8)
    assert (ne, na) == (len(r.E), len(r.A)), "vie_feux.bin vient d'un autre vie.bin : relancer carrefours"
    car, gr, li, pa, _ = tables(SORTIE, 9, [("<f4", 2), (np.dtype([("c", "<u4"), ("a", "<f4"), ("d", "<f4"), ("g", "<u4")]), 1), (np.dtype([("e", "<u4"), ("s", "<f4"), ("g", "<u4")]), 1), ("<u4", 2), (np.dtype([("x", "<f4", 4), ("m", "<u4"), ("g", "<i4")]), 1)])
    n = noeuds(r)
    ligne = {int(x["e"]): int(x["g"]) for x in li if x["s"] > AMORCE + .1}
    amorces = {int(x["e"]) for x in li} - set(ligne)
    flux = {}
    for v, g in ligne.items():                                      # d'une ligne d'arrêt jusqu'à la première voie assez longue pour sortir du carrefour
        vus, pile = flux.setdefault(g, set()), [v]
        while pile:
            for k in r.suites[pile.pop()]:
                if k not in vus and k not in ligne:
                    vus.add(int(k))
                    if r.E["raccord"][k] or r.E["long"][k] < COURTE:
                        pile.append(int(k))
    lignes = {i: shapely.LineString(p) for i, p in enumerate(r.p) if any(i in f for f in flux.values())}
    couples = 0
    faute_voitures = faute_pietons = sans_ligne = 0
    for a, b in combinations(flux, 2):
        if gr["c"][a] != gr["c"][b]:
            continue
        gene = any(int(c["autre"]) in flux[b] or i in flux[b] for i in flux[a] if r.E["raccord"][i] for c in r.conflits(i))
        if gene:
            couples += 1
            t = np.arange(0, car[gr["c"][a], 0], .1)
            roule = [((t - gr["a"][g]) % car[gr["c"][g], 0]) < gr["d"][g] + ORANGE_S + ROUGE_S - .05 for g in (a, b)]
            faute_voitures += int((roule[0] & roule[1]).any())
    for k, g in pa:
        t = np.arange(0, car[gr["c"][g], 0], .1)
        trait, long_ = shapely.LineString(r.traversees[int(k)]), float(r.A["long"][k])
        marche = ((t - gr["a"][g]) % car[gr["c"][g], 0]) < gr["d"][g] + long_ / MARCHE
        for h, f in flux.items():
            if gr["c"][h] == gr["c"][g] and any(lignes[i].intersects(trait) for i in f):
                roule = ((t - gr["a"][h]) % car[gr["c"][h], 0]) < gr["d"][h] + ORANGE_S + ROUGE_S - .05
                faute_pietons += int((roule & marche).any())
    # Toute voie qui entre dans un carrefour à feux a sa ligne
    for f in flux.values():
        for i in f:
            if r.E["raccord"][i]:
                o = int(r.origine[i])
                sans_ligne += int(o not in ligne and o not in amorces and not any(o in q for q in flux.values()))
    avant_ = sum(int(shapely.LineString(r.p[v]).project(shapely.intersection(shapely.LineString(r.p[v]), shapely.LineString(r.traversees[int(k)])).centroid) < s)
                 for v, s in zip(li["e"], li["s"]) for k in pa[:, 0] if shapely.LineString(r.p[v]).intersects(shapely.LineString(r.traversees[int(k)])) and r.E["long"][v] - s < 20)
    stops = np.concatenate([p[np.isin(m, ("panneau_stop", "signal_cedez"))] for m, p in map(instances, ("mobilier", "rue")) if len(m)])
    au_feu = sum(bool(len(stops)) and float(np.hypot(*(stops - ORIGINE - r.lieu(int(e), float(s))[0]).T).min()) < 9 for e, s in zip(li["e"], li["s"]))
    return {"couples_en_conflit": couples, "couples_en_conflit_au_vert_ensemble": faute_voitures, "voitures_et_pietons_au_vert_ensemble": faute_pietons, "voies_sans_ligne_d_arret": sans_ligne, "lignes_apres_le_passage": avant_,
            "lignes_avec_un_stop_a_moins_de_9_m": au_feu, "cycle_s": [round(float(car[:, 0].min()), 1), round(float(car[:, 0].max()), 1)]}


if __name__ == "__main__":
    etapes = {"carrefours": carrefours, "modeles": modeles, "controler": controler}
    f = RAPPORTS / "feux.json"
    bilan = json.loads(f.read_text(encoding="utf-8")) if f.exists() else {}
    for e in sys.argv[1:] or list(etapes):
        bilan[e] = etapes[e]()
        print(e, json.dumps(bilan[e], ensure_ascii=False), flush=True)
        f.write_text(json.dumps(bilan, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
