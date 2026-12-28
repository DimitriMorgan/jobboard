"""Pose des bateaux, de l'équipement des quais et des pontons, des massifs des parcs et des objets des cours. Modèles : 94_jardin.py.

Mesuré, au laser de 2015 : la place, la taille et le cap des bateaux, les pontons secondaires de la marina et le ponton en arc que la BD carto n'a pas.
Déduit : tout le reste. Chaque objet est posé là où il tient sans toucher un mur, une clôture, un arbre, une voiture, une chaussée ni une ligne de marche ;
les fréquences des cours sont inventées, car les vues de rue ne montrent que des murs et des haies.
`bateaux` revoit les 34 places de 43_port.py : une couronne d'arbre au-dessus de l'eau et un ponton y passaient pour des bateaux.
Sorties : produits/gltf/habillage/SM_jardin{sol,osm,ponton,fil}_*.glb et leurs .json, Donnees/instances_jardin{,_osm}.bin, docs/rapports/jardin.json
Usage : python scripts/94b_jardin_poser.py [--marina]        après 78, 79, 83, 87, 88, 91, 92b et 94a ; 4 à 6 minutes
  --marina : pose en plus des bateaux dans les places de la marina, dans Donnees/instances_jardin_marina.bin. Places mesurées, remplissage vu sur les
             vues de rue de 2019, mais aucun de ces bateaux n'est relevé. tout.py la demande : la marina de 2019 était presque pleine.
"""
import importlib
import json
import struct
import sys

import geopandas as gpd
import numpy as np
import rasterio.features
import shapely
from scipy import ndimage as ndi
from scipy.spatial import cKDTree

import maillage
from commun import CARRE, CARRE_X0, CARRE_Y0, CRS_TRAVAIL, ORIGINE, PRODUITS, RAPPORTS, TRAVAIL

S, P, R, T, O = (importlib.import_module(n) for n in ("36_sol", "76_planter", "78_rues", "91_trottoirs", "77_objets"))
COIN = np.array([CARRE_X0, CARRE_Y0], "f8")
MARINA = shapely.box(1545, 1780, 1802, 1968)            # local : le quai courbe et ses deux pontons
MASSIF_SOL, BASALTE, BOIS, PLANCHE_NEUVE, CORDAGE, ACIER = (58, 42, 28), (52, 50, 48), (96, 86, 72), (134, 106, 74), (112, 104, 84), (112, 114, 114)
EFFACE = {"voilier": 0., "voilier_croisiere": 0., "catamaran": 0., "yacht": 0., "vedette": 0., "chaland": 0., "poti_marara": 2500., "barque": 2500., "auti": 1400., "croton": 1400.,
          "bougainvillier": 1800., "tiare": 1200., "haie_rouge": 1400., "haie_rose": 1400., "bitte": 700., "bitte_marina": 700., "defense_pneu": 700., "etendoir": 700., "vaa": 1500.,
          "jeux_enfants": 1000., "reservoir_eau": 1500.}            # m ; les autres : 350
PLAISANCE = {"voilier", "voilier_croisiere", "catamaran", "yacht", "vedette"}
DOSSIER = {"auti": "Arbres", "croton": "Arbres", "bougainvillier": "Arbres", "tiare": "Arbres", "haie_rouge": "Arbres", "haie_rose": "Arbres"}
COURS = {"etendoir": .34, "table_jardin": .20, "parpaings": .05, "reservoir_eau": .05, "jouets": .08, "brouette": .07, "barbecue": .10, "pots": .28,
         "auti": .30, "croton": .26, "tiare": .22, "bougainvillier": .13, "haie_rouge": .16}              # part des maisons qui en ont : inventée
EMPRISE = {"etendoir": (2.8, .85), "table_jardin": (1.35, 1.35), "parpaings": (1.5, .95), "reservoir_eau": (.8, .8), "jouets": (.85, .85), "brouette": (1.05, .45), "barbecue": (.65, .45), "pots": (.35, .35)}


def cap_de(v):
    return np.arctan2(v[..., 1], v[..., 0])


def vers(cap):
    return np.stack([np.cos(cap), np.sin(cap)], -1)


def gauche(v):
    return np.stack([-v[..., 1], v[..., 0]], -1)


def case(p):
    return T.case(np.asarray(p, "f8"))


class Dessus:
    """Altitude de la surface visible la plus haute : terrain, dalle de quai ou ponton (tuiles de 78_rues.py)."""
    PAS = 4.

    def __init__(self, sol, zone, genre="murs"):
        self.sol, t = sol, []
        g = PRODUITS / "gltf"
        for x in json.loads((g / f"habillage_{genre}.json").read_text(encoding="utf-8"))["tuiles"]:
            if not zone.intersects(shapely.box(x["est"] - 290, x["nord"] - 290, x["est"] + 290, x["nord"] + 290)):
                continue
            a = maillage.lire_glb(g / x["fichier"]) + np.array([x["est"], x["nord"], 0.])
            n = np.cross(a[:, 1] - a[:, 0], a[:, 2] - a[:, 0])
            a = a[n[:, 2] > .95 * np.linalg.norm(n, axis=1)]
            t.append(a[shapely.contains_xy(zone, *a[:, :, :2].mean(1).T)])
        self.ranger(np.concatenate(t))

    def ranger(self, t):
        self.t = t
        self.n = int(CARRE // self.PAS) + 1
        c = lambda a: np.clip((a - COIN) // self.PAS, 0, self.n - 1).astype(np.int64)
        self.rangees = maillage._ranger(c(self.t[:, :, :2].min(1)), c(self.t[:, :, :2].max(1)), self.n, self.n)

    def ajouter(self, forme, z):
        """Une plate-forme que 78_rues.py ne connaît pas."""
        t = shapely.get_coordinates(shapely.get_parts(shapely.constrained_delaunay_triangles(forme))).reshape(-1, 4, 2)[:, :3]
        self.ranger(np.concatenate([self.t, np.concatenate([t, np.full((*t.shape[:2], 1), z)], -1)]))

    def __call__(self, p):
        p = np.asarray(p, "f8")
        return np.fmax(self.sol(p), maillage._altitudes_rangees(p, self.t, *self.rangees, CARRE_X0, CARRE_Y0, self.PAS, self.n, self.n))


class Pose:
    """Table des objets posés, un fichier par source."""
    def __init__(self, rng):
        self.rng, self.t, self.pris = rng, [], []

    def __call__(self, nom, p, cap, z, large=1., haut=1., teinte=None, pente=(0., 0.), fichier="jardin", rayon=.4, groupe=""):
        teinte = self.rng.uniform(0, .999) if teinte is None else teinte
        if nom in PLAISANCE:
            teinte *= .57                                                # palette de ue/habillage.py : quatre blancs et un bleu nuit, sans les couleurs vives des barques
        self.t.append((fichier, nom, float(p[0]), float(p[1]), float(z), float(cap), float(large), float(haut), float(teinte), *map(float, pente), groupe, rayon))

    def places(self, rayon=False):
        a = np.array([x[2:4] for x in self.t]).reshape(-1, 2)
        return (a, np.array([x[-1] for x in self.t])) if rayon else a

    def ecrire(self):
        for f in sorted({x[0] for x in self.t} | {"jardin", "jardin_osm"}):
            l = [x for x in self.t if x[0] == f]
            noms = sorted({x[1] for x in l})
            q = np.zeros(len(l), P.T_INSTANCE)
            a = np.array([x[2:11] for x in l]).reshape(-1, 9)
            assert np.isfinite(a).all(), "objet hors du relief"
            q["modele"] = [noms.index(x[1]) for x in l]
            q["x"], q["y"], q["z"], q["lacet"] = 100 * (a[:, 0] - ORIGINE[0]), 100 * (ORIGINE[1] - a[:, 1]), 100 * a[:, 2], -np.degrees(a[:, 3])
            q["large"], q["haut"], q["teinte"] = a[:, 4:7].T
            P.ecrire_instances(f, [(f"{DOSSIER.get(n, 'Objets')}/SM_{n}", EFFACE.get(n, 350.)) for n in noms], q, a[:, 7:9])


# ---------------------------------------------------------------- géométrie placée
def en_tas(tas, matiere, PI, ou, couleur, lisse=60, v=1.4):
    """Volume de 77_objets.py (Y vers le haut) posé en (est, nord, altitude)."""
    p, n, i = O.lisser(*PI, lisse)
    q = np.c_[p[:, 0], -p[:, 2], p[:, 1]] + np.asarray(ou, "f8")
    tas.ajouter(matiere, q, i, np.c_[n[:, 0], -n[:, 2], n[:, 1]], np.c_[p[:, 0] + p[:, 2], p[:, 1] * .4 + v], (*couleur, 255))


def tube(tas, points, r, couleur, cotes=6):
    """Câble ou cordage le long de points (est, nord, altitude)."""
    p = np.asarray(points, "f8")
    o = np.array([*p[0, :2], 0.])
    q = p - o
    en_tas(tas, "Muret", O.barre(np.c_[q[:, 0], q[:, 2], -q[:, 1]], r, cotes), o, couleur, 80)


def pendu(a, b, fleche, n=13):
    u = np.linspace(0, 1, n)[:, None]
    return a + (b - a) * u - np.array([0, 0, 1.]) * fleche * 4 * u * (1 - u)


def planches(tas, f, haut, rng, lisse=.17, pas=.145):
    """Platelage : des planches en travers, d'un bord à l'autre, chacune à sa teinte. Neuves, noircies, soulevées ou absentes par endroits : déduit."""
    f = shapely.remove_repeated_points(f, .05)
    mur, fait, r = shapely.boundary(f), np.zeros((0, 2)), []
    for a in (f.exterior, *f.interiors):
        c = shapely.get_coordinates(shapely.simplify(a, .02))
        d = np.diff(c, axis=0)
        L = np.hypot(*d.T)
        d /= L[:, None]
        coude = np.flatnonzero((d * np.roll(d, 1, 0)).sum(1) < .85)
        k = np.roll(np.arange(len(d)), -(coude[0] if len(coude) else 0))
        for bout in np.split(k, np.flatnonzero(np.isin(k, coude))[1:]):
            q = np.concatenate([c[bout], c[bout[-1]:bout[-1] + 1] + d[bout[-1]] * L[bout[-1]]])
            s = np.r_[0, np.cumsum(np.hypot(*np.diff(q, axis=0).T))]
            if s[-1] < 1.2:
                continue
            u = np.arange(pas * .7, s[-1] - .05, pas)
            p = np.c_[np.interp(u, s, q[:, 0]), np.interp(u, s, q[:, 1])]
            t = d[bout][np.clip(np.searchsorted(s, u) - 1, 0, len(bout) - 1)]
            t = np.c_[ndi.uniform_filter1d(t[:, 0], 9, mode="nearest"), ndi.uniform_filter1d(t[:, 1], 9, mode="nearest")]
            t /= np.hypot(*t.T)[:, None]
            n = gauche(t)
            if not f.contains(shapely.Point(p[len(p) // 2] + .05 * n[len(p) // 2])):
                n = -n
            touche = shapely.intersection(shapely.linestrings(np.stack([p + .1 * n, p + 9 * n], 1)), mur)
            w = np.where(shapely.is_empty(touche), 99., shapely.distance(touche, shapely.points(p)))
            bon = (w > .6) & (w < 7.8) & ((w < 5) | (w < 1.8 * s[-1]))              # pas dans le sens de la longueur
            m = p + n * w[:, None] / 2
            if len(fait):
                bon &= cKDTree(fait).query(m)[0] > pas * .62
            bon &= rng.random(len(p)) > .006
            r.append(np.c_[p, n, t, w][bon])
            fait = np.concatenate([fait, m[bon]])
    if not r:
        return 0
    r = np.concatenate(r)
    bouts = np.maximum(np.ceil((r[:, 6] - 2 * lisse) / 3.4), 1).astype(int)
    k = np.repeat(np.arange(len(r)), bouts)
    rang = np.concatenate([np.arange(b) for b in bouts])
    p, n, t, w, b = r[k, :2], r[k, 2:4], r[k, 4:6], r[k, 6] - 2 * lisse, bouts[k]
    joint = np.where((k % 2 == 0) & (b > 1), .08, -.08)                             # joints en quinconce
    a0 = lisse + w * np.where(rang == 0, 0, (rang + joint) / b) + .004
    a1 = lisse + w * np.where(rang == b - 1, 1, (rang + 1 + joint) / b) - .004
    N = len(p)
    z = haut + .027 + rng.normal(0, .0016, (N, 4)) + (rng.random((N, 4)) < .012) * rng.uniform(.006, .018, (N, 4))
    l = np.array([-1, 1, 1, -1]) * .066
    A = np.stack([a0, a0, a1, a1], 1)
    xy = p[:, None] + n[:, None] * A[..., None] + t[:, None] * l[None, :, None]
    dessus = np.concatenate([xy, z[..., None]], -1)
    dessous = np.concatenate([xy, np.full((N, 4, 1), haut - .004)], -1)
    teinte = np.array(BOIS) * rng.uniform(.72, 1.14, (N, 1)) * [1, 1, 1]
    neuf, noir = rng.random(N) < .05, rng.random(N) < .05
    teinte[neuf], teinte[noir] = np.array(PLANCHE_NEUVE) * rng.uniform(.85, 1.1, (neuf.sum(), 1)), np.array(BOIS) * .5
    coul = np.c_[teinte, np.full(N, 255)]
    # Le grain de la matière est étiré dans le sens de la planche
    g = rng.uniform(0, 5, (N, 1))
    uv = np.stack([l[None] * 6 + g, 1.2 + g + A * .16], -1)
    faces = [(dessus, np.tile([0., 0, 1], (N, 1)), uv)]
    for i, j, s in ((0, 3, -1), (2, 1, 1)):
        faces.append((np.stack([dessus[:, i], dessus[:, j], dessous[:, j], dessous[:, i]], 1), np.c_[t * s, np.zeros(N)], np.stack([uv[:, i], uv[:, j], uv[:, j], uv[:, i]], 1)))
    milieu = p + n * r[k, 6:7] / 2
    tuile = np.floor((milieu - COIN) / R.TUILE).astype(int) @ [1000, 1]
    for q in np.unique(tuile):
        m = tuile == q
        for X, nor, w_ in faces:
            v = X[m].reshape(-1, 3)
            i = 4 * np.arange(m.sum())[:, None, None] + np.array([[0, 1, 2], [0, 2, 3]])
            i = i.reshape(-1, 3)
            e = np.cross(v[i[0, 1]] - v[i[0, 0]], v[i[0, 2]] - v[i[0, 0]])
            i = i if e @ nor[m][0] > 0 else i[:, ::-1]
            tas.ajouter("Muret", v, i, np.repeat(nor[m], 4, 0), w_[m].reshape(-1, 2), np.repeat(coul[m], 4, 0).round())
    return N


# ---------------------------------------------------------------- ce que le laser voit sur l'eau
def rectangle(e, n, cap, L, l):
    d = vers(cap) * L / 2
    g = gauche(vers(cap)) * l / 2
    return shapely.Polygon([(e, n) + d + g, (e, n) - d + g, (e, n) - d - g, (e, n) + d - g])


def bateaux(pose, z, h, pontons, bati):
    """Les 34 places de 43_port.py, revues sur le laser. Un ponton est plat et déjà dans la BD carto. Un arbre qui surplombe l'eau est haut, et son feuillage continue
    à terre. Un bateau est entouré d'eau, ou bas contre un quai. Le reste garde sa place, son cap et sa taille."""
    b = np.load(S.SORTIE / "mobilier.npz")["bateaux"]
    dim = {o["nom"]: o["dimensions_m"] for f in ("objets/objets.json", "jardin/jardin.json") for o in json.loads((PRODUITS / "modeles" / f).read_text(encoding="utf-8"))["objets"] if "dimensions_m" in o}
    dessus, eau, gardes, ecartes = z + h, z < .2, [], []
    haut = (h > 2.) & ~bati
    for e, n, c, L, l, zmax, zmed in b:
        r = rectangle(e, n, c, L, l)
        i, j = case((e, n))
        m = int(L + 14)
        s = np.s_[max(i - m, 0):i + m, max(j - m, 0):j + m]
        Y, X = np.mgrid[s[0], s[1]]
        xy = np.stack([CARRE_X0 + (X + .5) * S.PAS, CARRE_Y0 + CARRE - (Y + .5) * S.PAS], -1)
        dans, autour = shapely.contains_xy(r, *xy.reshape(-1, 2).T).reshape(X.shape), shapely.contains_xy(r.buffer(2.5), *xy.reshape(-1, 2).T).reshape(X.shape)
        plein = dessus[s] > .25
        # Feuillage d'un seul tenant : la part des mailles hautes du voisinage qui touchent celles du rectangle et sont à terre
        lab, _ = ndi.label(haut[s])
        meme = np.isin(lab, np.setdiff1d(np.unique(lab[dans]), 0))
        a_terre = int((meme & ~eau[s]).sum())
        couronne = autour & ~dans
        libre = float((~plein)[couronne].mean())
        part = r.intersection(pontons).area / r.area
        fiche = {"est": round(e - CARRE_X0, 1), "nord": round(n - CARRE_Y0, 1), "longueur_m": round(L, 1), "largeur_m": round(l, 1), "haut_max_m": round(zmax, 1), "haut_median_m": round(zmed, 1)}
        cause = "ponton de la BD carto" if part > .3 else "feuillage qui continue à terre" if zmed > 1.6 and a_terre > 30 else "passerelle haute, attachée au quai" if zmed > 2. and libre < .85 and L / l > 3 else None
        if cause:
            ecartes.append(fiche | {"cause": cause})
            continue
        # Le nuage laser d'un bateau déborde : ses extrémités sont relues entre les centiles 3 et 97 des mailles pleines
        q = xy[dans & plein & eau[s]]
        d = vers(c)
        if len(q) > 12:
            u, v = (q - (e, n)) @ d, (q - (e, n)) @ gauche(d)
            (u0, u1), (v0, v1) = np.percentile(u, (3, 97)), np.percentile(v, (3, 97))
            e, n = np.array([e, n]) + d * (u0 + u1) / 2 + gauche(d) * (v0 + v1) / 2
            L, l = u1 - u0 + .5, v1 - v0 + .5
        nom = "barque" if L < 5.6 else "poti_marara" if L < 7.6 else "vedette" if L < 10.5 else "chaland" if zmed < 1. else "yacht"
        k = L / dim[nom][0]
        # L'avant : le bout le plus étroit
        if len(q) > 40:
            etroit = [np.ptp(v[u > u1 - .22 * L]), np.ptp(v[u < u0 + .22 * L])]
            c = c + np.pi * (etroit[0] > etroit[1])
        elif pose.rng.random() < .5:
            c += np.pi
        pose(nom, (e, n), c, 0., k, k, rayon=L / 2, groupe="bateaux")
        gardes.append(fiche | {"modele": nom, "echelle": round(k, 2)})
        pose.pris.append(rectangle(e, n, c, L, l))
    return gardes, ecartes


def pontons_du_laser(z, h, pontons, bati):
    """Pontons que la BD carto n'a pas : les catways de la marina et l'arc devant l'esplanade. Contour et hauteur : laser de 2015."""
    connu = S.dessiner(list(shapely.buffer(shapely.get_parts(pontons), .7)), partout=True) > 0
    dessus = z + h
    m = ndi.binary_erosion(z < -.5, iterations=2) & (dessus > .15) & (dessus < 3.2) & ~connu & ~bati
    lab, _ = ndi.label(m, np.ones((3, 3)))
    catways, arc = [], []
    for k, s in enumerate(ndi.find_objects(lab), 1):
        i, j = np.nonzero(lab[s] == k)
        if len(i) < 40:
            continue
        p = np.c_[CARRE_X0 + (j + s[1].start + .5) * S.PAS, CARRE_Y0 + CARRE - (i + s[0].start + .5) * S.PAS]
        c = p.mean(0)
        zc = float(np.median(dessus[s][i, j]))
        if MARINA.contains(shapely.Point(c - COIN)):
            v = np.linalg.eigh(np.cov((p - c).T))[1][:, 1]
            u = (p - c) @ v
            L, w = np.ptp(u) + .5, len(p) * S.PAS ** 2 / (np.ptp(u) + .5)
            if 8 < L < 18 and w < 2.4 and pontons.distance(shapely.Point(c)) < L:
                c = c + v * (u.max() + u.min()) / 2
                if pontons.distance(shapely.Point(c + v * L / 2)) < pontons.distance(shapely.Point(c - v * L / 2)):
                    v = -v                              # v : du ponton vers le large
                catways.append((*c, *v, L, max(w - .5, 1.), zc))
        elif np.hypot(*(c - COIN - (1437, 1828))) < 12 and len(i) > 1500:
            # Un cercle calé sur les mailles (les bords s'en écartent partout de la même largeur), et la passerelle qui le relie au quai
            corps = np.ones(len(p), bool)
            for _ in range(12):
                x = np.linalg.lstsq(np.c_[2 * (p[corps] - c), np.ones(corps.sum())], ((p[corps] - c) ** 2).sum(1), rcond=None)[0]
                centre_, rayon = c + x[:2], np.sqrt(x[2] + x[:2] @ x[:2])
                ecart = np.hypot(*(p - centre_).T) - rayon
                corps = np.abs(ecart) < 2.2
            a = np.unwrap(cap_de(p[corps] - centre_))
            a = np.linspace(*np.percentile(a, (.2, 99.8)), 120)
            w = corps.sum() * S.PAS ** 2 / (rayon * np.ptp(a))
            arc.append((shapely.Polygon(np.concatenate([centre_ + (rayon + w / 2) * vers(a), centre_ + (rayon - w / 2) * vers(a[::-1])])), zc))
            b = p[ecart < -w / 2 - .7]
            b = b[np.hypot(*(b - np.median(b, 0)).T) < 9]
            v = np.linalg.eigh(np.cov((b - b.mean(0)).T))[1][:, 1]
            v = v if v @ (centre_ - b.mean(0)) > 0 else -v
            u = (b - b.mean(0)) @ v
            l, bout, tete = len(b) * S.PAS ** 2 / (np.ptp(u) + .5), b.mean(0) + v * (u.max() + .25), b.mean(0) + v * (u.min() - 1.6)
            tete = tete + v * max(np.hypot(*(tete - centre_)) - (rayon - w / 2 + .17), 0)
            m2 = (tete + bout) / 2
            # Le bloc de béton que 80_monuments.py pose au bout, d'après le même laser, arrête la passerelle
            blocs = shapely.union_all([rectangle(e, n, sens, L_ + .3, l_ + .3) for e, n, sens, L_, l_, *_ in importlib.import_module("43_port").lire()["ouvrages"]])
            f = rectangle(*m2, cap_de(v), np.hypot(*(bout - tete)), l).difference(blocs)
            arc.append((max(shapely.get_parts(f), key=lambda f: f.area), zc))
            print(f"ponton en arc : rayon {rayon:.1f} m, largeur {w:.2f} m, passerelle {np.hypot(*(bout - tete)):.1f} x {l:.2f} m", flush=True)
    return catways, arc


def places_de_marina(pose, catways, pontons, dim):
    """Deux bateaux par catway, un de chaque côté, là où ils tiennent. Occupation à l'œil sur les vues de rue de 2019 : le ponton du large presque plein, l'autre à moitié."""
    rng, occupe = np.random.default_rng(9421), [pontons.buffer(-.05), *(rectangle(c[0], c[1], np.arctan2(c[3], c[2]), c[4], c[5]) for c in catways), *pose.pris]
    n = 0
    for x, y, vx, vy, L, w, _ in catways:
        v = np.array([vx, vy])
        large = (np.array([x, y]) - COIN)[1] > 1840 + .35 * max((x - CARRE_X0) - 1640, 0) or x - CARRE_X0 < 1580 and y - CARRE_Y0 > 1845
        for s in (1, -1):
            if rng.random() > (.92 if large else .55):
                continue
            for nom in rng.permutation(["voilier", "voilier_croisiere", "voilier", "voilier_croisiere", "catamaran", "yacht", "vedette"]):
                k = np.clip((L + rng.uniform(-1.5, 2.2)) / dim[nom][0], .72, 1.12)
                D, B = dim[nom][0] * k, dim[nom][2] * k
                c = np.array([x, y]) + v * (D - L + .9) / 2 + gauche(v) * s * (w / 2 + .45 + B / 2)
                f = rectangle(*c, np.arctan2(vy, vx), D, B)
                if min(shapely.distance(f, o) for o in occupe[1:]) > .28 and f.distance(occupe[0]) > .35:
                    occupe.append(f)
                    pose(nom, c, np.arctan2(vy, vx) + np.pi * (rng.random() < .35), 0., k, k, teinte=rng.uniform(0, .999), fichier="jardin_marina", rayon=D / 2, groupe="marina_option")
                    n += 1
                    break
    return n


# ---------------------------------------------------------------- quais et pontons
def bords_de_quai(z, quais):
    """Suites de points tous les mètres au nez des quais, l'eau devant : point et direction de l'eau."""
    r = []
    for g in shapely.get_parts(quais):
        for a in (g.exterior, *g.interiors):
            if a.length < 8:
                continue
            p = shapely.get_coordinates(shapely.line_interpolate_point(a, np.arange(int(a.length))))
            t = np.roll(p, -1, 0) - np.roll(p, 1, 0)
            n = gauche(t / np.maximum(np.hypot(*t.T), 1e-9)[:, None])
            n[shapely.contains_xy(g, *(p + n * .1).T)] *= -1
            eau = np.max([z[case(p + n * d)] for d in (1., 2., 3.)], 0) < -.5
            depart = int((~eau).argmax())
            p, n, eau = (np.roll(v, -depart, 0) for v in (p, n, eau))
            lab, k = ndi.label(eau)
            r += [(p[lab == i], n[lab == i]) for i in range(1, k + 1) if (lab == i).sum() >= 8]
    return r


def equiper_quais(pose, tas_fil, dessus, z, quais, pontons, gene, bati_union, zones):
    rng = pose.rng
    n_fil = 0
    peche = zones["peche"]
    for p, n in bords_de_quai(z, quais):
        n = np.c_[ndi.gaussian_filter1d(n[:, 0], 2, mode="nearest"), ndi.gaussian_filter1d(n[:, 1], 2, mode="nearest")]
        n /= np.hypot(*n.T)[:, None]
        milieu = p[len(p) // 2] - COIN
        marina = MARINA.buffer(4).contains(shapely.Point(milieu)) and milieu[1] < 1955
        port = zones["industrie"].distance(shapely.Point(p[len(p) // 2])) < 12 and not marina
        if not (marina or port):
            continue
        nez = dessus(p - n * .06)
        couronnement, dalle = dessus(p - n * .30), dessus(p - n * 1.0)
        fond = np.min([z[case(p + n * d)] for d in (1.5, 2.5)], 0)
        rampe = shapely.distance(pontons, shapely.points(p))
        loin = shapely.distance(bati_union, shapely.points(p - n * .6)) > 1.
        franc = loin & (couronnement > dalle + .05) & (couronnement > .7) & (np.abs(couronnement - nez) < .05) & (np.abs(np.gradient(couronnement)) < .06)
        voisins = cKDTree(pose.places()) if pose.t else None
        neuf = np.ones(len(p), bool) if voisins is None else voisins.query(p)[0] > 6
        attaches = []
        for k in range(int(rng.integers(3, 9)), len(p) - 2, 17 if marina else 20):
            k = min(max(k + int(rng.integers(-1, 2)), 1), len(p) - 2)
            if franc[k] and neuf[k]:
                e = .88 if marina else .84
                pose("bitte_marina" if marina else "bitte", p[k] - n[k] * .33, cap_de(n[k]) + rng.normal(0, .5), couronnement[k], e, e, rayon=.3, groupe="quais")
                attaches.append(k)
        attaches = np.array(attaches or [-99])
        echelles = []
        for k in range(int(rng.integers(8, 20)), len(p) - 3, 46):
            if franc[k] and fond[k] < -1.2 and np.abs(attaches - k).min() > 1 and rampe[k] > 1.5:
                pose("echelle_quai", p[k], cap_de(n[k]), couronnement[k], rayon=.5, groupe="quais")
                echelles.append(k)
        if port:
            for k in range(3, len(p) - 3, 4):
                k = k + int(rng.integers(-1, 2))
                if franc[k] and couronnement[k] > 1.25 and fond[k] < -1.2 and rampe[k] > .8 and rng.random() < .8 and np.abs(np.array(echelles or [-99]) - k).min() > 1:
                    pose("defense_pneu", p[k], cap_de(n[k]), couronnement[k] + rng.uniform(-.02, .0), teinte=.5, rayon=.4, groupe="quais")
        # Sur la dalle, derrière le couronnement
        for nom, pas, recul, r in (("bouee_couronne", 70, 1.05, .45), ("casiers", 24, 2.5, 1.5)):
            if nom == "casiers" and (not port or peche.distance(shapely.Point(p[len(p) // 2])) > 30):
                continue
            for k in range(int(rng.integers(6, 16)), len(p) - 4, pas):
                q = p[k] - n[k] * recul
                a = q + np.array([(x, y) for x in (-r, 0, r) for y in (-r, 0, r)])
                i, j = case(a)
                plan = dessus(a)
                if franc[k] and np.ptp(plan) < .10 and not gene[i, j].any() and cKDTree(pose.places()).query(q)[0] > r + .9:
                    pose(nom, q, cap_de(-n[k]) + (rng.normal(0, .25) if nom == "casiers" else 0), plan.min(), rayon=r, groupe="quais")
        if marina:                                      # garde-corps à deux câbles, vu en 2019 : ouvert devant les bornes, les échelles et les passerelles
            ouvert = rampe < 1.1
            for k in [*attaches, *echelles]:
                ouvert[max(k - 1, 0):k + 2] = True
            ferme = franc & ~ouvert
            lab, m = ndi.label(ferme)
            for i in range(1, m + 1):
                k = np.flatnonzero(lab == i)
                if len(k) < 4:
                    continue
                pieds = k[np.unique(np.linspace(0, len(k) - 1, max(int(round(len(k) / 2.5)), 1) + 1).astype(int))]
                a = np.c_[p[pieds] - n[pieds] * .27, couronnement[pieds]]
                for x in a:
                    tube(tas_fil, [x - [0, 0, .02], x + [0, 0, 1.02]], .021, ACIER, 8)
                for H in (.50, .96):
                    for x, y in zip(a[:-1], a[1:]):
                        tube(tas_fil, pendu(x + [0, 0, H], y + [0, 0, H], .012, 4), .0095, ACIER, 5)
                n_fil += len(a)
    return n_fil


def equiper_pontons(pose, dessus, formes, catways, bati):
    """Bornes, taquets et bouées le long des bords, à 25 cm de la lisse."""
    rng, n = pose.rng, 0
    for f in formes:
        if f.length < 45:
            continue
        a = shapely.segmentize(f, 1.).exterior
        L = int(a.length)
        p = shapely.get_coordinates(shapely.line_interpolate_point(a, np.arange(L)))
        t = np.roll(p, -1, 0) - np.roll(p, 1, 0)
        t /= np.maximum(np.hypot(*t.T), 1e-9)[:, None]
        m = gauche(t)
        m[shapely.contains_xy(f, *(p + m * .1).T)] *= -1                   # m : vers l'eau
        droit = (t * np.roll(t, 2, 0)).sum(1) > .97
        for k in range(int(rng.integers(2, 5)), L - 2):
            nom = "borne_ponton" if k % 18 == 9 else "taquet_amarre" if k % 9 == 3 else "bouee_couronne" if k % 95 == 50 else None
            if nom is None or not droit[k] or bati[case(p[k])]:
                continue
            if nom == "taquet_amarre" and not f.contains(shapely.Point(p[k] - m[k] * .68).buffer(.25)):          # le cordage lové ne dépasse pas
                continue
            r = {"borne_ponton": .36, "taquet_amarre": .25, "bouee_couronne": .40}[nom]
            q = p[k] - m[k] * r
            if not f.contains(shapely.Point(q).buffer(r - .05)) or (pose.t and cKDTree(pose.places()).query(q)[0] < .9):
                continue
            z = dessus(np.array([p[k] - m[k] * .6]))[0] + .024
            # Le taquet est couché le long du bord, son cordage lové vers l'intérieur : la droite du modèle, à 90 degrés de son avant
            cap = cap_de(m[k]) - np.pi / 2 if nom == "taquet_amarre" else cap_de(m[k]) + np.pi
            pose(nom, q, cap, z, rayon=.35, groupe="pontons")
            n += 1
    for k, (x, y, vx, vy, L, w, z) in enumerate(catways):
        v, c = np.array([vx, vy]), np.array([x, y])
        s = 1 if k % 2 else -1
        for d in (.30, -.12):
            pose("taquet_amarre", c + v * L * d + gauche(v) * s * (w / 2 - .24), np.arctan2(vy, vx) + (np.pi if s < 0 else 0), z + .024, rayon=.35, groupe="pontons")
            s = -s
            n += 1
    return n


def amarrer(tas, pose, dessus, quais, pontons, dim):
    """Deux amarres par bateau à moins de 5 m d'un quai ou d'un ponton : du bateau à la terre, un peu molles."""
    terre, n = shapely.union_all([quais, *pontons]), 0
    for x in [x for x in pose.t if x[-2] in ("bateaux", "marina_option")]:
        nom, p, cap, k = x[1], np.array(x[2:4]), x[5], x[6]
        L, H, l = np.array(dim[nom]) * k
        d = vers(cap)
        pont = {"voilier": 1.15, "voilier_croisiere": 1.15, "catamaran": 1.35, "yacht": 1.9, "chaland": .8}.get(nom, .75) * k
        for s in (.40, -.40):
            g = min((p + d * L * s + gauche(d) * c * l * (.30 if s > 0 else .44) for c in (1, -1)), key=lambda q: terre.distance(shapely.Point(q)))
            if not .15 < terre.distance(shapely.Point(g)) < 5.:
                continue
            q = shapely.get_coordinates(shapely.ops.nearest_points(terre, shapely.Point(g + d * s * 2.2))[0])[0]
            q = q + (q - g) / max(np.hypot(*(q - g)), .1) * .28
            z = dessus(q[None])[0]
            if np.isfinite(z) and .2 < z < 4 and np.hypot(*(q - g)) < 6.5:
                tube(tas, pendu(np.r_[g, pont], np.r_[q, z + .05], .10 + .05 * np.hypot(*(q - g))), .013, CORDAGE)
                n += 1
    return n


# ---------------------------------------------------------------- parcs
def massif(tas, pose, sol, c, cap, a, b, especes, fichier):
    """Massif ovale : bordure de pierres de basalte à demi enterrées, terre bombée, plantes serrées. especes : [(nom, rayon du modèle)]."""
    rng = pose.rng
    u, v = vers(cap), gauche(vers(cap))
    t = np.linspace(0, 2 * np.pi, 160)
    ondes = 1 + .07 * np.sin(2 * t + rng.uniform(0, 6)) + .05 * np.sin(3 * t + rng.uniform(0, 6))
    ondes[-1] = ondes[0]
    lieu = lambda r, t_: c + (np.interp(t_ % (2 * np.pi), t, ondes) * r)[..., None] * (np.cos(t_)[..., None] * u * a + np.sin(t_)[..., None] * v * b)
    # terre
    rr, tt = np.meshgrid(np.linspace(0, 1.02, 7), np.linspace(0, 2 * np.pi, 33)[:-1], indexing="ij")
    p = lieu(rr.ravel(), tt.ravel())
    z = sol(p) + (.045 + .10 * (1 - rr.ravel() ** 2)) + rng.normal(0, .010, rr.size)
    q = np.c_[p, z].reshape(7, 32, 3)
    i, j = np.meshgrid(np.arange(6), np.arange(32), indexing="ij")
    k = lambda x, y: x * 32 + y % 32
    I = np.stack([k(i, j), k(i + 1, j), k(i + 1, j + 1), k(i, j), k(i + 1, j + 1), k(i, j + 1)], -1).reshape(-1, 3)
    X = q.reshape(-1, 3)
    I = I[np.linalg.norm(np.cross(X[I[:, 1]] - X[I[:, 0]], X[I[:, 2]] - X[I[:, 0]]), axis=1) > 1e-7]
    e = np.cross(X[I[:, 1]] - X[I[:, 0]], X[I[:, 2]] - X[I[:, 0]])
    I[e[:, 2] < 0] = I[e[:, 2] < 0][:, ::-1]
    N = np.zeros_like(X)
    for m in range(3):
        np.add.at(N, I[:, m], np.abs(e[:, 2:]) * [0, 0, 1] + np.where(e[:, 2:] < 0, -e, e))
    N /= np.maximum(np.linalg.norm(N, axis=1), 1e-9)[:, None]
    tas.ajouter("Muret", X, I, N, X[:, :2] * .5 + (0, 3 - X[0, 1] * .5), (*MASSIF_SOL, 255))
    # pierres, l'une contre l'autre
    tour = lieu(np.ones(400), np.linspace(0, 2 * np.pi, 400))
    s = np.r_[0, np.cumsum(np.hypot(*np.diff(tour, axis=0).T))]
    d, n = 0., 0
    while d < s[-1] - .12:
        r = rng.uniform(.11, .20)
        x = np.array([np.interp(d + r, s, tour[:, 0]), np.interp(d + r, s, tour[:, 1])]) + rng.normal(0, .018, 2)
        g, I = O.galet((0, 0, 0), (r * 1.06, rng.uniform(.10, .16), r * rng.uniform(.62, .9)), 2.6, 10)
        w = rng.uniform(4, 11, (3, 3))
        g = g * (1 + .10 * np.sin(g @ w.T + rng.uniform(0, 6, 3)).mean(1))[:, None]
        cap_ = np.arctan2(*(np.array([np.interp(d + r + .1, s, tour[:, 1]), np.interp(d + r + .1, s, tour[:, 0])]) - x[::-1])) + rng.normal(0, .22)
        g = np.c_[g[:, 0] * np.cos(cap_) + g[:, 2] * np.sin(cap_), g[:, 1], -g[:, 0] * np.sin(cap_) + g[:, 2] * np.cos(cap_)]
        en_tas(tas, "Muret", (g, I), (*x, sol(x[None])[0] + .035), np.array(BASALTE) * rng.uniform(.7, 1.35), 48)
        d += 2 * r + rng.uniform(-.01, .03)
        n += 1
    # plantes : la plus haute au milieu
    mis, m = [], 0
    for r_, nom, R_, e_ in [(0., *especes[0], 1.)] + [(rng.uniform(.25, .80) ** .8, *especes[rng.integers(0, len(especes))], .82) for _ in range(90)]:
        f = rng.uniform(.72, 1.) * e_
        x = lieu(np.array([r_]), rng.uniform(0, 6.28, 1))[0]
        if any(np.hypot(*(x - y)) < (R_ * f + w) * .66 for y, w in mis):
            continue
        mis.append((x, R_ * f))
        pose(nom, x, rng.uniform(0, 6.28), sol(x[None])[0] + .03, f, f * rng.uniform(.9, 1.15), fichier=fichier, rayon=R_ * f, groupe="massifs")
        m += 1
    return n, m


PLANTES = {"auti": .70, "croton": .57, "tiare": .65, "bougainvillier": 1.1, "haie_rouge": .95, "haie_rose": 1.25}


def ovale_libre(gene, c, cap, a, b):
    t = np.arange(20) * 2 * np.pi / 20
    q = np.concatenate([c + r * (np.cos(t)[:, None] * vers(cap) * a + np.sin(t)[:, None] * gauche(vers(cap)) * b) for r in (.25, .5, .75, 1.)] + [c[None]])
    return ((q > COIN + 1) & (q < COIN + CARRE - 1)).all() and not gene[case(q)].any()


def fleurir(tas_de, pose, sol, gene, zones, axes, quais):
    """Massifs au bord des allées des parcs et des places, et dans la bande plantée derrière la promenade de la marina."""
    rng, faits, pierres, plantes, par = pose.rng, [], 0, 0, {}
    ensembles = [[("auti", .70), ("croton", .57), ("auti", .70)], [("croton", .57), ("tiare", .65), ("croton", .57)], [("haie_rouge", .95), ("tiare", .65)], [("bougainvillier", 1.1), ("croton", .57)], [("auti", .70), ("tiare", .65)]]
    arbre = cKDTree(axes)
    for nom, forme, combien, fichier in zones:
        forme = forme.difference(quais.buffer(.6))
        x0, y0, x1, y1 = forme.bounds
        n = 0
        for _ in range(3500):
            if n >= combien:
                break
            c = np.array([rng.uniform(x0, x1), rng.uniform(y0, y1)])
            a, b = rng.uniform(1.9, 3.4), rng.uniform(.95, 1.35)
            if not forme.contains(shapely.Point(c)) or faits and min(np.hypot(*(c - f)) for f in faits) < 13:
                continue
            d, k = arbre.query(c)
            if d > b + 6.5 and nom != "marina":
                continue
            voisin = axes[arbre.query(c, 4)[1]]
            w = voisin[3] - voisin[0]
            if nom == "marina":
                w = gauche(c - shapely.get_coordinates(shapely.ops.nearest_points(quais, shapely.Point(c))[0])[0])
            cap = cap_de(w) + rng.normal(0, .12)
            if not ovale_libre(gene, c, cap, a + .45, b + .45):
                continue
            q = sol(c + np.array([(0, 0), (a, 0), (-a, 0), (0, a), (0, -a)]))
            if not np.isfinite(q).all() or np.ptp(q) > .9 or q.min() < .5:
                continue
            i, j = massif(tas_de[fichier], pose, sol, c, cap, a, b, ensembles[rng.integers(0, len(ensembles))], fichier)
            pierres, plantes, n = pierres + i, plantes + j, n + 1
            faits.append(c)
        par[nom] = par.get(nom, 0) + n
    return {"massifs": len(faits), "massifs_par_lieu": par, "source_des_lieux": "© contributeurs OpenStreetMap, ODbL", "pierres_de_bordure": pierres, "plantes_des_massifs": plantes}


def pose_a_plat(sol, c, cap, l, w):
    """Plan du sol sous une emprise : altitude au centre, montée vers l'est et le sud, et plus grand écart au plan."""
    q = np.array([(x * l, y * w) for x in (-1, 0, 1) for y in (-1, 0, 1)])
    p = c + q[:, :1] * vers(cap) + q[:, 1:] * gauche(vers(cap))
    z = sol(p)
    if not np.isfinite(z).all():
        return None
    k, *_ = np.linalg.lstsq(np.c_[p - c, np.ones(9)], z, rcond=None)
    return k[2], (k[0], -k[1]), float(np.abs(z - (p - c) @ k[:2] - k[2]).max())


def rectangle_libre(gene, c, cap, l, w):
    x, y = np.meshgrid(np.linspace(-l, l, max(int(l * 5), 3)), np.linspace(-w, w, max(int(w * 5), 3)))
    q = c + x.reshape(-1, 1) * vers(cap) + y.reshape(-1, 1) * gauche(vers(cap))
    return ((q > COIN + 1) & (q < COIN + CARRE - 1)).all() and not gene[case(q)].any()


# ---------------------------------------------------------------- cours
def portes():
    """Le devant de chaque porte, vitrine et rideau de fer que dessinent ue/bati.py et 87_volumes.py : 2 m de profondeur, à laisser libres."""
    V, r = importlib.import_module("87_volumes"), []
    for t in json.loads((PRODUITS / "gltf" / "batiments.json").read_text(encoding="utf-8"))["tuiles"]:
        x = V.lire(PRODUITS / "gltf" / t["fichier"])
        for m in V.murs(x["Mur"], np.array([t["est"], t["nord"], 0.])) if "Mur" in x else ():
            for _, _, nature, u, large, v, _ in V.travees(m):
                if nature in (2, 4, 5) and v >= m["bas"] + .05:
                    a, b = m["a"] + m["t"] * (u - .45), m["a"] + m["t"] * (u + large + .45)
                    r.append([a, b, b + m["n"] * 2., a + m["n"] * 2.])
    return shapely.polygons(np.array(r))


def cours(pose, sol, gene, lab, maisons, murs, rue, arbres):
    """Dans la cour de chaque maison, les objets tirés au sort trouvent une place : dégagée, du même côté de la clôture que la maison, hors du passage vers la rue."""
    rng, n, sans = pose.rng, {k: 0 for k in COURS}, 0
    especes = [k for k in COURS if k in PLANTES]
    for k, f in enumerate(maisons, 1):
        veut = [o for o in COURS if rng.random() < COURS[o]]
        if not veut:
            continue
        x0, y0, x1, y1 = f.bounds
        (i1, j0), (i0, j1) = case((x0 - 13, y0 - 13)), case((x1 + 13, y1 + 13))
        s = np.s_[i0:i1 + 1, j0:j1 + 1]
        moi = lab[s] == k
        if not moi.any():
            continue
        dm, (im, jm) = ndi.distance_transform_edt(~moi, return_indices=True)
        dm = dm * S.PAS
        autres = (lab[s] > 0) & ~moi
        plus_pres = dm < ndi.distance_transform_edt(~autres) * S.PAS if autres.any() else np.ones_like(moi)
        g, mur = gene[s], murs[s] & ~moi
        I, J = np.mgrid[:g.shape[0], :g.shape[1]]
        pas = np.linspace(.12, .96, 9)[:, None, None]
        coupe = mur[(I + (im - I) * pas).round().astype(int), (J + (jm - J) * pas).round().astype(int)].any(0)          # une clôture sépare la maille de la maison
        dg = ndi.distance_transform_edt(~g) * S.PAS
        dr = ndi.distance_transform_edt(~rue[s]) * S.PAS if rue[s].any() else np.full(g.shape, 30.)
        # Le passage de la maison à la rue reste libre
        passage = np.full(g.shape, 9.)
        if rue[s].any():
            c = np.array(np.nonzero(moi)).mean(1)
            r = np.array(np.nonzero(rue[s])).T
            b = r[np.hypot(*(r - c).T).argmin()]
            w = b - c
            t = np.clip(((I - c[0]) * w[0] + (J - c[1]) * w[1]) / max(w @ w, 1e-9), 0, 1)
            passage = np.hypot(I - c[0] - t * w[0], J - c[1] - t * w[1]) * S.PAS
        ici = ~g & plus_pres & ~coupe & (passage > 1.5) & (dr > 1.2)
        if ici.sum() < 40:
            sans += 1
            continue
        dc = ndi.distance_transform_edt(~mur) * S.PAS if mur.any() else np.full(g.shape, 99.)
        centre = lambda i, j: np.array([CARRE_X0 + (j + j0 + .5) * S.PAS, CARRE_Y0 + CARRE - (i + i0 + .5) * S.PAS])
        for o in veut:
            if o in PLANTES:
                R_ = PLANTES[o]
                contre = ((dc > .55) & (dc < 1.5 + R_ * .5) | (dm < R_ + 1.0)) & (dm > R_ * .9 + .1)
                q = np.argwhere(ici & contre & (dg > .3 + .2 * R_))
                if not len(q):
                    continue
                q = q[np.hypot(*(q - q[rng.integers(len(q))]).T) < 8 / S.PAS]
                reste, mis = int(rng.integers(1, 4) if o == "bougainvillier" else rng.integers(2, 6)), []
                for i, j in rng.permutation(q)[:60]:
                    if not reste:
                        break
                    e = rng.uniform(.70, 1.12)
                    c = centre(i, j) + rng.uniform(-.2, .2, 2)
                    if gene[case(c)] or any(np.hypot(*(c - m)) < (R_ * e) * 1.55 for m in mis):
                        continue
                    z = sol(c[None])[0]
                    if not np.isfinite(z):
                        continue
                    pose(o, c, rng.uniform(0, 6.28), z - .03, e, e * rng.uniform(.9, 1.2), teinte=rng.uniform(.05, .95) + 8 * bool(arbres[s][i, j]), rayon=R_ * e, groupe="cours")
                    mis.append(c)
                    reste -= 1
                    n[o] += 1
                    ici[max(i - 3, 0):i + 4, max(j - 3, 0):j + 4] = False
                continue
            l, w = EMPRISE[o]
            p = min(l, w)
            m = ici & (dg > p * .9 + .15)
            if o == "etendoir":
                m &= (dr > 5) & (dm > 1.4) & (dm < 9) & (arbres[s] == 0)
            elif o in ("pots", "reservoir_eau"):
                m &= (dm > p + .10) & (dm < p + .9)
            elif o == "parpaings":
                m &= (dr > 4) & (dm > 1.) & (dm < 10)
            else:
                m &= (dm > p + .5) & (dm < 7) & (dr > 2.5)
            q = np.argwhere(m)
            for i, j in q[rng.permutation(len(q))[:14]]:
                c = centre(i, j)
                d = np.array([jm[i, j] - j, i - im[i, j]], "f8")                       # vers la maison
                cap = cap_de(d) + (np.pi / 2 if o in ("etendoir", "parpaings") else np.pi if o == "pots" else rng.uniform(0, 6.28))
                cap += rng.normal(0, .06)
                if not rectangle_libre(gene, c, cap, l + .1, w + .1):
                    continue
                plan = pose_a_plat(sol, c, cap, l, w)
                if plan is None or np.hypot(*plan[1]) > (.10 if o == "etendoir" else .13) or plan[2] > (.10 if o == "etendoir" else .045):
                    continue
                droit = o in ("etendoir", "reservoir_eau")
                pose(o, c, cap, plan[0] - (.02 + np.hypot(*plan[1]) * max(l, w) / 2 if droit else .004), pente=(0, 0) if droit else plan[1], rayon=max(l, w), groupe="cours")
                n[o] += 1
                a = int(np.ceil((max(l, w) + .5) / S.PAS))
                ici[max(i - a, 0):i + a + 1, max(j - a, 0):j + a + 1] = False
                if o == "pots":                                                       # les trois plantes des trois pots
                    for x, y, z, r in ((0, 0, .32, .42), (.46, .10, .235, .34), (.20, .42, .22, .32)):
                        q_ = c + vers(cap) * x - gauche(vers(cap)) * y
                        nom = ("croton", "tiare", "auti")[rng.integers(3)]
                        pose(nom, q_, rng.uniform(0, 6.28), plan[0] + z - .02 + np.dot(q_ - c, (plan[1][0], -plan[1][1])), r * rng.uniform(.85, 1.1), r * rng.uniform(1.0, 1.35), rayon=.25, groupe="plantes_en_pot")
                break
    return n, sans


# ---------------------------------------------------------------- contrôle
def marches():
    """Points des lignes de marche de 91_trottoirs.py."""
    d = T.SORTIE.read_bytes()
    n = struct.unpack_from("<6I", d, 4)
    return np.frombuffer(d, "<f4", n[2] * 5, 28 + 28 * n[1]).reshape(-1, 5)[:, :2] * [1, -1] + ORIGINE


def controler(pose, dessus, batiments, chaussee, lignes):
    """Distances entre chaque objet posé à terre et ce qu'il ne doit pas toucher ; écart entre son pied et la surface."""
    r = {}
    arbre, pas = shapely.STRtree(batiments), cKDTree(lignes)
    for g in sorted({x[-2] for x in pose.t}):
        l = [x for x in pose.t if x[-2] == g]
        p, rayon = np.array([x[2:4] for x in l]), np.array([x[-1] for x in l])
        q = shapely.points(p)
        i, d = arbre.query_nearest(q, return_distance=True, all_matches=False)
        mur = np.full(len(p), 99.)
        mur[i[0]] = d
        fiche = {"objets": len(l), "mur_le_plus_proche_m": round(float(mur.min()), 2), "centres_dans_un_batiment": int((mur < .01).sum()),
                 "centres_sur_la_chaussee": int(shapely.contains_xy(chaussee, *p.T).sum()), "ligne_de_marche_la_plus_proche_m": round(float(pas.query(p)[0].min()), 2)}
        if g not in ("bateaux", "marina_option"):
            autour = np.stack([dessus(p + d) for d in ((0, 0), (.3, 0), (-.3, 0), (0, .3), (0, -.3))])         # au bord d'un quai, le point le plus haut tout près
            e = np.array([x[4] for x in l]) - (np.nanmax(autour, 0) if g in ("quais", "pontons") else autour[0])
            fiche |= {"pied_moins_sol_cm": [round(100 * float(v), 1) for v in np.nanpercentile(e, (0, 5, 50, 95, 100))]}
        r[g] = fiche
    return r


def main():
    rng = np.random.default_rng(940)
    pose = Pose(rng)
    sol = maillage.Sol()
    z, h = np.asarray(S.relief()), np.nan_to_num(np.asarray(S.lire("hauteur")))
    bati, routes, arbres = np.asarray(S.lire("bati")) > 0, np.asarray(S.lire("routes")), np.asarray(S.lire("arbres"))
    surf = S.couche("constructions_surfaciques")
    liste = [p for f in surf.geometry[surf.sous_categorie == "PONTON"] if S.CARRE_BOITE.buffer(-5).contains(f) for p in shapely.get_parts(f) if p.area > 1]
    pontons, quais = shapely.union_all(liste), shapely.from_wkb((S.SORTIE / "quais.wkb").read_bytes())
    dessus = Dessus(sol, shapely.union_all([quais.buffer(.3), pontons.buffer(.3)]))
    dim = {o["nom"]: o["dimensions_m"] for f in ("objets/objets.json", "jardin/jardin.json") for o in json.loads((PRODUITS / "modeles" / f).read_text(encoding="utf-8"))["objets"] if "dimensions_m" in o}
    deduit, mesure, fils = R.Tas("jardinsol"), R.Tas("jardinponton"), R.Tas("jardinfil")
    bilan = {}

    gardes, ecartes = bateaux(pose, z, h, pontons, bati)
    bilan["bateaux_gardes"], bilan["bateaux_ecartes"] = gardes, ecartes
    print(len(gardes), "bateaux gardés,", len(ecartes), "places écartées", flush=True)
    for x in gardes + ecartes:
        print("  ", *x.values())

    catways, arc = pontons_du_laser(z, h, pontons, bati)
    formes = [shapely.Polygon(shapely.get_coordinates(rectangle(x - vx * .3, y - vy * .3, np.arctan2(vy, vx), L + .6, w))) for x, y, vx, vy, L, w, _ in catways]
    hauts = [c[-1] for c in catways] + [zc for _, zc in arc]
    entier = shapely.union_all([a for a, _ in arc])    # l'arc et sa passerelle, d'un seul tenant
    for f, zc in zip(formes + ([entier] if arc else []), hauts):
        dessus.ajouter(f, zc)
        R.plateau(mesure, "Muret", f, zc, (76, 73, 66, 255), zc - .5)
        R.plateau(mesure, "Muret", f.difference(f.buffer(-.10 if f.area < 40 else -.16, join_style="mitre")), zc + .05, (86, 68, 50, 255), zc - .2)
        R.plateau(deduit, "Muret", f.buffer(-.14, join_style="mitre"), zc - .46, (52, 54, 54, 255), -.4)          # flotteur : déduit
    for x, y, vx, vy, L, w, zc in catways:             # un pieu guide le bout de chaque catway : déduit
        R.plateau(deduit, "Muret", shapely.Point(x + vx * (L / 2 + .22), y + vy * (L / 2 + .22)).buffer(.15, quad_segs=3), zc + 1.5, (150, 148, 142, 255), -5.)
    n = 0
    for f in liste:
        zc = float(np.nanmedian(dessus(shapely.get_coordinates(shapely.segmentize(f.buffer(-.45), 2.)))))
        n += planches(deduit, f, zc, rng)
        if zc < 1.2:
            for g in shapely.get_parts(f.buffer(-.14, join_style="mitre")):
                R.plateau(deduit, "Muret", g, zc - .46, (52, 54, 54, 255), -.4)
    for f, zc in zip(formes + [a for a, _ in arc], hauts):
        n += planches(deduit, f, zc, rng, .11 if f.area < 40 else .17)
    bilan |= {"catways_mesures": len(catways), "ponton_en_arc_m2": round(sum(a.area for a, _ in arc)), "planches": n}
    print(len(catways), "catways,", n, "planches", flush=True)

    # Ce qui gêne : murs, mobilier, voitures, arbres, clôtures, marches (91_trottoirs.py), et de plus les allées, les bassins, les terrains de sport et les lignes de marche
    objets, murs = T.obstacles(np.ones_like(z))
    rue = np.concatenate([T.instances(n)[1] for n in ("rue", "rue_osm", "osm")])                                 # 92b_poser_rue.py, 83_mobilier_osm.py
    entrees = importlib.import_module("92b_poser_rue").murs_de_cloture()[1]                                      # par où l'on entre dans une cour
    objets |= S.dessiner([*shapely.buffer(shapely.points(rue), .7), *shapely.buffer(entrees, .8)], partout=True) > 0
    chaussee = shapely.from_wkb((S.SORTIE / "chaussee.wkb").read_bytes())
    marche = np.maximum(np.abs(np.diff(z, axis=0, append=z[-1:])), np.abs(np.diff(z, axis=1, append=z[:, -1:])))
    lignes = marches()
    i, j = case(lignes[((lignes > COIN) & (lignes < COIN + CARRE)).all(1)])
    pas_ = np.zeros_like(objets)
    pas_[i, j] = True
    pas_ = ndi.binary_dilation(pas_, iterations=2)
    interdit = [f for f, c, s in zip(surf.geometry, surf.categorie, surf.sous_categorie) if c == 2 or str(s).startswith(("PLATEAU", "TERRAIN", "DALLE"))]
    sur_quai = objets | pas_ | (routes >= 2)                          # sur une dalle de quai, la marche du relief ne compte pas
    gene = objets | (z < .45) | (marche > .22) | pas_ | (routes >= 1) | (S.dessiner([chaussee.buffer(.35)]) > 0) | (S.dessiner([f.buffer(.9) for f in interdit], partout=True) > 0) | (S.dessiner([quais.buffer(.2)], partout=True) > 0)
    # 94a_abords.py : les vantaux ouverts et les allées restent libres ; dans une cour, un objet se pose sur le béton, pas dessous
    abords = importlib.import_module("94a_abords").lire()
    gene |= S.dessiner([*shapely.buffer(abords["vantaux"], .25), *shapely.buffer(abords["allees"], .1)], partout=True) > 0
    print("obstacles prêts", flush=True)

    batiments = np.concatenate([gpd.read_file(PRODUITS / f"{f}.gpkg", columns=[]).geometry.values for f in ("batiments", "batiments_osm")])
    bu = shapely.union_all(shapely.buffer(shapely.make_valid(shapely.force_2d(batiments)), 0))
    m = S.couche("mode_occupation_sol", ["niveau_4", "détail"])
    zones = {"industrie": S.quartiers()["industrie"], "peche": shapely.union_all(shapely.make_valid(m.geometry.values[m["détail"].isin(["Port de pêche", "Chantier naval"])]))}
    n = equiper_quais(pose, fils, dessus, z, quais, pontons, sur_quai, bu, zones)
    bilan["poteaux_du_garde_corps"] = n
    bilan["equipements_de_ponton"] = equiper_pontons(pose, dessus, liste + ([entier] if arc else []), catways, ndi.binary_dilation(bati, iterations=2))
    if "--marina" in sys.argv:
        bilan["bateaux_de_la_marina_option"] = places_de_marina(pose, catways, pontons, dim)
    else:
        (P.DONNEES_UE / "instances_jardin_marina.bin").unlink(missing_ok=True)
    bilan["amarres"] = amarrer(fils, pose, dessus, quais, liste + formes, dim)
    print("quais équipés", flush=True)

    # Parcs : contours d'OpenStreetMap, donc dans un fichier à part
    lire = lambda c: gpd.read_file(TRAVAIL / "overture.gpkg", layer=c).to_crs(CRS_TRAVAIL)
    u = lire("usages_du_sol")
    u = u[u.intersects(S.CARRE_BOITE)]
    parcs = [((json.loads(n) or {}).get("primary", c) if isinstance(n, str) else c, f) for n, c, f in zip(u.names, u["class"], u.geometry) if c in ("park", "plaza", "garden", "pedestrian") and f.geom_type.endswith("Polygon") and f.area > 700]
    axes = [np.zeros((0, 2))]
    for x in R.troncons():
        axes.append(np.asarray(x[1])[:, :2])
    pietons = lire("rues")
    pietons = pietons[pietons["class"].isin(["footway", "path", "pedestrian", "steps", "cycleway"]) & pietons.intersects(S.CARRE_BOITE)]
    axes.append(shapely.get_coordinates(shapely.segmentize(pietons.geometry.values, 1.)))
    axes = np.concatenate(axes)
    allee = S.dessiner(list(shapely.buffer(pietons.geometry.values, 1.1)), partout=True) > 0
    bande = shapely.box(CARRE_X0 + 1555, CARRE_Y0 + 1770, CARRE_X0 + 1815, CARRE_Y0 + 1960).intersection(quais.buffer(11)).difference(quais.buffer(1.0))
    lieux = [("marina", bande, 14, "jardin")] + [(k, f.intersection(S.CARRE_BOITE.buffer(-10)), int(np.clip(f.area / 1700, 2, 22)), "jardin_osm") for k, f in parcs]
    deduit_osm = R.Tas("jardinosm")                                # terre et pierres des parcs d'OpenStreetMap : à part, comme leurs plantes
    bilan |= fleurir({"jardin": deduit, "jardin_osm": deduit_osm}, pose, sol, gene | allee, lieux, axes, quais)
    print("massifs faits", flush=True)

    libre = gene | allee
    e = lire("equipements")
    e = e[e.intersects(S.CARRE_BOITE.buffer(-4))]
    nm, pm, _ = T.instances("mobilier")
    for x in shapely.get_coordinates(e.geometry[e["class"] == "waste_basket"].centroid.values):
        if np.hypot(*(pm[nm == "poubelle"] - x).T).min() > 4 and not bati[case(x)] and routes[case(x)] < 2 and np.hypot(*(lignes - x).T).min() > .7:
            pose("poubelle", x, rng.uniform(0, 6.28), dessus(x[None])[0], fichier="jardin_osm", groupe="parcs_osm")
    # Bancs de pierre face à l'eau, au bord de la dalle de la marina
    bancs = np.concatenate([pm[nm == "banc"], T.instances("osm")[1]])
    for p, n in bords_de_quai(z, quais):
        for k in range(12, len(p) - 6, 24):
            if not shapely.box(1385, 1735, 1802, 1960).contains(shapely.Point(p[k] - COIN)):
                continue
            for recul in np.arange(3., 11, .5):
                c = p[k] - n[k] * recul
                cap = cap_de(n[k]) - np.pi / 2
                plan = pose_a_plat(sol, c, cap, 1.0, .3)
                if not quais.buffer(.35).contains(shapely.Point(c)) and rectangle_libre(libre, c, cap, 1.15, .5) and plan and plan[2] < .05 and np.hypot(*plan[1]) < .12 and np.hypot(*(bancs - c).T).min() > 7 and cKDTree(pose.places()).query(c)[0] > 3.5:
                    pose("banc_pierre", c, cap, plan[0] - .01, pente=plan[1], rayon=1., groupe="parcs")
                    bancs = np.r_[bancs, c[None]]
                    break
    # Jeux : seulement où une base en indique
    jeux = [(f, "jardin_osm") for c, f in zip(u["class"], u.geometry) if c == "playground"] + [(f, "jardin") for f in surf.geometry[surf.sous_categorie == "AIRE_JEUX"]]
    for f, fichier in jeux:
        for _ in range(4000):
            c, cap = np.array(f.representative_point().coords[0]) + rng.normal(0, 7, 2), rng.uniform(0, 6.28)
            milieu = c - gauche(vers(cap)) * 1.5
            if shapely.Point(milieu).within(f) and rectangle_libre(libre, milieu, cap, 2.6, 2.7):
                plan = pose_a_plat(sol, milieu, cap, 2.4, 2.4)
                if plan and plan[2] < .09 and np.hypot(*plan[1]) < .08:
                    pose("jeux_enfants", c, cap, sol(c[None])[0] - .01, pente=plan[1], fichier=fichier, rayon=2.8, groupe="parcs")
                    break
    # Pirogues sur tréteaux, côte à côte sur l'herbe près du rivage des jardins de Paofai
    rivage = shapely.union_all(S.couche("rivage").geometry.values)
    paofai = next((f for k, f in parcs if "Paofai" in k or "fa'i" in k), None)
    if paofai is not None:
        x0, y0, x1, y1 = paofai.bounds
        for _ in range(20000):
            c, cap = np.array([rng.uniform(x0, x1), rng.uniform(y0, y1)]), rng.uniform(0, 3.14)
            if paofai.contains(shapely.Point(c)) and 6 < rivage.distance(shapely.Point(c)) < 45 and rectangle_libre(libre, c, cap, 7.2, 7.):
                g = gauche(vers(cap))
                l = [(c + g * o + vers(cap) * rng.normal(0, .3), pose_a_plat(sol, c + g * o, cap, 3.2, 1.)) for o in (-4.8, -1.6, 1.6, 4.8)]
                if all(q and q[2] < .08 and np.hypot(*q[1]) < .10 for _, q in l):
                    for x, q in l:
                        pose("vaa", x, cap + rng.normal(0, .03), q[0], pente=q[1], fichier="jardin_osm", rayon=6.7, groupe="parcs")
                    break
    print("parcs meublés", flush=True)

    # Cours
    b = gpd.read_file(PRODUITS / "batiments.gpkg", columns=["surface_m2", "hauteur"])
    q = S.quartiers()
    hors = shapely.union_all([*q.values()])
    p = shapely.point_on_surface(b.geometry.values)
    maison = (b.surface_m2 > 55) & (b.surface_m2 < 330) & (b.hauteur < 8.5) & (b.hauteur > 2.2) & ~shapely.contains(hors, p) & ~np.any([shapely.contains(f, p) for _, f in parcs], 0)
    maisons = shapely.force_2d(b.geometry.values[maison])
    autres = shapely.force_2d(batiments)
    lab = S.dessiner([(f, 65535) for f in autres] + [(f, k) for k, f in enumerate(maisons, 1)], type_="uint16")          # le dernier dessiné l'emporte
    a, r = pose.places(True)
    gene |= S.dessiner(list(shapely.buffer(shapely.points(a), r)), partout=True) > 0
    devant = portes()
    gene |= S.dessiner(list(devant), partout=True) > 0
    n, sans = cours(pose, Dessus(sol, S.CARRE_BOITE, "abords"), gene, lab, maisons, murs, routes >= 2, arbres)
    dans = shapely.STRtree(devant).query(shapely.points(np.array([x[2:4] for x in pose.t if x[-2] in ("cours", "plantes_en_pot")])), predicate="within")
    bilan |= {"portes_et_vitrines": len(devant), "objets_de_cour_devant_une_porte": len(np.unique(dans[0]))}
    bilan |= {"maisons": len(maisons), "maisons_sans_cour_libre": sans, "cours": n}

    # Un arrondi au quart de maille peut laisser un objet au ras d'un mur : il est ôté
    i, d = shapely.STRtree(shapely.force_2d(batiments)).query_nearest(shapely.points(pose.places()), return_distance=True, all_matches=False)
    colle = {int(k) for k, v in zip(i[0], d) if v < .12}
    route = set(np.flatnonzero(shapely.contains_xy(chaussee, *pose.places().T)).tolist())         # quai qu'une voie longe jusqu'au bord
    seules = {k + d for k in colle | route if pose.t[k][1] == "pots" for d in (1, 2, 3)}                      # sans leurs pots, les trois plantes resteraient en l'air
    pose.t = [x for k, x in enumerate(pose.t) if k not in colle | route | seules]
    bilan |= {"objets_otes_contre_un_mur": len(colle), "objets_otes_sur_la_chaussee": len(route)}

    bilan["triangles_des_tuiles"] = {"ponton": mesure.ecrire(), "sol": deduit.ecrire(), "osm": deduit_osm.ecrire(), "fil": fils.ecrire()}
    pose.ecrire()
    compte = {}
    for x in pose.t:
        compte.setdefault(x[0], {}).setdefault(x[1], 0)
        compte[x[0]][x[1]] += 1
    bilan["objets"] = compte
    shapely.prepare(chaussee)
    bilan["controle"] = controler(pose, dessus, shapely.force_2d(batiments), chaussee, lignes)
    (RAPPORTS / "jardin.json").write_text(json.dumps(bilan, indent=1, ensure_ascii=False), encoding="utf-8")
    print(json.dumps({k: v for k, v in bilan.items() if k not in ("bateaux_gardes", "bateaux_ecartes")}, indent=1, ensure_ascii=False))


if __name__ == "__main__":
    main()
