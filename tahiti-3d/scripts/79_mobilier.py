"""Voitures, bateaux et mobilier urbain : où les poser.

Mesuré au laser en 2015 : la place, le sens et la hauteur des véhicules et des bateaux présents ce jour-là.
Relevé (Te Fenua) : arrêts avec abribus, balises marines, sens uniques, passages piétons.
Déduit, faute de donnée : lampadaires et poteaux le long des rues, stops, bancs et corbeilles du front de mer.
Les modèles sont génériques (77_objets.py), la couleur est tirée au sort.
Sorties : Donnees/instances_mobilier.bin, produits/unreal/sol/T_Lampes.png (lumière des rues la nuit), docs/rapports/mobilier.json
Usage : python scripts/79_mobilier.py
"""
import importlib
import json

import numba
import numpy as np
import shapely
from PIL import Image
from scipy import ndimage as ndi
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
    permis = ~ndi.binary_dilation(bati, iterations=1) & ~arbres & (rue | (couleur[..., 1] < 1.02 * couleur[..., 0]))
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


def orienter(p, a, troncons):
    """Une voiture qui roule regarde dans le sens de sa voie : on circule à droite. Garée, elle regarde n'importe où."""
    rng = np.random.default_rng(79)
    axe = np.concatenate([np.c_[q[1], np.roll(q[1], -1, 0) - q[1], q[1][:, :1] * 0 + (q[3] + q[4])[:, None]][:-1] for q in troncons])
    d, k = cKDTree(axe[:, :2]).query(p, distance_upper_bound=12)
    vu = np.isfinite(d)
    k = np.where(vu, k, 0)
    t = axe[k, 2:4] / np.maximum(np.hypot(*axe[k, 2:4].T), 1e-9)[:, None]
    v = p - axe[k, :2]
    droite = np.where(v[:, 0] * t[:, 1] - v[:, 1] * t[:, 0] > 0, 1, -1)
    c = np.cos(a) * t[:, 0] + np.sin(a) * t[:, 1]
    long_ = vu & (np.abs(c) > .9)
    return a + np.where(long_, np.where(c * droite > 0, 0, np.pi), rng.integers(0, 2, len(a)) * np.pi), long_


def lampadaires(troncons, bati, routes, arbres):
    """Déduits : un mât tous les 30 à 42 m, d'un seul côté, au bord du trottoir, hors des bâtiments et des carrefours."""
    r = []
    for classe, p, n, g, d, *_ in troncons:
        pas = ECART_LAMPES.get(classe)
        if not pas or len(p) * R.PAS < pas * .6:
            continue
        k = np.arange(int(pas / 2 / R.PAS), len(p), int(pas / R.PAS))
        cote = 1 if (p[0].sum() * 7) % 2 > 1 else -1
        for i in k:
            for c in (cote, -cote):
                x = p[i] + c * n[i] * ((g if c > 0 else d)[i] + .55)
                a, b = carte(x)
                if 4 < a < S.N - 4 and 4 < b < S.N - 4 and not bati[a - 1:a + 2, b - 1:b + 2].any() and routes[a, b] < 2:
                    if all(np.hypot(*(x - y[0])) > 16 for y in r[-60:]):
                        r.append((x, -c * n[i], classe))
                    break
    return r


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

    for classe, p, n, g, d, *_ in liste:
        if classe not in ("RESIDENTIEL", "TERTIAIRE") or len(p) < 40:
            continue
        for bout, sens, bord in ((-1, 1, d), (0, -1, g)):
            e, k = grands.query(p[bout])
            i = bout - sens * int((demi[k] + 2) / R.PAS)
            if e < 2 and abs(i) < len(p) - 2:
                t = sens * (p[i + 1] - p[i - 1]) / np.hypot(*(p[i + 1] - p[i - 1]))
                ajouter("panneau_stop", p[i] - sens * n[i] * (bord[i] + .7), -t)

    for x, y, tx, ty, g, d, l, _ in passages[passages[:, 4] + passages[:, 5] > 7]:
        t, n = np.array([tx, ty]), np.array([-ty, tx])
        for sens, bord in ((1, d), (-1, g)):
            ajouter("panneau_pietons", np.array([x, y]) - sens * t * (l / 2 + .5) - sens * n * (bord + .7), -sens * t)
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
    p, a, haut = vehicules(np.where((z0 > .2) & ~port["masque"], h, 0), bati, arbres, routes, np.array(S.lire("couleur_sol"), "f4"), troncons)
    a, roule = orienter(p, a, troncons)
    z = sol(p)
    for x, c, k, v in zip(p, a, haut, z):
        t = rng.uniform()
        nom = ("fourgon" if t < .75 else "camion") if k > 2.35 else ("fourgon" if t < .25 else "pickup" if t < .7 else "suv") if k > 1.85 else \
            ("pickup" if t < .5 else "suv") if k > 1.62 else ("citadine" if t < .62 else "berline")
        if np.isfinite(v):
            poser(nom, x, c, v)
    bilan["vehicules_releves"], bilan["dont_dans_le_sens_de_la_rue"] = len(p), int(roule.sum())

    b = port["navires"]
    for e, n, c, L, l, zmax, zmed in b:
        nom = "barque" if L < 5.5 else "poti_marara" if L < 7.2 else "vedette" if L < 9.5 and zmax < 8 else ("catamaran" if L / l < 2.3 else "voilier") if L < 24 else "ferry" if L < 85 else "cargo"
        k = L / dim[nom][0]
        poser(nom, (e, n), c + rng.integers(0, 2) * np.pi, 0., k, k)
    bilan["bateaux_releves"] = len(b)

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

    lampes = lampadaires(troncons, bati, routes, arbres)
    voies = S.couche("routes")
    pomare = shapely.union_all(voies[voies.nom.astype(str).str.startswith("Bd. de la Reine Pomare IV")].geometry.values).buffer(16)
    genres = ["lanterne_double" if pomare.contains(shapely.Point(x)) else "lampadaire" if classe != "RESIDENTIEL" else "poteau_beton" for x, _, classe in lampes]
    for (x, vers, _), nom in zip(lampes, genres):
        poser(nom, x, np.arctan2(vers[1], vers[0]), sol(x[None])[0])
    bilan["lampadaires_deduits"] = len(lampes)

    pris = cKDTree(np.concatenate([p[:, :2], [x[0] for x in lampes]]))

    def libre(x):
        i, j = carte(x)
        return 4 < i < S.N - 4 and 4 < j < S.N - 4 and not bati[i - 1:i + 2, j - 1:j + 2].any() and routes[i, j] < 2 and z0[i, j] > .4 and pris.query(x)[0] > 1.2
    mer = shapely.union_all(shapely.force_2d(S.couche("rivage").geometry.values))
    for nom, x, cap in panneaux(troncons, np.load(S.SORTIE / "passages.npy"), libre) + promenade(troncons, pomare, mer, libre):
        poser(nom, x, cap, sol(x[None])[0])

    arrets = S.couche("arrets_bus")
    axe = np.concatenate([np.c_[q[1], q[2], q[3], q[4]] for q in troncons])
    for x in shapely.get_coordinates(arrets[arrets.abribus_proximite == "oui"].geometry.values):
        k = np.hypot(*(axe[:, :2] - x).T).argmin()
        c = np.sign(np.dot(x - axe[k, :2], axe[k, 2:4])) or 1.
        q = axe[k, :2] + c * axe[k, 2:4] * (axe[k, 4 if c > 0 else 5] + 1.6)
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
    P.ecrire_instances("mobilier", [(f"Objets/SM_{n}", 0. if n in ("ferry", "cargo", "voilier", "catamaran", "conteneur_20", "conteneur_40", "grue_quai") else 2500.) for n in noms], q)

    lumiere([(x, vers, 4.3 if nom == "lanterne_double" else 7.5) for (x, vers, _), nom in zip(lampes, genres)], port["mats"])
    (RAPPORTS / "mobilier.json").write_text(json.dumps(bilan, indent=1, ensure_ascii=False), encoding="utf-8")
    print(json.dumps(bilan, ensure_ascii=False))
    np.savez(S.SORTIE / "mobilier.npz", autos=np.c_[p, a, haut], bateaux=b, lampes=np.array([x[0] for x in lampes]))


if __name__ == "__main__":
    main()
