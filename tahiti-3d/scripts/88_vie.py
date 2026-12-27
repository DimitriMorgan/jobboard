"""Circulation : voies, virages, priorités, et voitures qui roulent. Tout est déduit, rien n'est un relevé de trafic. Les passants : 90_personnages.py et 91_trottoirs.py.

rues      : voies tracées sur les axes et les largeurs de la BD carto, conduite à droite, conflits entre trajectoires. Les voitures relevées en 2015 au milieu d'une voie
            quittent instances_mobilier.bin pour instances_circulation.bin : l'application les fait rouler, ou les laisse posées si la vie est coupée.
modeles   : véhicules de 77_objets.py séparés de leurs roues.
controler : relit vie.bin ; trajectoires contre chaussée, bâtiments, eau et altitude du sol.
Sorties : Donnees/vie.bin (format : ecrire()), Donnees/instances_circulation.bin, produits/modeles/vie/, docs/rapports/vie.json
À lancer après 78, 79 et 83. Usage : python scripts/88_vie.py [rues] [modeles] [controler]      sans argument : tout
"""
import importlib
import json
import struct
import sys
from collections import Counter

import geopandas as gpd
import numba
import numpy as np
import shapely
from scipy import ndimage as ndi
from scipy.sparse import coo_matrix
from scipy.sparse.csgraph import connected_components
from scipy.spatial import cKDTree

from commun import CARRE, CARRE_X0, CARRE_Y0, COUCHES, CRS_TRAVAIL, ORIGINE, PRODUITS, PROJET_UE, RAPPORTS, en_metres
from maillage import Sol, _altitudes_rangees, _ranger, ecrire_glb, lire_glb

S = importlib.import_module("36_sol")
COIN = np.array([CARRE_X0, CARRE_Y0], "f8")

# ---------------------------------------------------------------- rues
RANG = {"RESIDENTIEL": 1, "TERTIAIRE": 2, "SECONDAIRE": 3, "PRIMAIRE": 4, "EXPRESS": 5}                      # qui passe d'abord
VITESSE = {"RESIDENTIEL": 30, "TERTIAIRE": 38, "SECONDAIRE": 45, "PRIMAIRE": 50, "EXPRESS": 60}              # km/h
AU_DELA = 700.                  # m hors du carré : les voitures y sortent de la vue
VOIE = 3.0                      # m : largeur au moins d'une voie, quand il y en a plusieurs par sens
ETROITE = 5.0                   # m : en dessous, deux voitures ne se croisent pas
GABARIT = 2.0                   # m entre les axes de deux trajectoires : plus près, une seule voiture à la fois
LARGEUR_DEUX = 2.5              # m entre deux voies qui se longent : en dessous, elles s'écartent si la chaussée le permet
TRAVERS = 3.0                   # m : même chose quand elles se croisent, car une voiture qui tourne dépasse de sa trajectoire par les coins
LATERAL = 2.0                   # m/s² : accélération admise dans un virage
FREINE = 1.6                    # m/s²
PAS_VOIE, PAS_VIRAGE = 2., 1.   # m entre deux points écrits
PASSAGE = 1.1                   # m : une voiture relevée à moins de cette distance d'une trajectoire gêne celles qui roulent
IMPASSE = 8.                     # m : une impasse plus courte ferme, le camion (7,5 m) n'y tient pas


def cumul(p):
    return np.r_[0, np.cumsum(np.hypot(*np.diff(p[:, :2], axis=0).T))]


def reechantillonner(p, pas, *colonnes):
    """Points à intervalle égal, `pas` au plus ; les colonnes suivent."""
    s = cumul(p)
    x = np.linspace(0, s[-1], max(2, int(np.ceil(s[-1] / pas - 1e-6)) + 1))
    return np.stack([np.interp(x, s, p[:, i]) for i in range(p.shape[1])], 1), *(np.interp(x, s, c) for c in colonnes)


def tangentes(p):
    t = np.gradient(p[:, :2], axis=0)
    return t / np.maximum(np.hypot(*t.T), 1e-9)[:, None]


def a_gauche(t):
    return np.stack([-t[..., 1], t[..., 0]], -1)


def axes():
    """Rues de la BD carto en mètres depuis le coin du carré : dicts p (n x 2), h (altitude relevée), g, d (largeurs), classe, sens (1, -1, 0), lieu (AU_SOL, PASS_SUP, TUNNEL)."""
    g = S.couche("routes", altitude=True)
    t, r = np.load(S.SORTIE / "troncons.npz"), []
    debut, k = np.r_[0, t["fin"]], 0
    signe = {"UNIQUE_NUM": 1, "UNIQUE_INVNUM": -1}
    for classe, sens, lieu, geo in zip(g.classement.fillna("INDETERMINE"), g.sens, g.position_sol, g.geometry):
        for l in shapely.get_parts(geo):
            if l.length < 1:
                continue
            if lieu == "TUNNEL":                                 # 36_sol.py ne le dessine pas : la rue reprend de l'autre côté, à la même largeur
                q = np.c_[shapely.get_coordinates(l), np.full((shapely.get_num_coordinates(l), 2), 3.6)]
            else:
                q, k = t["points"][debut[k]:debut[k + 1]], k + 1
                assert np.hypot(*(q[0, :2] - shapely.get_coordinates(l)[0])) < .01, "troncons.npz ne suit plus la couche des routes : relancer 36_sol.py"
            if classe in RANG:
                c = shapely.get_coordinates(l, include_z=True)
                r.append({"p": q[:, :2] - COIN, "h": np.interp(cumul(q), cumul(c), c[:, 2]), "g": q[:, 2], "d": q[:, 3], "classe": classe, "sens": signe.get(sens, 0), "lieu": lieu})
    # Au-delà du carré, les grandes rues continuent : une voiture n'y disparaît pas au bord
    boite = shapely.box(*(COIN - AU_DELA), *(COIN + CARRE + AU_DELA))
    v = gpd.read_file(COUCHES, layer="routes", bbox=gpd.GeoSeries([boite], crs=CRS_TRAVAIL), columns=["classement", "position_sol", "sens"]).to_crs(CRS_TRAVAIL)
    v["altitudes"] = [[shapely.get_coordinates(l, include_z=True)[:, 2] for l in shapely.get_parts(x)] for x in v.geometry.values]
    v = v[v.classement.isin([c for c in RANG if c != "RESIDENTIEL"]) & ~v.intersects(S.CARRE_BOITE)]
    for classe, sens, lieu, geo, h in zip(v.classement, v.sens, v.position_sol, shapely.force_2d(v.geometry.values), v.altitudes):
        for l, z in zip(shapely.get_parts(geo), h):
            if l.length > 1:
                p = shapely.get_coordinates(l) - COIN
                w = np.full(len(p), S.DEMI_LARGEUR[classe])
                r.append({"p": p, "h": z, "g": w, "d": w, "classe": classe, "sens": signe.get(sens, 0), "lieu": lieu})
    return r


def troncons_noues(liste):
    """Coupe les axes là où ils se croisent ou se touchent, à la même altitude. Rend les arêtes (dicts, avec a et b) et les noeuds."""
    lignes = np.array([shapely.LineString(x["p"]) for x in liste])
    abscisses = [cumul(x["p"]) for x in liste]
    haut = lambda k, q: np.interp(shapely.line_locate_point(lignes[k], q), abscisses[k], liste[k]["h"])
    arbre = shapely.STRtree(lignes)
    i, j = arbre.query(lignes, predicate="dwithin", distance=.3)
    coupes = [[] for _ in liste]
    for a, b in zip(i, j):
        if a == b or "TUNNEL" in (liste[a]["lieu"], liste[b]["lieu"]):
            continue
        bouts = [q for q in shapely.get_point(lignes[b], [0, -1]) if shapely.distance(lignes[a], q) < .3]                  # un bout de l'autre posé sur celle-ci
        croise = list(shapely.points(shapely.get_coordinates(shapely.intersection(lignes[a], lignes[b]))))
        coupes[a] += [shapely.line_locate_point(lignes[a], q) for q in bouts + croise if abs(haut(a, q) - haut(b, q)) < 2]
    aretes = []
    for x, l, c, s in zip(liste, lignes, coupes, abscisses):
        c = np.array(sorted(v for v in c if 1. < v < l.length - 1.))
        c = c[np.r_[True, np.diff(c) > 1.]] if len(c) else c
        for u, v in zip(np.r_[0, c], np.r_[c, s[-1]]):
            m = np.r_[u, s[(s > u + .05) & (s < v - .05)], v]
            aretes.append(x | {"p": np.stack([np.interp(m, s, x["p"][:, k]) for k in (0, 1)], 1)} | {k: np.interp(m, s, x[k]) for k in "hgd"})
    bouts = np.concatenate([[[*x["p"][0], x["h"][0] / 2], [*x["p"][-1], x["h"][-1] / 2]] for x in aretes])                 # deux bouts au même endroit, l'un sur le pont : deux noeuds
    paires = cKDTree(bouts).query_pairs(1.2, output_type="ndarray")
    n, rang = connected_components(coo_matrix((np.ones(len(paires)), paires.T), (len(bouts), len(bouts))), directed=False)
    noeuds = np.stack([ndi.mean(bouts[:, k], rang, np.arange(n)) for k in (0, 1)], 1)
    r, vus = [], {}
    for x, (a, b) in zip(aretes, rang.reshape(-1, 2)):
        L = cumul(x["p"])[-1]
        if a == b and L < 25:
            continue
        x["p"] = x["p"].copy()
        x["p"][0], x["p"][-1] = noeuds[a], noeuds[b]
        jumelle = [y for y in vus.get((min(a, b), max(a, b)), []) if abs(cumul(y["p"])[-1] - L) < 1 and shapely.hausdorff_distance(shapely.LineString(y["p"]), shapely.LineString(x["p"])) < 1.5]
        if jumelle:                                              # la BD carto porte quelques tronçons en double
            continue
        vus.setdefault((min(a, b), max(a, b)), []).append(x)
        r.append(x | {"a": int(a), "b": int(b)})
    return r, noeuds


def orienter(aretes):
    """Sens de chaque rue. La BD carto le donne rarement, et note « double » bien des chaussées séparées. Conduite à droite : de plusieurs chaussées côte à côte,
    celles de la moitié droite s'éloignent ; un îlot ou un rond-point se contourne en le gardant à sa gauche."""
    lignes = np.array([shapely.LineString(x["p"]) for x in aretes])
    arbre, sur = shapely.STRtree(lignes), np.array([x["lieu"] != "TUNNEL" for x in aretes])
    grande = np.array([x["classe"] != "RESIDENTIEL" for x in aretes])

    def cote_a_cote(k, m, t, cote):
        """Combien de chaussées parallèles de ce côté, chacune à moins de 16 m de la précédente."""
        n, o = cote * a_gauche(t), m
        for total in range(4):
            rayon = shapely.LineString([o + n * .8, o + n * 16])
            r = []
            for j in arbre.query(rayon, predicate="intersects"):
                if j != k and grande[j]:
                    q = shapely.get_coordinates(shapely.intersection(rayon, lignes[j]))[0]
                    u = lignes[j].project(shapely.Point(q))
                    v = np.diff([lignes[j].interpolate(max(u + e, 0)).coords[0] for e in (-1, 1)], axis=0)[0]
                    if abs(v @ t) > .93 * np.hypot(*v):
                        r.append((np.hypot(*(q - o)), *q))
            if not r:
                return total
            o = np.array(min(r)[1:])
        return 4

    bilan = {"contredits": 0, "cote_a_cote": 0, "ilots": 0, "ronds": 0}
    for x in aretes:
        x["rond"], x["dit"] = False, x["sens"]
    for k, x in enumerate(aretes):
        if not grande[k]:
            continue
        l, voix = lignes[k], []
        for u in np.arange(min(4, l.length / 2), l.length, 8):
            a, m, b = (np.array(l.interpolate(np.clip(u + e, 0, l.length)).coords[0]) for e in (-1, 0, 1))
            t = (b - a) / np.hypot(*(b - a))
            voix.append(np.sign(cote_a_cote(k, m, t, 1) - cote_a_cote(k, m, t, -1)))
        if abs(np.mean(voix)) > .5:
            sens = int(np.sign(np.mean(voix)))
            bilan["contredits"] += int(x["dit"] not in (0, sens))
            bilan["cote_a_cote"] += 1
            x["sens"] = sens
        elif not sur[k]:
            x["sens"] = 0
    faces = shapely.get_parts(shapely.polygonize(lignes[sur]))
    aire, tour = shapely.area(faces), shapely.length(faces)
    rond = (4 * np.pi * aire / tour ** 2 > .86) & (aire < 4500) & (aire > 60)
    for f, tourne in [(f, True) for f in faces[rond]] + [(f, False) for f in faces[~rond & (aire < 260)]]:
        bord = shapely.orient_polygons(f).exterior                                      # la face est à gauche quand on suit son contour
        for k in arbre.query(f.exterior, predicate="dwithin", distance=.1):
            x, l = aretes[k], lignes[k]
            if bord.distance(l.interpolate(.5, normalized=True)) > .3 or bord.distance(l.interpolate(.25, normalized=True)) > .3:
                continue
            u, v = (bord.project(l.interpolate(l.length / 2 + d)) for d in (-.5, .5))
            sens = 1 if (v - u + bord.length / 2) % bord.length > bord.length / 2 else -1
            if tourne:
                x["sens"], x["rond"] = sens, True
                bilan["ronds"] += 1
            elif not x["sens"] and grande[k]:
                x["sens"] = sens
                bilan["ilots"] += 1
    # Une rue qui prolonge un sens unique, sans carrefour entre les deux, l'est aussi : les tunnels de la trémie, une bretelle en plusieurs morceaux
    au_noeud = {}
    for k, x in enumerate(aretes):
        for n in (x["a"], x["b"]):
            au_noeud.setdefault(n, []).append(k)
    file = [k for k, x in enumerate(aretes) if x["sens"]]
    while file:
        k = file.pop()
        for n in (aretes[k]["a"], aretes[k]["b"]):
            autres = [j for j in au_noeud[n] if j != k]
            if len(autres) == 1 and not aretes[autres[0]]["sens"] and grande[autres[0]]:
                j = autres[0]
                sort = (aretes[k]["b"] == n) == (aretes[k]["sens"] > 0)                    # le sens unique arrive à ce noeud
                aretes[j]["sens"] = (1 if aretes[j]["a"] == n else -1) * (1 if sort else -1)
                file.append(j)
    return bilan


def raccord(p0, t0, p1, t1):
    """Trajectoire d'une voie à la suivante : droite, arc, droite quand les deux axes se coupent devant ; sinon une courbe douce. Rend les points et le plus petit rayon."""
    croix, d = t0[0] * t1[1] - t0[1] * t1[0], p1 - p0
    L = np.hypot(*d)
    angle = np.arctan2(croix, t0 @ t1)
    if abs(angle) > .12:
        a, b = (d[0] * t1[1] - d[1] * t1[0]) / croix, (t0[0] * d[1] - t0[1] * d[0]) / croix            # p0 + a t0 = p1 - b t1
        if a > .3 and b > .3:
            T = min(a, b)
            R = T / np.tan(abs(angle) / 2)
            c = p0 + t0 * (a - T) + a_gauche(t0) * np.sign(angle) * R
            u = np.linspace(0, abs(angle), max(int(np.ceil(R * abs(angle) / .5)), 4) + 1)
            arc = c + R * (-np.sign(angle) * a_gauche(t0) * np.cos(u)[:, None] + t0 * np.sin(u)[:, None])
            q = np.concatenate([[p0], arc, [p1]])
            return q[np.r_[True, np.hypot(*np.diff(q, axis=0).T) > .02]], R
    u = np.linspace(0, 1, max(int(L / .5), 6) + 1)[:, None]
    h = L * .42 if abs(angle) < 1.2 else L * .6
    q = (1 - u) ** 3 * p0 + 3 * (1 - u) ** 2 * u * (p0 + h * t0) + 3 * (1 - u) * u ** 2 * (p1 - h * t1) + u ** 3 * p1
    return q, rayon(q).min()


def rayon(q, sur=2.5):
    """Rayon de courbure en chaque point, lu sur `sur` mètres de part et d'autre."""
    s = cumul(q)
    if s[-1] < 1:
        return np.full(len(q), 1e3)
    v = np.unwrap(np.arctan2(*tangentes(q).T[::-1]))
    a, b = np.clip(s - sur, 0, s[-1]), np.clip(s + sur, 0, s[-1])
    return (b - a) / np.maximum(np.abs(np.interp(b, s, v) - np.interp(a, s, v)), 1e-3)


def rentrer(milieu, ecart):
    """Rapproche une voie du milieu de la rue là où elle serrerait le bord de la chaussée à moins de 1,05 m, une demi-voiture ; à moins de 70 cm si la rue est trop étroite."""
    n = a_gauche(tangentes(milieu))
    part = np.zeros(len(milieu))
    for jeu in (-.7, -1.05):
        for f in (0., .3, .5, .65, .8, .9, 1.):
            part = np.where(dans_la_chaussee(milieu + n * (f * ecart)[:, None], jeu), max(f, .01), part)
    if part.min() == 1 or part.max() == 0:
        return ecart
    return ecart * ndi.gaussian_filter1d(ndi.minimum_filter1d(np.where(part == 0, 1, part), 9, mode="nearest"), 5, mode="nearest")


def dessiner_voies(aretes):
    """Ajoute à chaque rue son milieu lissé et ses voies : (sens, rang depuis la droite, écart au milieu vers la gauche du tracé)."""
    lisse = lambda c, k: ndi.gaussian_filter1d(ndi.median_filter(c, 21, mode="nearest"), k, mode="nearest")
    lignes = np.array([shapely.LineString(x["p"]) for x in aretes])
    arbre = shapely.STRtree(lignes)
    for k, x in enumerate(aretes):
        p, g, d, x["haut"] = reechantillonner(x["p"], .5, x["g"], x["d"], x["h"])
        # Deux axes sur la même chaussée, sans bord entre eux : chacun sa moitié
        t = tangentes(p)
        for cote, w in ((1, g), (-1, d)):
            rayons = shapely.linestrings(np.stack([p, p + cote * a_gauche(t) * 2 * w[:, None]], 1))
            i, j = arbre.query(rayons, predicate="intersects")
            for a, b in zip(i, j):
                if b != k and aretes[b]["lieu"] == x["lieu"]:
                    q = shapely.get_coordinates(shapely.intersection(rayons[a], lignes[b]))[:1]
                    if len(q) and np.hypot(*(q[0] - p[a])) > .5:
                        s = lignes[b].project(shapely.Point(q[0]))
                        v = np.diff([lignes[b].interpolate(max(s + e, 0)).coords[0] for e in (-1, 1)], axis=0)[0]
                        if abs(v @ t[a]) > .88 * np.hypot(*v):
                            w[a] = min(w[a], np.hypot(*(q[0] - p[a])) / 2)
        if len(p) > 4:                                          # le relevé a un point tous les 10 m : ses angles s'arrondissent, les bouts ne bougent pas
            corde = p[:1] + (p[-1:] - p[:1]) * np.linspace(0, 1, len(p))[:, None]
            p = corde + ndi.gaussian_filter1d(np.concatenate([-(p - corde)[:0:-1], p - corde, -(p - corde)[-2::-1]]), 5, axis=0)[len(p) - 1:2 * len(p) - 1]
        g, d = lisse(g, 8), lisse(d, 8)
        w = g + d
        x["w"] = float(np.median(w))
        w = np.clip(w, .8 * x["w"], 1.2 * x["w"])
        x["milieu"] = p + a_gauche(tangentes(p)) * ((g - d) / 2)[:, None]
        x["etroite"] = not x["sens"] and x["w"] < ETROITE
        if x["sens"]:
            n = 1 if x["rond"] else int(np.clip(x["w"] / VOIE, 1, 3))
            voies = [(x["sens"], k, x["sens"] * (-w / 2 + (k + .5) * w / n)) for k in range(n)]
        elif x["etroite"]:
            voies = [(1, 0, 0 * w), (-1, 0, 0 * w)]
        else:
            n = 2 if x["w"] / 2 >= 2 * VOIE else 1
            voies = [(s, k, -s * (np.minimum(w / 2 - 1.1, 1.9) if n == 1 else w / 2 * (.75 - .5 * k))) for s in (1, -1) for k in range(n)]
        x["voies"] = voies
        x["s"] = cumul(x["milieu"])
        x["lignes"] = [x["milieu"] + a_gauche(tangentes(x["milieu"])) * rentrer(x["milieu"], v[2])[:, None] for v in voies]
        x["demi"] = float(max(np.abs(np.median(v[2])) for v in voies) + 1.)
        x["long"] = cumul(x["milieu"])[-1]


def ecarter(aretes):
    """Deux rues à sens unique se rejoignent souvent en un point dans la BD carto (entrée et sortie d'un rond-point) : leurs voies s'y frôlent. Chacune se pousse de son côté, sans quitter la chaussée."""
    rang = [(k, i) for k, x in enumerate(aretes) if not x["etroite"] and x["lieu"] != "TUNNEL" for i in range(len(x["voies"]))]
    avant = [aretes[k]["lignes"][i] for k, i in rang]
    qui = np.repeat(np.arange(len(rang)), [len(l) for l in avant])
    p0 = np.concatenate(avant)
    t = np.concatenate([tangentes(l) * aretes[k]["voies"][i][0] for (k, i), l in zip(rang, avant)])
    n, z = a_gauche(t), np.concatenate([np.interp(np.linspace(0, 1, len(l)), np.linspace(0, 1, len(aretes[k]["haut"])), aretes[k]["haut"]) for (k, i), l in zip(rang, avant)])
    decale = np.zeros(len(p0))
    for _ in range(12):
        p = p0 + n * decale[:, None]
        a, b = cKDTree(p).query_pairs(LARGEUR_DEUX, output_type="ndarray").T
        a, b = np.r_[a, b], np.r_[b, a]
        d = p[b] - p[a]
        cote, contre = (d * n[a]).sum(1), (t[a] * t[b]).sum(1)
        garde = (qui[a] != qui[b]) & (np.abs(contre) > .93) & (np.abs((d * t[a]).sum(1)) < .4) & (np.abs(z[a] - z[b]) < 2) & ((contre > 0) | (cote > -.3))        # à contresens, l'autre passe à gauche
        a, cote, contre = a[garde], cote[garde], contre[garde]
        pousse = np.zeros(len(p))
        np.maximum.at(pousse, a[cote >= 0], (LARGEUR_DEUX - cote)[cote >= 0] / 2)
        moins = np.zeros(len(p))
        np.maximum.at(moins, a[cote < 0], (LARGEUR_DEUX + cote)[cote < 0] / 2)
        if max(pousse.max(), moins.max()) < .05:
            break
        decale += (moins - pousse) * .5
        for u, v in zip(*(np.r_[0, np.nonzero(np.diff(qui))[0] + 1, len(qui)][k:k - 1 or None] for k in (0, 1))):
            if decale[u:v].any():
                decale[u:v] = ndi.gaussian_filter1d(decale[u:v], 3, mode="nearest")
        decale = decale.clip(-1.3, 1.3)
    bouge = 0
    for r, (k, i) in enumerate(rang):
        w = qui == r
        if np.abs(decale[w]).max() < .05:
            continue
        q = p0[w] + n[w] * decale[w][:, None]
        tenu = dans_la_chaussee(q, .3) | ~dans_la_chaussee(p0[w], .3)                 # là où elle sortirait de la chaussée, la voie reste où elle était
        part = ndi.gaussian_filter1d(ndi.minimum_filter1d(tenu.astype("f8"), 9, mode="nearest"), 4, mode="nearest")
        aretes[k]["lignes"][i] = p0[w] + n[w] * (decale[w] * part)[:, None]
        bouge += 1
    return bouge


def reculs(aretes, noeuds):
    """Où s'arrêtent les voies avant chaque carrefour : là où la rue ne touche plus ses voisines, et assez loin pour tourner."""
    au_noeud = [[] for _ in noeuds]
    for k, x in enumerate(aretes):
        au_noeud[x["a"]].append((k, 0))
        au_noeud[x["b"]].append((k, 1))
        x["recul"] = [0., 0.]
    # Le milieu vu depuis ce bout, et sa tangente
    vers = lambda k, b: aretes[k]["milieu"] if b == 0 else aretes[k]["milieu"][::-1]
    for bouts in au_noeud:
        if len(bouts) < 2:
            continue
        couloirs = {}
        for k, b in bouts:
            m = vers(k, b)[:91]
            couloirs[k, b] = shapely.LineString(m).buffer(aretes[k]["demi"], cap_style="flat")
        for k, b in bouts:
            m, h = vers(k, b), aretes[k]["demi"]
            n = min(70, len(m))
            t = a_gauche(tangentes(m[:max(n, 2)]))
            travers = shapely.linestrings(np.stack([m[:n] + h * t[:n], m[:n] - h * t[:n]], 1))
            touche = np.zeros(n, bool)
            for autre, c in couloirs.items():
                if autre != (k, b):
                    touche |= shapely.intersects(travers[:n], c)
            touche[0] = False
            loin = (np.nonzero(touche)[0].max() + 1) * .5 if touche.any() else 0.
            aretes[k]["recul"][b] = max(loin, 1.5 if len(bouts) == 2 else 3.)
    for x in aretes:                                            # rue plus courte que ses deux carrefours
        a, b = x["recul"]
        reste = x["long"] - .8
        if a + b > reste:
            x["recul"] = [a * reste / (a + b), b * reste / (a + b)]
    return au_noeud


def couper(x, i):
    """Trajectoire de la voie i entre les deux carrefours, dans le sens de la marche."""
    s, q = x["s"], x["lignes"][i]
    a, b = x["recul"][0], x["long"] - x["recul"][1]
    k = np.r_[a, s[(s > a + .05) & (s < b - .05)], b]
    q = np.stack([np.interp(k, s, q[:, c]) for c in (0, 1)], 1)
    return q if x["voies"][i][0] > 0 else q[::-1]


def bout_de_voie(x, i, sortie):
    """Position et direction à l'entrée ou à la sortie de la voie i."""
    s, q, sens = x["s"], x["lignes"][i], x["voies"][i][0]
    u = x["long"] - x["recul"][1] if (sens > 0) == sortie else x["recul"][0]
    a, m, b = (np.array([np.interp(v, s, q[:, c]) for c in (0, 1)]) for v in (max(u - .8, 0), u, min(u + .8, x["long"])))
    return m, sens * (b - a) / np.hypot(*(b - a))


def dans_la_chaussee(q, marge):
    """Points à l'intérieur de la chaussée (78_rues.py), à `marge` près ; hors du carré, on ne sait pas : vrai."""
    if marge not in RUE:
        RUE[marge] = shapely.from_wkb((S.SORTIE / "chaussee.wkb").read_bytes()).buffer(marge)
        shapely.prepare(RUE[marge])
    return shapely.contains_xy(RUE[marge], q[:, 0] + COIN[0], q[:, 1] + COIN[1]) | ((q < 1) | (q > CARRE - 1)).any(1)


def sur_la_chaussee(q, marge=.3):
    return bool(dans_la_chaussee(reechantillonner(q, .5)[0], marge).all())


RUE = {}


def dans_un_mur(q):
    """Vrai si le tracé q passe dans un bâtiment : la BD carto y a dessiné une rue que quelque chose couvre."""
    q = reechantillonner(q, .5)[0]
    q = q[((q > 1) & (q < CARRE - 1)).all(1)]
    return bool((np.asarray(S.lire("bati"))[((CARRE - q[:, 1]) / S.PAS).astype(int), (q[:, 0] / S.PAS).astype(int)] > 0).any())


def tourner(aretes, au_noeud):
    """Passages d'une voie à l'autre à chaque carrefour. Une voie se note (rue, rang dans x["voies"])."""
    def essais(bouts, entree, sortie):
        """Passages possibles d'une rue à l'autre : [(voie, voie)], d'après la direction prise et le nombre de voies."""
        (k, b), (j, c) = entree, sortie
        arrive = [i for i, v in enumerate(aretes[k]["voies"]) if (v[0] > 0) == (b == 1)]
        part = [i for i, v in enumerate(aretes[j]["voies"]) if (v[0] > 0) == (c == 0)]
        if not arrive or not part:
            return [], 0.
        t0, t1 = bout_de_voie(aretes[k], arrive[0], True)[1], bout_de_voie(aretes[j], part[0], False)[1]
        angle = np.degrees(np.arctan2(t0[0] * t1[1] - t0[1] * t1[0], t0 @ t1))
        n, m = len(arrive), len(part)                           # rang 0 : la voie de droite
        if angle < -38:
            l = [(0, 0)] if not aretes[k]["rond"] else [(0, i) for i in range(m)]
        elif angle > 38:
            l = [(n - 1, m - 1)]
        elif n >= m:
            l = [(i, min(i, m - 1)) for i in range(n)]
        else:
            l = [(i, i) for i in range(n - 1)] + [(n - 1, i) for i in range(n - 1, m)]
        return [(arrive[u], part[v]) for u, v in l], angle

    # Le recul grandit jusqu'à ce que chaque virage soit assez doux
    actifs = range(len(au_noeud))
    for tour in range(9):
        change = set()
        for n in actifs:
            bouts = au_noeud[n]
            for e in bouts:
                for s in bouts:
                    if e == s:
                        continue
                    l, angle = essais(bouts, e, s)
                    if not l or abs(angle) > 150:
                        continue
                    (k, b), (j, c) = e, s
                    voulu = 6.5 if len(bouts) > 2 else 12.
                    if raccord(*bout_de_voie(aretes[k], l[0][0], True), *bout_de_voie(aretes[j], l[0][1], False))[1] < voulu:
                        for q, z in ((k, b), (j, c)):
                            x = aretes[q]
                            if x["recul"][z] < 13 and x["recul"][0] + x["recul"][1] + 1.6 < x["long"]:
                                x["recul"][z] += .8
                                change |= {x["a"], x["b"]}
        actifs = change
    fermees = {(k, i) for k, x in enumerate(aretes) for i, l in enumerate(x["lignes"]) if x["lieu"] != "TUNNEL" and (dans_un_mur(l) or not sur_la_chaussee(l, .5))}
    r = []
    for n, bouts in enumerate(au_noeud):
        for e in bouts:
            choix = []
            for s in bouts:
                if e == s:
                    continue
                l, angle = essais(bouts, e, s)
                for u, v in l:
                    if (s[0], v) in fermees:
                        continue
                    q, R = raccord(*bout_de_voie(aretes[e[0]], u, True), *bout_de_voie(aretes[s[0]], v, False))
                    choix.append(((e[0], u), (s[0], v), q, R, angle, n))
            sous_terre = lambda c: "TUNNEL" in (aretes[c[0][0]]["lieu"], aretes[c[1][0]]["lieu"])             # la chaussée dessinée s'arrête à la bouche
            choix = [c for c in choix if c[3] > 2.6 and abs(c[4]) < 150 and (sous_terre(c) or sur_la_chaussee(c[2]) and not dans_un_mur(c[2]))]
            doux = [c for c in choix if c[3] > 4.2 and abs(c[4]) < 140]
            arrive = {(e[0], i) for i, v in enumerate(aretes[e[0]]["voies"]) if (v[0] > 0) == (e[1] == 1)}
            for voie in arrive:                                 # faute de virage doux, le moins serré ; faute de virage sur la chaussée, c'est une impasse
                r += [c for c in doux if c[0] == voie] or sorted((c for c in choix if c[0] == voie), key=lambda c: -c[3])[:1]
    return r


# Une trajectoire : p (n x 2, m depuis le coin du carré, à pas égal), z, devers (pente vers la gauche), v (m/s), et ce qu'il faut pour s'y engager
VOIE_, RACCORD_ = 0, 1


class Altitudes:
    """Altitude du sol affiché sous une trajectoire, ou du tablier du pont qu'elle emprunte ; hors du carré, le relief lointain."""

    def __init__(self):
        self.sol = Sol()
        self.ponts, g = self.sol.ponts, PRODUITS / "gltf"
        t = []
        for x in json.loads((g / "terrain.json").read_text(encoding="utf-8"))["tuiles"]:
            if x["fichier"].startswith("horizon"):
                a = lire_glb(g / x["fichier"]) + np.array([x["est"], x["nord"], 0.])
                bas, haut = a[:, :, :2].min(1), a[:, :, :2].max(1)
                t.append(a[(haut > COIN - AU_DELA - 200).all(1) & (bas < COIN + CARRE + AU_DELA + 200).all(1)])
        self.loin, self.bas, self.pas = np.concatenate(t), COIN - AU_DELA - 200, 32.
        self.n = int((CARRE + 2 * AU_DELA + 400) // self.pas) + 1
        case = lambda a: np.clip((a - self.bas) // self.pas, 0, self.n - 1).astype("i8")
        self.rangees = _ranger(case(self.loin[:, :, :2].min(1)), case(self.loin[:, :, :2].max(1)), self.n, self.n)

    def deux(self, p):
        """Altitudes du sol et du tablier (la même hors d'un pont)."""
        q = np.asarray(p, "f8") + COIN
        self.sol.ponts = None
        bas = self.sol(q)
        self.sol.ponts = self.ponts
        haut = self.sol(q)
        vide = np.isnan(bas)
        if vide.any():
            bas[vide] = haut[vide] = _altitudes_rangees(q[vide], self.loin, *self.rangees, *self.bas, self.pas, self.n, self.n)
        return bas, haut

    def suivre(self, p, h):
        """Sol ou tablier, le long d'un tracé serré : le choix qui ne saute pas, et le plus proche de l'altitude h de la BD carto."""
        z = np.stack(self.deux(p))
        if np.nanmax(z[1] - z[0]) < .3:
            return z[1]
        loin = np.maximum(np.abs(z - h) - .8, 0) * .1
        prix, vient = loin[:, 0], []
        for i in range(1, z.shape[1]):
            saut = np.maximum(np.abs(z[:, i][:, None] - z[:, i - 1][None]) - .15 * np.hypot(*(p[i] - p[i - 1])), 0) + prix[None]
            vient.append(saut.argmin(1))
            prix = saut.min(1) + loin[:, i]
        k = [int(prix[1] <= prix[0] + .02)]
        for v in vient[::-1]:
            k.append(v[k[-1]])
        return z[k[::-1], np.arange(z.shape[1])]


def elements(aretes, raccords):
    """Toutes les trajectoires, voies puis raccords, avec leurs suites."""
    r, rang = [], {}
    souterrain = lambda x: x["tunnel"] or x["genre"] == RACCORD_ and (r[x["origine"]]["tunnel"] or r[x["suite"][0]]["tunnel"])
    for k, x in enumerate(aretes):
        for i, v in enumerate(x["voies"]):
            rang[k, i] = len(r)
            r.append({"genre": VOIE_, "brut": couper(x, i), "classe": x["classe"], "etroite": x["etroite"], "rond": x["rond"], "tunnel": x["lieu"] == "TUNNEL", "haut": x["haut"] if v[0] > 0 else x["haut"][::-1],
                      "suite": [], "angle": 0., "arete": k, "voie": i, "noeud": -1, "oppose": -1})
        if x["etroite"]:
            a, b = rang[k, 0], rang[k, 1]
            r[a]["oppose"], r[b]["oppose"] = b, a
    for e, s, q, R, angle, n in raccords:
        a, b = r[rang[e]], r[rang[s]]
        i = len(r)
        r.append({"genre": RACCORD_, "brut": q, "classe": min(a["classe"], b["classe"], key=RANG.get), "etroite": False, "rond": a["rond"] and b["rond"], "tunnel": False, "haut": np.array([a["haut"][-1], b["haut"][0]]),
                  "suite": [rang[s]], "angle": angle, "arete": -1, "voie": -1, "noeud": n, "oppose": -1, "origine": rang[e], "vers_rond": b["rond"]})
        a["suite"].append(i)
    for x in r:
        x["p"] = reechantillonner(x["brut"], PAS_VOIE if x["genre"] == VOIE_ else PAS_VIRAGE)[0]
        x["long"], x["souterrain"] = cumul(x["p"])[-1], souterrain(x)
    return r


def conflits(el, z=None, droit=GABARIT, travers=TRAVERS):
    """Couples de trajectoires qui passent à moins de `droit` (côte à côte) ou de `travers` (en se croisant) l'une de l'autre sans se suivre : (a, b, de sa à sb sur a, de ta à tb sur b, soeurs)."""
    p, qui, ou, sens = [], [], [], []
    for i, x in enumerate(el):
        q, s = reechantillonner(x["p"], .7, cumul(x["p"]))
        p.append(q)
        qui.append(np.full(len(q), i))
        ou.append(s)
        sens.append(tangentes(q))
    p, qui, ou, sens = np.concatenate(p), np.concatenate(qui), np.concatenate(ou), np.concatenate(sens)
    a, b = cKDTree(p).query_pairs(max(droit, travers), output_type="ndarray").T
    angle = np.abs(sens[a, 0] * sens[b, 1] - sens[a, 1] * sens[b, 0])                              # sinus
    garde = (qui[a] != qui[b]) & (np.hypot(*(p[a] - p[b]).T) < droit + (travers - droit) * np.minimum(angle / .35, 1))
    a, b = a[garde], b[garde]
    cle = np.minimum(qui[a], qui[b]).astype("i8") * len(el) + np.maximum(qui[a], qui[b])
    a, b = np.where(qui[a] < qui[b], a, b), np.where(qui[a] < qui[b], b, a)
    o = np.argsort(cle, kind="stable")
    a, b, cle = a[o], b[o], cle[o]
    bornes = np.r_[0, np.nonzero(np.diff(cle))[0] + 1, len(cle)]
    r = []
    for u, v in zip(bornes[:-1], bornes[1:]):
        i, j = int(qui[a[u]]), int(qui[b[u]])
        x, y = el[i], el[j]
        if j in x["suite"] or i in y["suite"] or x["oppose"] == j:
            continue
        if z is not None and np.abs(z[i](ou[a[u:v]]) - z[j](ou[b[u:v]])).min() > 3:
            continue
        soeurs = x["genre"] == y["genre"] == RACCORD_ and x["origine"] == y["origine"]
        r.append((i, j, ou[a[u:v]].min(), ou[a[u:v]].max(), ou[b[u:v]].min(), ou[b[u:v]].max(), soeurs))
    return r


def dans_la_boite(r):
    """Coupe les rues à AU_DELA du carré : plus loin, on n'a pas gardé le relief."""
    s = []
    for x in r:
        garde = ((x["p"] > -AU_DELA) & (x["p"] < CARRE + AU_DELA)).all(1)
        bornes = np.flatnonzero(np.diff(np.r_[0, garde, 0]))
        s += [x | {k: x[k][u:v] for k in ("p", "h", "g", "d")} for u, v in zip(bornes[::2], bornes[1::2]) if v - u > 1]
    return s


def reseau():
    """Rues, voies et passages, avec assez de recul pour qu'une voiture arrêtée au carrefour ne gêne pas celles qui tournent."""
    aretes, noeuds = troncons_noues(dans_la_boite(axes()))
    bilan = orienter(aretes)
    dessiner_voies(aretes)
    bilan["voies_ecartees"] = ecarter(aretes)
    au_noeud = reculs(aretes, noeuds)
    for tour in range(5):
        el = elements(aretes, tourner(aretes, au_noeud))
        bouge = 0
        for i, j, s0, s1, t0, t1, soeurs in conflits(el, None, 3., 3.):           # une voiture arrêtée à l'équerre dépasse de tous ses coins
            for a, b, u0, u1 in ((el[i], el[j], s0, s1), (el[j], el[i], t0, t1)):              # a : une voie, b : un raccord qui la frôle
                if a["genre"] != VOIE_ or tour == 4:
                    continue
                x = aretes[a["arete"]]
                sens = x["voies"][a["voie"]][0]
                fin = u1 > a["long"] - 6 and u0 > 1.
                debut = u0 < 6 and not fin
                if not (fin or debut):
                    continue
                bout = int((sens > 0) == fin)
                if n_au_bout(x, bout) not in ((b["noeud"],) if b["genre"] == RACCORD_ else [aretes[b["arete"]][c] for c in "ab"]):
                    continue
                pousse = min((a["long"] - u0 if fin else u1) + .4, 3.)
                if x["recul"][bout] + pousse < 22 and sum(x["recul"]) + pousse + 1 < x["long"]:
                    x["recul"][bout] += pousse
                    bouge += 1
        if not bouge:
            break
    return aretes, noeuds, el, bilan


def n_au_bout(x, bout):
    return x["b"] if bout else x["a"]


def finir(el, alt):
    """Altitude, dévers et vitesse de chaque trajectoire."""
    for x in el:
        fin, = reechantillonner(x["p"], .5)
        t = a_gauche(tangentes(fin))
        s, z = cumul(fin), alt.suivre(fin, np.interp(np.linspace(0, 1, len(fin)), np.linspace(0, 1, len(x["haut"])), x["haut"]))
        cotes = []
        for e in (.8, -.8):
            c = np.stack(alt.deux(fin + t * e))
            c = np.where(np.abs(c[0] - z) < np.abs(c[1] - z), c[0], c[1])
            cotes.append(np.where(np.abs(c - z) < .5, c, z))
        x["devers"] = np.interp(cumul(x["p"]), s, ndi.gaussian_filter1d((cotes[0] - cotes[1]) / 1.6, 3, mode="nearest")).clip(-.16, .16)
        x["z"] = np.interp(cumul(x["p"]), s, ndi.gaussian_filter1d(z, 1.5, mode="nearest"))
    # Dans un tunnel, le relief est celui de la rue du dessus : la pente va droit d'une bouche à l'autre
    for x in el:
        if x["tunnel"]:
            avant = [y["z"][0] for y in el if y["genre"] == RACCORD_ and el[y["suite"][0]] is x] or [x["z"][0]]
            apres = [el[k]["z"][-1] for k in x["suite"]] or [x["z"][-1]]
            x["z"], x["devers"] = np.linspace(avant[0], apres[0], len(x["z"])), 0 * x["devers"]
    for i, x in enumerate(el):
        if x["genre"] == RACCORD_ and x["souterrain"]:
            x["z"], x["devers"] = np.linspace(el[x["origine"]]["z"][-1], el[x["suite"][0]]["z"][0], len(x["z"])), 0 * x["devers"]
    # Un raccord sur un pont se tient à ses deux voies
    for x in el:
        if x["genre"] == RACCORD_:
            a, b = el[x["origine"]]["z"][-1], el[x["suite"][0]]["z"][0]
            if abs(x["z"][0] - a) > .3 or abs(x["z"][-1] - b) > .3:
                x["z"] = np.linspace(a, b, len(x["z"]))

            else:                                               # la jointure ne fait pas de marche
                u = np.linspace(0, 1, len(x["z"]))
                x["z"] = x["z"] + (a - x["z"][0]) * np.clip(1 - 3 * u, 0, 1) + (b - x["z"][-1]) * np.clip(3 * u - 2, 0, 1)
    for x in el:
        s = cumul(x["p"])
        v = VITESSE[x["classe"]] * (.72 if x["etroite"] else 1.) / 3.6
        if x["rond"]:
            v = min(v, 7.5)
        fin, = reechantillonner(x["p"], .5)
        v = np.minimum(v, np.sqrt(LATERAL * np.interp(s, cumul(fin), ndi.minimum_filter1d(rayon(fin), 5))))
        v = np.maximum(v, 2.2)
        for i in range(len(v) - 2, -1, -1):
            v[i] = min(v[i], np.sqrt(v[i + 1] ** 2 + 2 * FREINE * (s[i + 1] - s[i])))
        x["v"] = v


def fermer(el, aretes, alt):
    """Personne ne prend une trajectoire qui décolle du sol ou s'y enfonce de plus de 30 cm (talus, marche du relief, tablier de pont qui manque), sort de la chaussée ou passe dans un bâtiment.
    Une voie qui ne mène plus nulle part ferme aussi, sauf une vraie impasse. Rend le nombre de voies et de raccords fermés."""
    for x in el:
        q, z = reechantillonner(x["p"], .5, x["z"])
        bas, haut = alt.deux(q)

        dedans = ((q > 1) & (q < CARRE - 1)).all(1)
        faux = np.nanmax(np.where(dedans, np.minimum(np.abs(z - bas), np.abs(z - haut)), 0)) > .3
        x["ferme"] = not x["souterrain"] and (faux or dans_un_mur(x["p"]) or not sur_la_chaussee(x["p"], .5))
    rues_au_noeud = Counter(x[c] for x in aretes for c in "ab")
    change = True
    while change:
        change = False
        for x in el:
            if x["genre"] == VOIE_ and not x["ferme"]:
                x["suite"] = [k for k in x["suite"] if not el[k]["ferme"] and not el[el[k]["suite"][0]]["ferme"]]
                a = aretes[x["arete"]]
                if not x["suite"] and rues_au_noeud[n_au_bout(a, int(a["voies"][x["voie"]][0] > 0))] > 1:
                    x["ferme"] = change = True
    return {"voies_fermees": sum(bool(x["ferme"]) for x in el if x["genre"] == VOIE_), "raccords_fermes": sum(bool(x["ferme"]) for x in el if x["genre"] == RACCORD_)}


def raccourcir(el):
    """Une impasse plus courte qu'une voiture ferme, sinon qui s'y gare garde l'arrière dans le carrefour : la voie qui y menait devient le bout de la rue. Rend le nombre d'impasses fermées."""
    n, change = 0, True
    while change:
        change = False
        for x in el:
            if x["genre"] == VOIE_ and not x["ferme"]:
                x["suite"] = [k for k in x["suite"] if not el[el[k]["suite"][0]]["ferme"]]
                if not x["suite"] and x["long"] < IMPASSE:
                    x["ferme"] = change = True
                    n += 1
    return {"impasses_trop_courtes": n}


# ---------------------------------------------------------------- voitures relevées en 2015 au milieu d'une voie
DONNEES_UE = PROJET_UE / "Content" / "Donnees"
# Longueur, essieu avant, essieu arrière (depuis le milieu), largeur, rayon et axe des roues : les cotes de 77_objets.py
VEHICULES = {"citadine": (4., 1.17, -1.37, 1.75, .315, .75), "berline": (4.65, 1.42, -1.31, 1.82, .33, .78), "suv": (4.5, 1.33, -1.33, 1.85, .36, .79),
             "pickup": (5.3, 1.72, -1.38, 1.87, .39, .79), "fourgon": (5.3, 1.70, -1.60, 2.0, .345, .87), "camion": (7.5, 2.62, -2.05, 2.36, .43, 1.02),
             "suv_petit": (4.2, 1.28, -1.28, 1.80, .345, .77), "pickup_recent": (5.35, 1.74, -1.45, 1.92, .40, .81), "fourgonnette": (4.4, 1.42, -1.30, 1.83, .325, .79)}
ECART_VOITURES = 15.             # m : au moins, entre deux voitures relevées qui se mettent à rouler sur la même voie


def lire_instances(f):
    """Modèles et lignes d'un fichier de 76_planter.ecrire_instances, version 2."""
    P = importlib.import_module("76_planter")
    type_ = np.dtype(P.T_INSTANCE.descr + [("vers_est", "<f4"), ("vers_sud", "<f4")])
    d = f.read_bytes()
    marque, version, n = struct.unpack_from("<4sII", d)
    assert (marque, version) == (b"THAB", 2), f"{f.name} : version inattendue"
    modeles = [struct.unpack_from("<64sf", d, 12 + 68 * k) for k in range(n)]
    return [(m.rstrip(b"\0").decode("ascii"), x) for m, x in modeles], np.frombuffer(d, type_, offset=16 + 68 * n).copy()


def ecrire_lignes(nom, modeles, t):
    P = importlib.import_module("76_planter")
    P.ecrire_instances(nom, modeles, t[list(P.T_INSTANCE.names)], np.c_[t["vers_est"], t["vers_sud"]])


def boites(t, quoi):
    """Milieu, direction et contour de chaque véhicule, en m depuis le coin du carré."""
    c = en_metres(t) - COIN
    a = np.radians(-t["lacet"].astype("f8"))
    u = np.c_[np.cos(a), np.sin(a)]
    L, W = (np.array([VEHICULES[q][k] for q in quoi]) for k in (0, 3))
    v = a_gauche(u)
    return c, u, shapely.polygons(np.stack([c + sx * u * L[:, None] / 2 + sy * v * W[:, None] / 2 for sx, sy in ((1, 1), (-1, 1), (-1, -1), (1, -1))], 1))


def partager(el):
    """Retire du mobilier les véhicules qui gêneraient la circulation, et choisit ceux qui roulent. Rend les places : trajectoire, abscisse de l'avant, modèle, ligne."""
    f, g = (DONNEES_UE / f"instances_{n}.bin" for n in ("mobilier", "circulation"))
    modeles, t = lire_instances(f)
    if g.exists():                                               # déjà partagé : tout remettre ensemble, sauf si 79 vient de tout réécrire
        t2 = lire_instances(g)[1]
        connus = set(zip(t["x"].tolist(), t["y"].tolist()))
        t = np.concatenate([t, t2[[(x, y) not in connus for x, y in zip(t2["x"].tolist(), t2["y"].tolist())]]])
    nom = np.array([m.split("SM_")[-1] for m, _ in modeles])[t["modele"]]
    v = np.nonzero(np.isin(nom, list(VEHICULES)))[0]
    c, u, b = boites(t[v], nom[v])
    lignes = np.array([shapely.LineString(x["p"]) for x in el])
    i, j = shapely.STRtree(lignes).query(b, predicate="dwithin", distance=PASSAGE)
    gene = np.unique(i)
    # Celles qui sont dans une voie et dans son sens, à bonne distance l'une de l'autre, sont les voitures qui rouleront
    places, prises = [], {}
    long = np.array([VEHICULES[q][0] for q in nom[v]])
    candidats = []
    for a, k in zip(i, j):
        x = el[k]
        if x["genre"] != VOIE_ or x["long"] < 8 or x["tunnel"] or not x["suite"] or x["ferme"]:
            continue
        s = lignes[k].project(shapely.Point(c[a]))
        q = np.array([lignes[k].interpolate(max(s + e, 0)).coords[0] for e in (-.5, .5)])
        d = q[1] - q[0]
        d = d / max(np.hypot(*d), 1e-6)
        ecart, le_long = np.hypot(*(q.mean(0) - c[a])), d @ u[a]
        if ecart < 1.6 and abs(le_long) > .8:
            candidats.append((ecart + (.8 if le_long < 0 else 0), a, k, s))
    faits = set()
    for _, a, k, s in sorted(candidats):
        ecart = ECART_VOITURES if el[k]["classe"] != "RESIDENTIEL" else 45.
        avant = min(max(s + long[a] / 2, long[a] * .6), el[k]["long"] - .5)
        autres = prises.setdefault(k, []) + (prises.setdefault(el[k]["oppose"], []) and [avant] if el[k]["oppose"] >= 0 else [])
        if a in faits or any(abs(avant - o) < ecart for o in autres):
            continue
        faits.add(a)
        prises[k].append(avant)
        places.append((k, avant, nom[v[a]], v[a]))
    bouge = np.zeros(len(t), bool)
    bouge[v[gene]] = True
    ecrire_lignes("circulation", modeles, t[bouge])
    ecrire_lignes("mobilier", modeles, t[~bouge])
    return places, t, {"vehicules_releves": len(v), "sur_une_voie": len(gene), "qui_roulent": len(places)}


# ---------------------------------------------------------------- écriture
def ecrire(el, conf, places, t):
    """Donnees/vie.bin, lu par TahitiTrafic : « TVIE », version, puis cinq tables précédées de leurs longueurs. Mètres depuis ORIGINE, x vers l'est, y vers le sud."""
    decale = COIN - ORIGINE
    pts, suites, cons, lignes = [], [], [], []
    par = [[] for _ in el]
    for a, b, s0, s1, t0, t1, soeurs in conf:
        par[a].append((b, s0, s1, t0, t1, int(soeurs)))
        par[b].append((a, t0, t1, s0, s1, int(soeurs)))
    npts = 0
    noms = list(VEHICULES)
    for i, x in enumerate(el):
        q = x["p"] + decale
        pts.append(np.c_[q[:, 0], -q[:, 1], x["z"], x["v"], x["devers"]].astype("<f4"))
        dehors = ((x["p"][0] < 0) | (x["p"][0] > CARRE)).any()
        drapeaux = x["etroite"] | x["rond"] << 1 | (not x["suite"]) << 2 | dehors << 3 | x["souterrain"] << 4
        lignes.append((npts, len(q), len(suites), len(x["suite"]), len(cons), len(par[i]), x["long"], x["oppose"], x["genre"], int(2 * x["rang"]), drapeaux, RANG[x["classe"]]))
        suites += [(k, w) for k, w in zip(x["suite"], x["poids"])]
        cons += par[i]
        npts += len(q)
    pl = [(k, s, noms.index(m), t["teinte"][r], t["x"][r] / 100, t["y"][r] / 100, t["z"][r] / 100, t["lacet"][r], t["vers_est"][r], t["vers_sud"][r]) for k, s, m, r in places]
    tables = [np.array([(l[:6], l[6], l[7], l[8:]) for l in lignes], [("a", "<u4", 6), ("long", "<f4"), ("oppose", "<i4"), ("b", "u1", 4)]),
              np.concatenate(pts), np.array(suites, [("k", "<u4"), ("w", "<f4")]), np.array([(c[0], c[1:5], c[5]) for c in cons], [("k", "<u4"), ("s", "<f4", 4), ("m", "<u4")]),
              np.array(pl, [("k", "<u4"), ("s", "<f4"), ("m", "<u4")] + [(n, "<f4") for n in ("teinte", "x", "y", "z", "lacet", "vers_est", "vers_sud")]),
              np.array([VEHICULES[n] for n in noms], "<f4")]
    DONNEES_UE.mkdir(parents=True, exist_ok=True)
    with open(DONNEES_UE / "vie.bin", "wb") as f:
        f.write(struct.pack("<4sI6I", b"TVIE", 1, *(len(a) for a in tables)))
        for a in tables:
            f.write(a.tobytes())
    return (DONNEES_UE / "vie.bin").stat().st_size


POIDS = {"RESIDENTIEL": .5, "TERTIAIRE": 3., "SECONDAIRE": 7., "PRIMAIRE": 10., "EXPRESS": 12.}


def hierarchiser(el):
    """Priorité de chaque trajectoire et part du trafic qui prend chaque suite ; les impasses n'attirent presque personne."""
    for x in el:
        x["rang"] = 6 if x["rond"] else RANG[x["classe"]]
        if x["genre"] == RACCORD_:
            o = el[x["origine"]]                                                             # sur l'anneau, qui y sort compris, on passe ; qui y entre attend ; qui tourne laisse passer qui va tout droit
            x["rang"] = 7 if o["rond"] else 0 if x["vers_rond"] else RANG[o["classe"]] - (abs(x["angle"]) >= 40) * .5
    for x in el:
        x["poids"] = []
        for k in x["suite"]:
            if x["genre"] == RACCORD_:
                x["poids"].append(1.)
                continue
            r = el[k]
            s = el[r["suite"][0]]
            x["poids"].append(POIDS[s["classe"]] * (1.6 if abs(r["angle"]) < 30 else 1.) * (.4 if s["etroite"] else 1.) * (1. if s["suite"] else .15))
        if x["rond"] and x["genre"] == VOIE_:                                              # sur un anneau, une chance sur deux de prendre chaque sortie : personne n'y tourne sans fin
            tourne = np.array([el[k]["rond"] for k in x["suite"]], bool)
            if tourne.any() and not tourne.all():
                w = np.array(x["poids"])
                w[tourne] *= w[~tourne].sum() / w[tourne].sum()
                x["poids"] = w.tolist()


# ---------------------------------------------------------------- véhicules et roues
MODELES = PRODUITS / "modeles" / "vie"


def modeles():
    """Sépare les roues du reste de chaque véhicule de 77_objets.py : l'application les fait tourner et braquer. Les roues jumelées du camion restent en place."""
    m74, m77 = (importlib.import_module(n) for n in ("74_modeles", "77_objets"))
    bilan = {}
    for nom, (_, avant, arriere, _, r, voie) in VEHICULES.items():
        b = (PRODUITS / "modeles" / "objets" / f"{nom}.glb").read_bytes()
        n = struct.unpack("<I", b[12:16])[0]
        d, donnees = json.loads(b[20:20 + n]), b[28 + n:]
        corps, roue, retirees = [], [], 0
        for p in d["meshes"][0]["primitives"]:
            x = {k: np.array(m74.accesseur(d, donnees, i)) for k, i in p["attributes"].items()}
            I = np.array(m74.accesseur(d, donnees, p["indices"])).astype("i8").reshape(-1, 3)
            P, mat = x["POSITION"].astype("f8"), d["materials"][p["material"]]["name"]
            w = m77.souder(P)[1]
            morceau = connected_components(coo_matrix((np.ones(3 * len(I)), (w[I].ravel(), w[np.roll(I, 1, 1)].ravel())), (w.max() + 1,) * 2), directed=False)[1][w]
            enleve = np.zeros(len(P), bool)
            for essieu in (avant, arriere):
                for s in (-1, 1):
                    dehors = (np.hypot(P[:, 0] - essieu, P[:, 1] - r) > r + .004) | (np.abs(P[:, 2] - s * voie) > .17)
                    dedans = np.bincount(morceau, dehors, morceau.max() + 1)[morceau] == 0
                    enleve |= dedans
                    if essieu == avant and s < 0:
                        garde = dedans.copy()
            for tas, k, o in ((corps, ~enleve, 0.), (roue, garde, np.array([avant, r, -voie]))):
                T = I[k[I].all(1)]
                if len(T):
                    u, T = np.unique(T, return_inverse=True)
                    tas.append({"nom": mat, "sommets": P[u] - o, "triangles": T.reshape(-1, 3), "normales": x["NORMAL"][u], "couleurs": x["COLOR_0"][u], "rugosite": m77.RUGOSITE[mat], "couleur": (1, 1, 1)})
            retirees += int(enleve[I].all(1).sum())
        ecrire_glb(MODELES / f"{nom}_corps.glb", corps)
        ecrire_glb(MODELES / f"{nom}_roue.glb", roue)
        q = np.concatenate([p["sommets"] for p in roue])
        bilan[nom] = {"triangles_retires": retirees, "triangles_roue": sum(len(p["triangles"]) for p in roue), "roue_m": np.ptp(q, axis=0).round(3).tolist(), "milieu_m": ((q.min(0) + q.max(0)) / 2).round(3).tolist()}
    return bilan


def rues():
    aretes, _, el, bilan = reseau()
    alt = Altitudes()
    finir(el, alt)
    bilan |= fermer(el, aretes, alt)
    bilan |= raccourcir(el)
    hierarchiser(el)
    z = [(lambda s, x=x, c=cumul(x["p"]): np.interp(s, c, x["z"])) for x in el]
    conf = conflits(el, z)
    places, t, compte = partager(el)
    octets = ecrire(el, conf, places, t)
    return bilan | compte | {"rues": len(aretes), "voies": sum(x["genre"] == VOIE_ for x in el), "raccords": sum(x["genre"] == RACCORD_ for x in el), "conflits": len(conf), "octets": octets}


def relire():
    """Trajectoires de vie.bin où une voiture peut passer, en partant des places où elles naissent : (points est, sud, altitude ; drapeaux ; importance de la rue, de 1 à 5)."""
    d = (DONNEES_UE / "vie.bin").read_bytes()
    _, _, n, npts, ns, nc, npl, _ = struct.unpack_from("<4sI6I", d)
    e = np.frombuffer(d, [("a", "<u4", 6), ("long", "<f4"), ("oppose", "<i4"), ("b", "u1", 4)], n, 32)
    p = np.frombuffer(d, "<f4", npts * 5, 32 + e.nbytes).reshape(-1, 5)
    suites = np.frombuffer(d, "<u4", ns * 2, 32 + e.nbytes + 20 * npts).reshape(-1, 2)[:, 0]
    pile = np.frombuffer(d, "<u4", npl * 10, 32 + e.nbytes + 20 * npts + 8 * ns + 24 * nc).reshape(-1, 10)[:, 0].tolist()
    vus = set(pile)
    while pile:
        a = e["a"][pile.pop()]
        neuves = set(suites[a[2]:a[2] + a[3]].tolist()) - vus
        vus |= neuves
        pile += neuves
    return [(p[x["a"][0]:x["a"][0] + x["a"][1], :3].astype("f8"), int(x["b"][2]), int(x["b"][3])) for x in e[sorted(vus)]]


def controler():
    """Trajectoires où une voiture peut passer, relues dans vie.bin tous les 50 cm, dans le carré et hors des tunnels."""
    contour = shapely.from_wkb((S.SORTIE / "chaussee.wkb").read_bytes())
    shapely.prepare(contour)
    traces = relire()
    fin = np.concatenate([reechantillonner(q, .5)[0] for q, drapeaux, _ in traces if not drapeaux & 16])
    q = np.c_[fin[:, 0], -fin[:, 1]] + ORIGINE
    k = ((q > COIN + 2) & (q < COIN + CARRE - 2)).all(1)
    q, z = q[k], fin[k, 2]
    dehors = ~shapely.contains_xy(contour, q[:, 0], q[:, 1])
    loin = shapely.distance(contour, shapely.points(q[dehors]))
    i, j = ((CARRE_Y0 + CARRE - q[:, 1]) / S.PAS).astype(int), ((q[:, 0] - CARRE_X0) / S.PAS).astype(int)
    alt = Altitudes()
    bas, haut = alt.deux(q - COIN)
    ecart = np.minimum(np.abs(z - bas), np.abs(z - haut))
    return {"trajectoires": len(traces), "points_controles": len(q), "hors_chaussee": int(dehors.sum()), "hors_chaussee_de_plus_de_50_cm": int((loin > .5).sum()), "hors_chaussee_max_m": round(float(loin.max(initial=0)), 2),
            "dans_un_batiment": int((np.asarray(S.lire("bati"))[i, j] > 0).sum()), "dans_l_eau": int(((z < .2) & dehors).sum()),
            "altitude_ecart_p99_cm": round(100 * float(np.nanpercentile(ecart, 99)), 1), "altitude_plus_de_10_cm": int((ecart > .1).sum()), "altitude_plus_de_30_cm": int((ecart > .3).sum()), "altitude_max_m": round(float(np.nanmax(ecart)), 2)}


if __name__ == "__main__":
    etapes = {"rues": rues, "modeles": modeles, "controler": controler}
    f = RAPPORTS / "vie.json"
    bilan = json.loads(f.read_text(encoding="utf-8")) if f.exists() else {}
    for e in sys.argv[1:] or list(etapes):
        bilan[e] = etapes[e]()
        print(e, json.dumps(bilan[e], ensure_ascii=False), flush=True)
        f.write_text(json.dumps(bilan, indent=1, ensure_ascii=False), encoding="utf-8")
