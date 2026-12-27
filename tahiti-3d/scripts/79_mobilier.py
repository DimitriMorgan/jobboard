"""Voitures et mobilier urbain : où les poser. Les bateaux : 94b_jardin_poser.py.

Mesuré au laser en 2015 : la place, le sens et la hauteur des véhicules et des bateaux présents ce jour-là.
Relevé (Te Fenua) : arrêts avec abribus, balises marines, sens uniques, passages piétons.
Déduit, faute de donnée : lampadaires, poteaux et lignes aériennes le long des rues, stops, bancs et corbeilles du front de mer.
Les modèles sont génériques (77_objets.py), la couleur est tirée au sort.
Sorties : Donnees/instances_mobilier.bin, produits/gltf/habillage/SM_cables_*.glb, produits/gltf/habillage_cables.json, produits/unreal/sol/T_Lampes.png (lumière des rues la nuit), docs/rapports/mobilier.json
Usage : python scripts/79_mobilier.py
"""
import importlib
import json

import numba
import numpy as np
import shapely
from PIL import Image
from scipy import ndimage as ndi
from scipy.sparse import coo_matrix
from scipy.sparse.csgraph import minimum_spanning_tree
from scipy.spatial import cKDTree

from commun import CARRE, CARRE_X0, CARRE_Y0, ORIGINE, PRODUITS, RAPPORTS
from maillage import Sol

S = importlib.import_module("36_sol")
P = importlib.import_module("76_planter")
R = importlib.import_module("78_rues")
Q = importlib.import_module("43_port")
OBJETS = PRODUITS / "modeles" / "objets" / "objets.json"
SENS = 24                       # orientations essayées, tous les 7,5 degrés
CASE = 8                        # mailles : côté des cases où l'on retient le sens de la rue
AUTO = (4.4, 1.7)               # m : gabarit cherché dans le relevé
ECART_LAMPES = {"PRIMAIRE": 30, "EXPRESS": 32, "SECONDAIRE": 32, "TERTIAIRE": 35, "RESIDENTIEL": 42}
BARRIERES = 226150, 8058350, 226900, 8058700                       # emprise des barrières croisées
LUX = 18.                       # sous un lampadaire de rue


def carte(p):
    """est, nord -> ligne, colonne de la trame de 50 cm"""
    return ((CARRE_Y0 + CARRE - p[..., 1]) / S.PAS).astype(int), ((p[..., 0] - CARRE_X0) / S.PAS).astype(int)


@numba.njit(cache=True)
def _note(m, i, j, dedans, autour):
    """Part du gabarit remplie, moins ce qui déborde sur les côtés."""
    n, k = m.shape[0], 0
    for q in range(len(dedans)):
        a, b = int(np.round(i + dedans[q, 0])), int(np.round(j + dedans[q, 1]))
        k += 0 <= a < n and 0 <= b < n and m[a, b]
    d = 0
    for q in range(len(autour)):
        a, b = int(np.round(i + autour[q, 0])), int(np.round(j + autour[q, 1]))
        d += 0 <= a < n and 0 <= b < n and m[a, b]
    return k / len(dedans) - .22 * d / len(autour)


@numba.njit(cache=True)
def _poids(s, rue, voisins):
    """Une voiture suit la rue ou ses voisines, sinon elle est garée de face ou en épi."""
    p = .72
    for ref in (rue, voisins):
        if ref < 255:
            d = (s - ref) % SENS
            d = min(d, SENS - d)
            if d <= 1:
                return 1.
            p = max(p, .90 if d >= SENS // 2 - 1 else .85 if 5 <= d <= 9 else .72)
    return p


@numba.njit(parallel=True, cache=True)
def _premier_tour(m, ij, dedans, autour, rue, voisins):
    note = np.zeros(len(ij))
    for q in numba.prange(len(ij)):
        i, j = ij[q]
        for s in range(SENS):
            note[q] = max(note[q], _note(m, i, j, dedans[s], autour[s]) * _poids(s, rue[i // CASE, j // CASE], voisins[i // CASE, j // CASE]))
    return note


@numba.njit(cache=True)
def _placer(m, ij, ordre, dedans, autour, efface, seuils, rue, voisins):
    r = []
    for q in ordre:
        i, j = ij[q]
        if not m[i, j]:
            continue
        note, sens, plein = 0., 0, 0.
        for s in range(SENS):
            brut = _note(m, i, j, dedans[s], autour[s])
            v = brut * _poids(s, rue[i // CASE, j // CASE], voisins[i // CASE, j // CASE])
            if v > note:
                note, sens, plein = v, s, brut
        if plein < seuils[q]:
            continue
        r.append((i, j, sens, note))
        for k in range(len(efface[sens])):
            a, b = int(np.round(i + efface[sens][k, 0])), int(np.round(j + efface[sens][k, 1]))
            if 0 <= a < m.shape[0] and 0 <= b < m.shape[0]:
                m[a, b] = False
    return r


def gabarits(long_, large, pas=.25):
    """Points d'un rectangle, pour chaque orientation, en mailles (ligne, colonne)."""
    u, v = (np.arange(-x / 2 + pas / 2, x / 2, pas) for x in (long_, large))
    p = np.stack(np.meshgrid(u, v), -1).reshape(-1, 2)
    a = np.arange(SENS) * np.pi / SENS
    e, n = np.outer(np.cos(a), p[:, 0]) - np.outer(np.sin(a), p[:, 1]), np.outer(np.sin(a), p[:, 0]) + np.outer(np.cos(a), p[:, 1])
    return np.stack([-n, e], -1) / S.PAS


def vehicules(h, bati, arbres, routes, couleur, troncons):
    """Rectangles de la taille d'une voiture, pleins de points à hauteur de voiture. Hors de la rue, sur sol minéral seulement, et plus sévère :
    une cuve, une table ou une haie basse y ressemblent."""
    rue = ndi.binary_dilation(routes >= 2, iterations=5)
    g = S.couche("occupation_sol")
    fourre = S.dessiner(list(g.geometry[g.sous_categorie.str.startswith("VEGETATION")])) > 0            # des broussailles de la hauteur d'une voiture
    permis = ~ndi.binary_dilation(bati, iterations=1) & ~arbres & (rue | ~fourre) & (rue | (couleur[..., 1] < 1.02 * couleur[..., 0]))
    m = (h > .8) & (h < 3.4) & permis
    m = ndi.binary_closing(m, iterations=1) & permis
    ij = np.argwhere(m & (ndi.uniform_filter(m.astype("f4"), 3) > .6))
    ij = ij[ij.sum(1) % 2 == 0]                                     # une maille sur deux suffit, deux fois plus vite
    L, l = AUTO
    dedans, cadre = gabarits(L, l), gabarits(L + 1.4, l + 1.4)
    u, v = (np.abs(np.arange(-(x + 1.4) / 2 + .125, (x + 1.4) / 2, .25)) < x / 2 + .2 for x in (L, l))
    autour = cadre[:, ~(u[None] & v[:, None]).ravel()]

    axe = np.concatenate([np.c_[q[1], q[2]] for q in troncons])
    n = -(-S.N // CASE)
    c = (np.arange(n) + .5) * CASE * S.PAS
    E, N = np.meshgrid(CARRE_X0 + c, CARRE_Y0 + CARRE - c)
    d, k = cKDTree(axe[:, :2]).query(np.c_[E.ravel(), N.ravel()], distance_upper_bound=14)
    a = np.arctan2(-axe[np.minimum(k, len(axe) - 1), 2], axe[np.minimum(k, len(axe) - 1), 3])         # l'axe, à partir de sa normale
    sens = lambda a: np.round(a / np.pi * SENS).astype(int) % SENS
    refs = np.where(np.isfinite(d), sens(a), 255).reshape(n, n)
    voisins = np.full((n, n), 255)
    for tour in range(2):
        note = _premier_tour(m, ij, dedans, autour, refs, voisins)
        seuils = np.where(rue[ij[:, 0], ij[:, 1]], .62, .80)
        garde = note > .5
        r = _placer(m.copy(), ij[garde], np.argsort(-note[garde], kind="stable"), dedans, autour, gabarits(L + .3, l + .4), seuils[garde], refs, voisins)
        x = np.array([(i, j, s) for i, j, s, _ in r])
        if tour == 0:               # sens le plus fréquent autour : une rangée se gare d'un seul bloc
            vote = np.zeros((SENS, n, n), "f4")
            np.add.at(vote, (x[:, 2], x[:, 0] // CASE, x[:, 1] // CASE), 1)
            vote = ndi.gaussian_filter(np.stack([ndi.uniform_filter(v, 9) for v in vote]), (.7, 0, 0), mode="wrap") * 81
            voisins = np.where(vote.max(0) > 1.2, vote.argmax(0), 255)
    haut = np.array([np.percentile(h[max(i - 3, 0):i + 4, max(j - 3, 0):j + 4], 80) for i, j, _ in x])
    return np.c_[CARRE_X0 + (x[:, 1] + .5) * S.PAS, CARRE_Y0 + CARRE - (x[:, 0] + .5) * S.PAS], x[:, 2] * np.pi / SENS, haut


def sens_uniques(troncons):
    """Pour chaque point d'axe : 1 ou -1 si toute la chaussée roule dans un sens, 0 sinon. Sens unique de la BD carto, ou terre-plein sur la gauche."""
    v = S.couche("routes")
    pts, dirs = [], []
    for l, s in zip(v.geometry.values, v.sens):
        if s in ("UNIQUE_NUM", "UNIQUE_INVNUM"):
            for g in shapely.get_parts(l):
                q = R.points(g, 1.)
                pts.append(q), dirs.append(np.gradient(q, axis=0) * (1 if s == "UNIQUE_NUM" else -1))
    arbre, dirs = cKDTree(np.concatenate(pts)), np.concatenate(dirs)
    bandes = shapely.union_all(R.terre_pleins(shapely.from_wkb((S.SORTIE / "chaussee.wkb").read_bytes())))
    shapely.prepare(bandes)
    r = []
    for _, p, n, g, d, *_ in troncons:
        t = np.c_[n[:, 1], -n[:, 0]]
        loin, k = arbre.query(p, distance_upper_bound=2.)
        c = np.where(np.isfinite(loin), (dirs[np.minimum(k, len(dirs) - 1)] * t).sum(1), 0)
        gauche, droite = (sum(shapely.contains_xy(bandes, p + s * n * (w + x)[:, None]) for x in (.8, 1.6, 2.4)) > 0 for s, w in ((1, g), (-1, d)))
        s = gauche.astype(int) - droite.astype(int)
        s = np.sign(ndi.uniform_filter1d(s.astype("f4"), 41, mode="nearest")) * (np.abs(ndi.uniform_filter1d(s.astype("f4"), 41, mode="nearest")) > .35)       # vote sur 20 m
        r.append(np.where(np.abs(c) > .3, np.sign(c), s)[:-1])
    return np.concatenate(r)


def orienter(p, a, troncons):
    """Une voiture qui roule suit sa voie : à droite, ou dans le sens de la chaussée si elle est à sens unique. Garée, elle regarde n'importe où."""
    rng = np.random.default_rng(79)
    axe = np.concatenate([np.c_[q[1], np.roll(q[1], -1, 0) - q[1], q[1][:, :1] * 0 + (q[3] + q[4])[:, None]][:-1] for q in troncons])
    d, k = cKDTree(axe[:, :2]).query(p, distance_upper_bound=12)
    vu = np.isfinite(d)
    k = np.where(vu, k, 0)
    t = axe[k, 2:4] / np.maximum(np.hypot(*axe[k, 2:4].T), 1e-9)[:, None]
    v = p - axe[k, :2]
    lateral = v[:, 0] * t[:, 1] - v[:, 1] * t[:, 0]
    # En pleine chaussée, le laser saisit la voiture en mouvement et son contour se déforme : elle suit l'axe
    roule = vu & (np.abs(lateral) < axe[k, 4] / 2 - 1.3) & (axe[k, 4] > 5.5)
    roule |= vu & (np.abs(lateral) < axe[k, 4] / 2 - .5) & (np.abs(np.cos(a) * t[:, 0] + np.sin(a) * t[:, 1]) < .8)         # nul ne se gare en travers de la voie
    a = np.where(roule, np.arctan2(t[:, 1], t[:, 0]), a)
    unique = sens_uniques(troncons)[k]
    droite = np.where(unique != 0, unique, np.where(lateral > 0, 1, -1))
    c = np.cos(a) * t[:, 0] + np.sin(a) * t[:, 1]
    long_ = vu & (np.abs(c) > .9)
    return a + np.where(long_, np.where(c * droite > 0, 0, np.pi), rng.integers(0, 2, len(a)) * np.pi), long_


def modele_de(k, rng):
    """Modèle tiré au sort d'après la hauteur relevée. Les parts sont déduites, pas mesurées."""
    t = rng.uniform()
    parts = ((.75, "fourgon"), (1, "camion")) if k > 2.35 else \
        ((.18, "fourgon"), (.32, "fourgonnette"), (.54, "pickup"), (.74, "pickup_recent"), (1, "suv")) if k > 1.85 else \
        ((.08, "fourgonnette"), (.32, "pickup"), (.54, "pickup_recent"), (.80, "suv"), (1, "suv_petit")) if k > 1.62 else \
        ((.22, "suv_petit"), (.70, "citadine"), (1, "berline"))
    return next(n for p, n in parts if t < p)


def emprises(p, a, L, l):
    u, v = np.c_[np.cos(a), np.sin(a)] * L[:, None] / 2, np.c_[-np.sin(a), np.cos(a)] * l[:, None] / 2
    return shapely.polygons(np.stack([p + u + v, p - u + v, p - u - v, p + u - v], 1))


def sans_chevauchement(p, a, L, l):
    """Vrai pour chaque voiture à garder : redressée dans l'axe de la rue, l'une peut en toucher une autre. La mieux vue par le laser reste."""
    boites = emprises(p, a, L, l)
    i, j = shapely.STRtree(boites).query(boites, predicate="intersects")
    garde = np.ones(len(p), bool)
    for x, y in sorted(zip(i[i < j], j[i < j])):
        if garde[x]:
            garde[y] = False
    return garde


def hors_des_lignes(p, a, L, l, lignes, devant=1.2, cote=1.2):
    """Place et droit de rester de chaque voiture. Le laser la situe à un mètre près, la clôture ou la bordure vient d'un autre relevé : on la décale
    du moins possible pour qu'elle ne la traverse plus, jusqu'à « devant » mètres dans sa longueur et « cote » en travers."""
    arbre = shapely.STRtree(lignes)
    u, v = np.c_[np.cos(a), np.sin(a)], np.c_[-np.sin(a), np.cos(a)]

    def coupe(c, k):
        b = shapely.polygons(np.stack([c + s * L[k, None] / 2 * u[k] + t * l[k, None] / 2 * v[k] for s, t in ((1, 1), (-1, 1), (-1, -1), (1, -1))], 1))
        i, _ = arbre.query(b, predicate="intersects")
        r = np.zeros(len(k), bool)
        r[i] = True
        return r

    p, reste = p.copy(), np.arange(len(p))
    pas = lambda m, d: np.arange(-round(m / d), round(m / d) + 1) * d
    essais = sorted(((x, y) for x in pas(devant, .3) for y in pas(cote, .2) if np.hypot(x / max(devant, .1), y / max(cote, .1)) <= 1.001), key=lambda q: np.hypot(*q))
    n = 0
    for x, y in essais:                                 # le premier essai est la place relevée
        c = p[reste] + x * u[reste] + y * v[reste]
        libre = ~coupe(c, reste)
        p[reste[libre]] = c[libre]
        n += int(libre.sum()) if np.hypot(x, y) > .05 else 0
        reste = reste[~libre]
        if not len(reste):
            break
    garde = np.ones(len(p), bool)
    garde[reste] = False
    return p, garde, n


def lampadaires(troncons, bati, routes, autos):
    """Déduits : un mât tous les 30 à 42 m, d'un seul côté, au bord du trottoir, hors des bâtiments, des carrefours et des voitures."""
    r, pres = [], cKDTree(autos)
    essais = [(decale, c, ecart) for decale in (0, 4, -4, 8, -8) for c in (1, -1) for ecart in (1.3, .9, .55)]
    for classe, p, n, g, d, *_ in troncons:
        pas = ECART_LAMPES.get(classe)
        if not pas or len(p) * R.PAS < pas * .6:
            continue
        k = np.arange(int(pas / 2 / R.PAS), len(p), int(pas / R.PAS))
        cote = 1 if (p[0].sum() * 7) % 2 > 1 else -1
        for i in k:
            for decale, c, ecart in essais:
                m, c = min(max(i + int(decale / R.PAS), 0), len(p) - 1), c * cote
                x = p[m] + c * n[m] * ((g if c > 0 else d)[m] + ecart)
                a, b = carte(x)
                if 4 < a < S.N - 4 and 4 < b < S.N - 4 and not bati[a - 1:a + 2, b - 1:b + 2].any() and (routes[a - 1:a + 2, b - 1:b + 2] < 2).all() and pres.query(x)[0] > 2.4:
                    if all(np.hypot(*(x - y[0])) > 16 for y in r[-60:]):
                        r.append((x, -c * n[m], classe))
                    break
    return r


def lanternes(zones, arbres, pas=27):
    """Lanternes blanches du boulevard Pomare et mâts à deux crosses des autres grands axes, au milieu des terre-pleins comme sur les vues de rue.
    Pas régulier, loin des troncs : déduit."""
    r, troncs = [], cKDTree(arbres)
    for z in zones:
        c = shapely.get_coordinates(z.exterior)
        cotes = shapely.get_coordinates(shapely.minimum_rotated_rectangle(z).exterior)[:3]
        d = max(cotes[1] - cotes[0], cotes[2] - cotes[1], key=lambda v: np.hypot(*v))
        d = d / np.hypot(*d)
        s = c @ d
        for u in np.arange(s.min() + 9, s.max() - 4, pas):
            for du in (0, 2.5, -2.5, 5, -5):
                o = np.array([-d[1], d[0]])
                m = d * (u + du) + o * (c @ o).mean()
                coupe = shapely.intersection(z, shapely.LineString([m - o * 40, m + o * 40]))
                if coupe.is_empty:
                    continue
                x = shapely.get_coordinates(shapely.centroid(max(shapely.get_parts(coupe), key=shapely.length)))[0]
                if troncs.query(x)[0] > 2.5 and shapely.distance(z.exterior, shapely.Point(x)) > .45:
                    r.append((x, o, "PRIMAIRE"))
                    break
    return r


def barrieres(contour, front, mer, passages, libre):
    """Barrières blanches croisées au bord du trottoir, côté ville, de To'ata à l'avenue Pouvana'a : l'étendue est lue sur les vues de rue, le pas est déduit."""
    pres, r = cKDTree(passages[:, :2]), []
    zone = shapely.intersection(front, shapely.box(*BARRIERES))
    bandes = shapely.union_all(R.terre_pleins(contour)).buffer(.4)
    for l in shapely.difference(np.array([p.boundary for p in shapely.get_parts(contour) if p.intersects(zone)]), bandes):
        for q in shapely.get_parts(shapely.intersection(l, zone)):
            if q.geom_type != "LineString" or q.length < 6:
                continue
            for s in np.arange(1.2, q.length - 1.1, 2.15):
                a, b = shapely.get_coordinates(shapely.line_interpolate_point(q, [s - 1, s + 1]))
                t = (b - a) / max(np.hypot(*(b - a)), 1e-6)
                n = np.array([-t[1], t[0]])
                m = (a + b) / 2
                n = -n if contour.contains(shapely.Point(m + n * .3)) else n
                x = m + n * .5
                vers = shapely.get_coordinates(shapely.shortest_line(shapely.Point(m), mer))
                if (vers[1] - vers[0]) @ n < 0 and pres.query(x)[0] > 4 and libre(x, .7) and np.hypot(*(b - a)) > 1.9:
                    r.append(("barriere_croix", x, np.arctan2(t[1], t[0])))
    return r


def cables(x, z, bati):
    """Lignes aériennes entre les poteaux des quartiers. Déduit : le réseau le plus court qui relie des poteaux à moins de 55 m sans survoler
    un bâtiment. Quatre fils sur la traverse, un câble de téléphone plus bas, une flèche de 2 %. Renvoie le sens de chaque poteau."""
    ij = cKDTree(x).query_pairs(55, output_type="ndarray")
    d = x[ij[:, 1]] - x[ij[:, 0]]
    L = np.hypot(*d.T)
    p = x[ij[:, 0], None] + d[:, None] * np.linspace(0, 1, 60)[None, :, None]
    a, b = np.clip(((CARRE_Y0 + CARRE - p[..., 1]) / S.PAS).astype(int), 0, S.N - 1), np.clip(((p[..., 0] - CARRE_X0) / S.PAS).astype(int), 0, S.N - 1)
    ok = ~bati[a, b].any(1)
    n = len(x)
    t = minimum_spanning_tree(coo_matrix((L[ok], ij[ok].T), (n, n))).tocoo()
    ij = np.c_[t.row, t.col]
    u = (x[ij[:, 1]] - x[ij[:, 0]]) / t.data[:, None]
    double = np.zeros(n, "c16")                                             # sens moyen des lignes : un angle et son opposé se valent
    for k in (0, 1):
        np.add.at(double, ij[:, k], (u[:, 0] + 1j * u[:, 1]) ** 2)
    cap = np.angle(double) / 2
    avant = np.c_[np.cos(cap), np.sin(cap)]
    tas = R.Tas("cables")
    s = np.linspace(0, 1, 9)
    rond = np.array([[0, 1], [-.87, -.5], [.87, -.5]])
    for (i, j), v, l in zip(ij, u, t.data):
        travers = np.array([-v[1], v[0]])
        for ecart, haut, dehors, r in ((-.7, 8.74, .12, .012), (-.28, 8.74, .12, .012), (.28, 8.74, .12, .012), (.7, 8.74, .12, .012), (0, 7.45, .16, .022)):
            bouts = []
            for k in (i, j):
                bras = np.array([-avant[k, 1], avant[k, 0]])
                bouts.append(x[k] + avant[k] * dehors + bras * ecart * (1 if bras @ travers >= 0 else -1))
            q = bouts[0] + (bouts[1] - bouts[0]) * s[:, None]
            h = z[i] + haut + (z[j] - z[i]) * s - .08 * l * s * (1 - s)
            cote = [(q + travers * (a * r), h + b * r) for a, b in rond]
            for k in range(3):
                (p0, h0), (p1, h1) = cote[k], cote[(k + 1) % 3]
                m = rond[k] + rond[(k + 1) % 3]
                m = np.r_[travers * m[0], m[1]] / np.hypot(*m)
                R.ruban(tas, "Monument", [p0, p1], [h0, h1], m, s * l, (0, r), (9, 9, 9, 255))
    tas.ecrire()
    return cap, float(t.data.sum())


def panneaux(liste, passages, libre):
    """Panneaux au bord droit de la voie, tournés vers qui arrive. Relevé : les passages piétons et les sens uniques (BD carto).
    Déduit : un stop là où une petite rue débouche sur un grand axe."""
    r = []

    def ajouter(nom, x, face, loin=3.):
        if libre(x) and all(np.hypot(*(x - y[1])) > loin for y in r):
            r.append((nom, x, np.arctan2(face[1], face[0])))

    grands = cKDTree(np.concatenate([p for classe, p, *_ in liste if classe in ("PRIMAIRE", "SECONDAIRE", "EXPRESS")]))
    demi = np.concatenate([(g + d) / 2 for classe, p, n, g, d, *_ in liste if classe in ("PRIMAIRE", "SECONDAIRE", "EXPRESS")])
    axe, large = cKDTree(np.concatenate([q[1] for q in liste])), np.concatenate([np.c_[q[2], q[3], q[4]] for q in liste])

    g = S.couche("routes")
    voies = []
    for x in g[g.sens.isin(["UNIQUE_NUM", "UNIQUE_INVNUM"])].itertuples():
        c = shapely.get_coordinates(shapely.line_merge(x.geometry))
        voies.append(c if x.sens == "UNIQUE_NUM" else c[::-1])
    entrees = np.array([c[0] for c in voies])
    for c in voies:
        l = shapely.LineString(c)
        if l.length < 25 or np.hypot(*(entrees - c[-1]).T).min() < 3:              # la rue suivante continue dans le même sens
            continue
        x, avant = (shapely.get_coordinates(l.interpolate(l.length - m))[0] for m in (9, 11))
        t = (x - avant) / np.hypot(*(x - avant))
        e, k = axe.query(x)
        if e < 3:
            gauche = np.array([-t[1], t[0]])
            ajouter("panneau_sens_interdit", x + gauche * (large[k, 2 if large[k, :2] @ gauche > 0 else 3] + .7), t)

    v = S.couche("routes")
    ronds = shapely.union_all(v.geometry[v.nature == "ROND_PT"].values)
    for classe, p, n, g, d, *_ in liste:
        if classe not in ("RESIDENTIEL", "TERTIAIRE") or len(p) < 40:
            continue
        for bout, sens, bord in ((-1, 1, d), (0, -1, g)):
            e, k = grands.query(p[bout])
            i = bout - sens * int((demi[k] + 2) / R.PAS)
            if e < 2 and abs(i) < len(p) - 2 and ronds.distance(shapely.Point(p[i])) > 25:          # à un rond-point, on cède : 92b_poser_rue.py
                t = sens * (p[i + 1] - p[i - 1]) / np.hypot(*(p[i + 1] - p[i - 1]))
                ajouter("panneau_stop", p[i] - sens * n[i] * (bord[i] + .7), -t)

    for x, y, tx, ty, g, d, l, _ in passages[passages[:, 4] + passages[:, 5] > 7]:
        t, n = np.array([tx, ty]), np.array([-ty, tx])
        for sens, bord in ((1, d), (-1, g)):
            ajouter("panneau_pietons", np.array([x, y]) - sens * t * (l / 2 + .5) - sens * n * (bord + .7), -sens * t)
    return r


def potelets(passages, centre, libre):
    """Potelets jaunes au bord du trottoir, de part et d'autre des passages piétons du centre-ville, comme sur les photos : déduits."""
    r = []
    for x, y, tx, ty, g, d, l, _ in passages[shapely.contains_xy(centre, *passages[:, :2].T)]:
        t, n = np.array([tx, ty]), np.array([-ty, tx])
        for sens, bord in ((1, g), (-1, d)):
            for s in (-l / 2 - 2., -l / 2 - .5, l / 2 + .5, l / 2 + 2.):
                q = np.array([x, y]) + t * s + sens * n * (bord + .45)
                if libre(q, .5) and all(np.hypot(*(q - z[1])) > .9 for z in r[-40:]):
                    r.append(("potelet_jaune", q, 0.))
    return r


def promenade(liste, front, mer, libre):
    """Bancs et corbeilles du front de mer, tous les 36 m du côté du lagon : déduits."""
    r = []
    for _, p, n, g, d, *_ in liste:
        for i in range(30, len(p) - 10, int(36 / R.PAS)):
            if not front.contains(shapely.Point(p[i])):
                continue
            q = shapely.get_coordinates(shapely.shortest_line(shapely.Point(p[i]), mer))
            vers = q[1] - q[0]
            if not 8 < np.hypot(*vers) < 70:
                continue
            c = np.sign(vers @ n[i])
            x = p[i] + c * n[i] * ((g if c > 0 else d)[i] + 2.6)
            t = np.array([n[i][1], -n[i][0]])
            if libre(x) and libre(x + t * 1.6) and all(np.hypot(*(x - y[1])) > 20 for y in r):
                r += [("banc", x, np.arctan2(*(c * n[i])[::-1]) + np.pi / 2), ("poubelle", x + t * 1.6, 0.)]
    return r


def lumiere(lampes, mats):
    """Éclairement du sol la nuit, une valeur par mètre : les matières le multiplient par la nuit."""
    lum = np.zeros((CARRE, CARRE), "f4")

    def poser(c, H, lux, R):
        d2 = ((np.mgrid[-R:R + 1, -R:R + 1]) ** 2).sum(0)
        tache = lux * (H ** 2 / (d2 + H ** 2)) ** 1.9 * np.clip((R * R - d2) / (.45 * R * R), 0, 1)
        i, j = int(CARRE_Y0 + CARRE - c[1]), int(c[0] - CARRE_X0)
        a0, a1, b0, b1 = max(i - R, 0), min(i + R + 1, CARRE), max(j - R, 0), min(j + R + 1, CARRE)
        lum[a0:a1, b0:b1] += tache[a0 - i + R:a1 - i + R, b0 - j + R:b1 - j + R]

    for x, vers, H in lampes:
        poser(x + vers * (1.6 if H > 6 else 0), H, LUX, 26 if H > 6 else 18)
    for x in mats:
        poser(x[:2], x[4], 22., 60)
    Image.fromarray((np.sqrt(np.clip(lum / 32, 0, 1)) * 255).round().astype("u1")).convert("RGB").save(PRODUITS / "unreal" / "sol" / "T_Lampes.png")


def main():
    noms = [o["nom"] for o in json.loads(OBJETS.read_text(encoding="utf-8"))["objets"]]
    dim = {o["nom"]: o["dimensions_m"] for o in json.loads(OBJETS.read_text(encoding="utf-8"))["objets"]}
    rng = np.random.default_rng(790)
    sol = Sol()
    z0 = S.relief()
    h = np.nan_to_num(np.array(S.lire("hauteur")))
    bati, arbres, routes = np.array(S.lire("bati")) > 0, np.array(S.lire("arbres")) > 0, np.array(S.lire("routes"))
    troncons = list(R.troncons())
    table, bilan = [], {}

    def poser(nom, p, cap, z, large=1., haut=1., teinte=None):
        """cap : direction de l'avant, en radians depuis l'est, vers le nord."""
        table.append((noms.index(nom), 100 * (p[0] - ORIGINE[0]), 100 * (ORIGINE[1] - p[1]), 100 * z, -np.degrees(cap), large, haut, rng.uniform(0, .999) if teinte is None else teinte))
        bilan[nom] = bilan.get(nom, 0) + 1

    port = Q.lire()
    # Escalier et massifs devant la mairie : à hauteur de voiture, mais les photos y montrent des marches et des buissons
    M = importlib.import_module("80_monuments")
    jardin = S.dessiner([shapely.Polygon([M.MAIRIE + a * M.LONG + o * np.array([-M.LONG[1], M.LONG[0]]) for a, o in ((-14, -12), (14, -12), (14, -30), (-14, -30))])]) > 0
    if sol.ponts is not None:                                   # sur un pont, la hauteur se compte depuis le tablier
        i, j = np.divmod(sol.ponts["maille"], S.N)
        h[i, j] = np.where(h[i, j] > .5, np.maximum(h[i, j] - (sol.ponts["z"] - z0[i, j]), 0), 0)
        z0 = np.array(z0)
        z0[i, j] = sol.ponts["z"]
    p, a, haut = vehicules(np.where((z0 > .2) & ~port["masque"], h, 0), bati, arbres | jardin, routes, np.array(S.lire("couleur_mesuree"), "f4"), troncons)
    a, roule = orienter(p, a, troncons)
    quel = np.array([modele_de(k, rng) for k in haut])
    taille = lambda: np.array([(dim[x][0], dim[x][2] - .2) for x in quel]).T
    g = S.couche("constructions_lineaires")
    clotures = shapely.get_parts(g[g.sous_categorie.isin(["MUR", "CLOTURE", "HAIE", "MUR_SOUTENEMENT"])].geometry.values)
    p, hors, bilan["vehicules_ecartes_d_une_cloture"] = hors_des_lignes(p, a, *taille(), clotures)
    bordures = shapely.get_parts(shapely.from_wkb((S.SORTIE / "bordures.wkb").read_bytes()))
    range_, seule_bordure, bilan["vehicules_ecartes_d_une_bordure"] = hors_des_lignes(p, a, taille()[0], taille()[1] - .2, np.concatenate([clotures, bordures]), .6, 1.8)
    p[seule_bordure] = range_[seule_bordure]                # sinon elle est vraiment garée à cheval, comme il s'en voit
    bilan["vehicules_a_cheval"] = int((~seule_bordure).sum())
    z = np.load(S.SORTIE / "passages.npy")                  # sur un passage piéton, elle avance ou recule de quelques mètres : déduit
    zebres = shapely.linestrings(np.stack([z[:, :2] + np.c_[-z[:, 3], z[:, 2]] * z[:, 4:5], z[:, :2] - np.c_[-z[:, 3], z[:, 2]] * z[:, 5:6]], 1))
    range_, seule, bilan["vehicules_ecartes_d_un_passage"] = hors_des_lignes(p, a, taille()[0] + 3.4, taille()[1] - .2, zebres, 5.4, 0)
    p[seule] = range_[seule]
    bilan["vehicules_en_travers_d_une_cloture_retires"] = int((~hors).sum())
    cheval = ~seule_bordure & (quel == "camion")                                      # à cheval sur la bordure, un camion penche : il s'en voit peu
    bilan["camions_a_cheval_retires"] = int((hors & cheval).sum())
    hors = hors & ~cheval
    p, a, quel, roule = p[hors], a[hors], quel[hors], roule[hors]
    quel[~sans_chevauchement(p, a, *taille()) & (quel == "camion")] = "fourgon"          # un camion de 7,5 m ne tient pas partout où le laser a vu haut
    garde = sans_chevauchement(p, a, *taille())
    bilan["vehicules_superposes_retires"] = int((~garde).sum())
    p, a, quel, roule = p[garde], a[garde], quel[garde], roule[garde]
    # Les roues suivent la rue. Sur un talus trop raide, ce que le laser a vu n'est pas une voiture garée.
    d = np.c_[np.cos(a), np.sin(a)]
    quatre = np.stack([sol(p + s * v) for v in (1.3 * d, .8 * np.c_[-d[:, 1], d[:, 0]]) for s in (1, -1)])
    long, travers = (quatre[0] - quatre[1]) / 2.6, (quatre[2] - quatre[3]) / 1.6
    # Sur neuf points de son emprise, le sol doit rester plan : sinon elle chevauche un muret ou une marche
    neuf = np.stack([sol(p + x * d + y * np.c_[-d[:, 1], d[:, 0]]) - (x * long + y * travers) for x in (-2., 0, 2.) for y in (-.8, 0, .8)])
    creux = importlib.import_module("60_preparer_unreal").fosses()
    tient = (np.ptp(neuf, 0) < .32) & (np.abs(long) < .25) & (np.abs(travers) < .13) & ~(shapely.contains_xy(creux, *p.T) & (np.abs(travers) > .08))
    boites = emprises(p, a, *taille())
    tient &= ~shapely.intersects(boites, creux.buffer(1)) | shapely.within(boites, creux.buffer(-.2))       # à cheval sur un mur de la trémie
    montee = (long[:, None] * d + travers[:, None] * np.c_[-d[:, 1], d[:, 0]])[tient]
    p, a, quel, roule, z = p[tient], a[tient], quel[tient], roule[tient], quatre.mean(0)[tient]
    bilan["vehicules_ecartes_sur_talus"] = int((~tient).sum())
    pentes = []
    for x, c, nom, v, m in zip(p, a, quel, z, montee):
        if np.isfinite(v):
            poser(nom, x, c, v)
            pentes.append((m[0], -m[1]))                        # Unreal : Y vers le sud
    bilan["vehicules_releves"], bilan["dont_dans_le_sens_de_la_rue"] = len(p), int(roule.sum())

    # Ni une voiture dans la trémie, ni le tablier d'un pont ne sont des bateaux
    sec = shapely.union_all([creux, shapely.from_wkb((S.SORTIE / "chaussee.wkb").read_bytes()).buffer(1)])
    tablier = cKDTree(np.c_[S.CARRE_X0 + (sol.ponts["maille"] % S.N + .5) * S.PAS, S.CARRE_Y0 + S.CARRE - (sol.ponts["maille"] // S.N + .5) * S.PAS] if sol.ponts is not None else np.zeros((1, 2)))
    b = [x for x in port["navires"] if not sec.contains(shapely.Point(x[:2])) and tablier.query(x[:2])[0] > 4]
    bilan["ponts_et_tremie_pris_pour_des_navires"] = len(port["navires"]) - len(b)
    bilan["taches_prises_pour_des_bateaux"] = len(b)                # 94b_jardin_poser.py les revoit une à une et pose les vrais

    # Une pile : la même boîte répétée. La hauteur mesurée dit s'il s'agit de boîtes hautes (2,90 m) ou normales (2,59 m)
    sols = sol(port["boites"][:, :2])
    for (e, n, c, L, etages, z), s in zip(port["boites"], sols):
        nom, compagnie = "conteneur_40" if L > 10 else "conteneur_20", rng.uniform(0, .999)
        for k in range(int(etages)):
            teinte = compagnie if rng.uniform() < .35 else None
            poser(nom, (e, n), c + rng.integers(0, 2) * np.pi, s + k * z / etages, 1., z / etages / dim[nom][1], teinte)
    for e, n, c, L, z in port["grues"]:
        poser("grue_quai", (e, n), c, sol(np.array([[e, n]]))[0], np.clip(L / 32., .9, 1.5), np.clip(z / 34., .9, 1.7))
    for e, n, _, _, z in port["mats"]:
        poser("lampadaire_double", (e, n), rng.uniform(0, np.pi), sol(np.array([[e, n]]))[0], 1.7, z / dim["lampadaire_double"][1])
    bilan |= {"piles_de_conteneurs": len(port["boites"]), "grues_relevees": len(port["grues"]), "mats_d_eclairage_releves": len(port["mats"])}

    lampes = lampadaires(troncons, bati, routes, p)
    pomare, contour = R.pomare(), shapely.from_wkb((S.SORTIE / "chaussee.wkb").read_bytes())
    bandes = R.terre_pleins(contour)
    T = importlib.import_module("91_trottoirs")
    pieds = T.instances("arbres")[1][T.troncs()[0] > 0]                 # les arbres tels que plantés : 76b_degager.py a pu bouger le pied de deux mètres
    milieu = lanternes(bandes[shapely.within(bandes, pomare) & (shapely.length(bandes) > 40)], pieds)
    axes = [(x, v, "PRIMAIRE") for x, v, _ in lanternes(bandes[~shapely.within(bandes, pomare) & (shapely.length(bandes) > 120)], pieds, 35)]
    pres = cKDTree(np.array([x for x, *_ in milieu + axes]))
    lampes = [l for l in lampes if pres.query(l[0])[0] > 20] + milieu + axes                # là où le terre-plein est éclairé, le trottoir ne l'est pas deux fois
    genres = ["lanterne_double" if pomare.contains(shapely.Point(x)) else "lampadaire_double" if k >= len(lampes) - len(axes) else "lampadaire" if classe != "RESIDENTIEL" else "poteau_beton" for k, (x, _, classe) in enumerate(lampes)]
    pied = np.min([sol(np.array([x for x, *_ in lampes]) + d) for d in ((.2, 0), (-.2, 0), (0, .2), (0, -.2))], 0)      # sur une pente, le bas du socle touche partout
    cap = np.array([np.arctan2(vers[1], vers[0]) for _, vers, _ in lampes])
    k = np.array(genres) == "poteau_beton"
    cap[k], longueur = cables(np.array([x for x, *_ in lampes])[k], pied[k], bati)
    for (x, *_), nom, c, z in zip(lampes, genres, cap, pied):
        poser(nom, x, c, z)
    bilan |= {"lampadaires_deduits": len(lampes), "lignes_aeriennes_deduites_km": round(longueur / 1000, 1)}

    pris = cKDTree(np.concatenate([p[:, :2], [x[0] for x in lampes]]))

    def libre(x, large=1.2):
        i, j = carte(x)
        return 4 < i < S.N - 4 and 4 < j < S.N - 4 and not bati[i - 1:i + 2, j - 1:j + 2].any() and routes[i, j] < 2 and z0[i, j] > .4 and pris.query(x)[0] > large
    mer, ranger = shapely.union_all(shapely.force_2d(S.couche("rivage").geometry.values)), R.HorsRue()
    passages, centre = np.load(S.SORTIE / "passages.npy"), S.quartiers()["centre"]
    for nom, x, cap in panneaux(troncons, passages, libre) + promenade(troncons, pomare, mer, libre) + potelets(passages, centre, libre) + barrieres(contour, pomare, mer, passages, libre):
        x = ranger(x, cloture=nom.startswith("panneau"))
        if x is not None:
            poser(nom, x, cap, sol(x[None])[0])
    bilan["objets_de_rue"] = dict(ranger.compte)

    arrets = S.couche("arrets_bus")
    axe = np.concatenate([np.c_[q[1], q[2], q[3], q[4]] for q in troncons])
    for x in shapely.get_coordinates(arrets[arrets.abribus_proximite == "oui"].geometry.values):
        k = np.hypot(*(axe[:, :2] - x).T).argmin()
        c = np.sign(np.dot(x - axe[k, :2], axe[k, 2:4])) or 1.
        q = axe[k, :2] + c * axe[k, 2:4] * (axe[k, 4 if c > 0 else 5] + 1.6)
        q = ranger(q, 1.6, 9.)
        if q is None:
            continue
        i, j = carte(q)
        if not bati[i - 2:i + 3, j - 2:j + 3].any():
            poser("abribus", q, np.arctan2(*(-c * axe[k, 2:4])[::-1]) + np.pi / 2, sol(q[None])[0])
    for _, x in S.couche("balisage").iterrows():
        nom = {"BABORD": "balise_babord", "TRIBORD": "balise_tribord", "CARDINALE NORD": "bouee_cardinale"}.get(x.Marque)
        if nom:
            poser(nom, (x.geometry.x, x.geometry.y), 0., 0.)

    t = np.array(table, "f8")
    assert np.isfinite(t).all(), "objet hors du relief"
    q = np.zeros(len(t), P.T_INSTANCE)
    for i, c in enumerate(("modele", "x", "y", "z", "lacet", "large", "haut", "teinte")):
        q[c] = t[:, i]
    P.ecrire_instances("mobilier", [(f"Objets/SM_{n}", 0. if n in ("ferry", "cargo", "voilier", "catamaran", "conteneur_20", "conteneur_40", "grue_quai") else 2500.) for n in noms], q, np.r_[np.array(pentes), np.zeros((len(q) - len(pentes), 2))])
    (P.DONNEES_UE / "instances_circulation.bin").unlink(missing_ok=True)          # 88_vie.py la refait ; l'ancienne y remettrait des voitures en double

    autres = importlib.import_module("83_mobilier_osm").lampes(np.array([x[0] for x in lampes]))          # posés par 83, dans leur propre fichier
    lumiere([(x, vers, 7.3 if nom == "lanterne_double" else 7.5) for (x, vers, _), nom in zip(lampes, genres)] + [(x, v, 7.5) for x, v in zip(*autres)], port["mats"])
    (RAPPORTS / "mobilier.json").write_text(json.dumps(bilan, indent=1, ensure_ascii=False), encoding="utf-8")
    print(json.dumps(bilan, ensure_ascii=False))
    np.savez(S.SORTIE / "mobilier.npz", autos=np.c_[p, a], bateaux=b, lampes=np.array([x[0] for x in lampes]))


if __name__ == "__main__":
    main()
