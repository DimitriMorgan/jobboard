"""Ce qu'il y a au pied des arbres : carré de terre bordé sur un trottoir, terre nue et feuilles mortes ailleurs, brindilles, palmes sèches tombées.

Tout est déduit : rien de cela n'est relevé. Forme et fréquence d'après les vues de rue libres de Papeete (docs/sources.md). Un carré ne mord ni la chaussée ni un mur ; une palme
ne tombe ni sur une rue, ni sur une voiture, ni sur une ligne de marche. Rien de tout cela n'arrête un passant : 4 cm de haut au plus.
Sorties : produits/modeles/pieds/*.glb et pieds.json, Donnees/instances_pieds.bin, docs/rapports/pieds.json. Import : étape « jardin »
Usage : python scripts/76c_pieds.py [modeles] [poser]       après 76b_degager.py ; moins d'une minute
"""
import importlib
import json
import struct
import sys

import geopandas as gpd
import numpy as np
import shapely
from PIL import Image
from scipy import ndimage as ndi

from commun import CARRE, CARRE_X0, CARRE_Y0, ORIGINE, PRODUITS, RAPPORTS, en_metres
from maillage import Sol, ecrire_glb

A, P, S, V, H = (importlib.import_module(n) for n in ("75_arbres_tahiti", "76_planter", "36_sol", "88_vie", "85_herbe"))
D = importlib.import_module("76b_degager")
SORTIE = PRODUITS / "modeles" / "pieds"
TERRE, BORD = (26, 19, 12), (88, 85, 78)                     # couleurs linéaires sur 255
COTE = .65                                                  # m, demi-côté du carré, bordure comprise
FEUILLES_MORTES = {"feuille": (.050, .075, .022), "seche": (.108, .068, .034), "ecorce": (.105, .085, .064)}
# nom : (fonction, graine, distance d'effacement en m)
MODELES = {"pied_carre_a": ("carre", 1, 70.), "pied_carre_b": ("carre", 2, 70.), "pied_terre_a": ("terre", 3, 60.), "pied_terre_b": ("terre", 4, 60.),
           "pied_terre_c": ("terre", 5, 60.), "palme_tombee_a": ("palme", 6, 90.), "palme_tombee_b": ("palme", 7, 90.)}


# ---------------------------------------------------------------- modèles
def grille(z, r, cotes, forme):
    """Nappe de terre en couronnes : r, rayons de 0 à 1 ; forme(angle) : portée ; z(rayon, angle)."""
    t = np.linspace(0, 2 * np.pi, cotes, endpoint=False)
    q = [(0., 0., z(0., 0.))] + [(k * forme(a) * np.cos(a), k * forme(a) * np.sin(a), z(k, a)) for k in r for a in t]
    I = [(0, 1 + (i + 1) % cotes, 1 + i) for i in range(cotes)]
    for k in range(len(r) - 1):
        for i in range(cotes):
            a, b = 1 + k * cotes + i, 1 + k * cotes + (i + 1) % cotes
            I += [(a, b, b + cotes), (a, b + cotes, a + cotes)]
    x = np.array(q)
    return np.c_[x[:, 0], x[:, 2], x[:, 1]], np.array(I)


def matiere(nom, morceaux):
    """Une partie de GLB aux arêtes vives. morceaux : (sommets, triangles, couleur, lisse)."""
    P_, N, C, I, n = [], [], [], [], 0
    for x, t, couleur, lisse in morceaux:
        f = np.cross(x[t[:, 1]] - x[t[:, 0]], x[t[:, 2]] - x[t[:, 0]])
        if lisse:
            m = np.zeros_like(x)
            for k in range(3):
                np.add.at(m, t[:, k], f)
        else:
            x, m = x[t].reshape(-1, 3), np.repeat(f, 3, 0)
            t = np.arange(len(x)).reshape(-1, 3)
        P_.append(x), N.append(A.unite(m)), I.append(t + n)
        C.append(np.tile(np.r_[couleur, 255], (len(x), 1)))
        n += len(x)
    x = np.concatenate(P_)
    return {"nom": nom, "sommets": x, "triangles": np.concatenate(I), "normales": np.concatenate(N), "uv": x[:, [0, 2]] * .5 + 3, "couleurs": np.concatenate(C).astype("u1"), "couleur": (.3, .25, .2)}


def debris(a, n, place, vertes, brindilles):
    """Feuilles tombées, recroquevillées, posées à plat ou de travers, et brindilles. place(n) : positions."""
    al = a.al
    for forme, part, l in (("lancee", .5, (.17, .050)), ("obovale", .5, (.17, .10))):
        q = place(int(n * part))
        c = al.uniform(0, 6.28, len(q))
        avant = np.stack([np.cos(c), al.normal(.02, .10, len(q)), np.sin(c)], 1)
        haut = A.unite(np.stack([al.normal(0, .35, len(q)), np.ones(len(q)), al.normal(0, .35, len(q))], 1))
        nature = al.random(len(q)) < vertes
        g = al.uniform(.55, 1.1, len(q))
        for v, nom in ((nature, "verte"), (~nature, "seche")):
            a.feuilles(forme, q[v] + [0, .012, 0], avant[v], haut[v], l[0] * g[v], l[1] * g[v], nom, al.random(int(v.sum())), galbe=.22)
    q = place(brindilles)
    c, l = al.uniform(0, 6.28, brindilles), al.uniform(.08, .32, brindilles)
    a.rameaux(q + [0, .008, 0], q + np.stack([np.cos(c) * l, al.uniform(.0, .02, brindilles), np.sin(c) * l], 1), .0045)


def carre(a):
    al, b = a.al, COTE - .085
    vague = al.uniform(0, 6.28, 4)
    sol = lambda k, t: .012 + .020 * (1 - k) + .007 * np.sin(3 * t + vague[0] + 4 * k) + .005 * np.sin(5 * t + vague[1])
    coin = lambda t: b / max(abs(np.cos(t)), abs(np.sin(t))) * 1.01
    morceaux = [(*grille(sol, (.35, .7, 1.), 24, coin), TERRE, True)]
    for k in range(4):                                       # quatre bordures de béton, à peine de travers
        c, s = np.cos(k * np.pi / 2), np.sin(k * np.pi / 2)
        e = al.normal(0, .004, 4)
        h = .040 + e[2]
        x = np.array([(-COTE, y, z) for z in (b + e[0], COTE + e[1]) for y in (-.12, h)] + [(b, y, z) for z in (b + e[0], COTE + e[1]) for y in (-.12, h + e[3])])
        x = np.c_[x[:, 0] * c - x[:, 2] * s, x[:, 1], x[:, 0] * s + x[:, 2] * c]
        t = np.array([(1, 3, 7), (1, 7, 5), (0, 1, 5), (0, 5, 4), (3, 2, 6), (3, 6, 7), (0, 2, 3), (0, 3, 1), (4, 5, 7), (4, 7, 6)])
        n = np.cross(x[t[:, 1]] - x[t[:, 0]], x[t[:, 2]] - x[t[:, 0]])
        t = np.where(((x[t].mean(1) - x.mean(0)) * n).sum(1)[:, None] < 0, t[:, ::-1], t)
        morceaux.append((x, t, np.array(BORD) * al.uniform(.85, 1.1), False))
    place = lambda n: np.c_[al.uniform(-b, b, n), np.full(n, .022), al.uniform(-b, b, n)]
    debris(a, 38, place, .12, 7)
    q = place(16)[:, [0, 1, 2]]                              # quelques herbes contre la bordure
    q[:, [0, 2]] = np.where(np.abs(q[:, [0, 2]]) == np.abs(q[:, [0, 2]]).max(1, keepdims=True), np.sign(q[:, [0, 2]]) * (b - .03), q[:, [0, 2]])
    q = np.repeat(q, 5, 0) + al.normal(0, .015, (80, 3)) * [1, 0, 1]
    a.feuilles("lame", q - [0, .01, 0], A.unite(al.normal(0, .45, (80, 3)) * [1, 0, 1] + [0, 1, 0]), al.normal(0, 1, (80, 3)), al.uniform(.06, .17, 80), .008, "verte", al.random(80))
    return morceaux


def terre(a):
    al, p = a.al, a.al.uniform(0, 6.28, 4)
    forme = lambda t: .80 + .13 * np.sin(2 * t + p[0]) + .09 * np.sin(3 * t + p[1]) + .05 * np.sin(7 * t + p[2])
    morceaux = [(*grille(lambda k, t: .050 * (1 - k ** 1.6) - .034 * k ** 3 + .006 * np.sin(4 * t + p[3] + 5 * k), (.3, .55, .8, 1.), 28, forme), TERRE, True)]

    def place(n):
        r, t = .25 + 1.35 * al.random(n) ** .8, al.uniform(0, 6.28, n)
        return np.c_[r * np.cos(t), np.maximum(.045 * (1 - r), .002), r * np.sin(t)]
    debris(a, 66, place, .10, 12)
    return morceaux


def palme(a):
    """Palme sèche tombée : rachis couché, folioles grises plaquées au sol."""
    al, r, f = a.al, A.m74.Maillage(), A.m74.Maillage()
    A.m74.palme(r, f, al, np.array([-1.5, .06, 0.]), 0., .05, .16, 3.1, 40, .62, 1.0, -.12, al.uniform(-.5, .5))
    for m in (r, f):
        for x, uv, I, d in zip(m.P, m.uv, m.I, np.cumsum([0] + [len(p) for p in m.P[:-1]])):
            x = x.copy()
            x[:, 1] = np.maximum(.012 + .10 * x[:, 1], .012) + (.030 if m is r else al.uniform(0, .02))
            a.ajouter_lames(x, uv, I - d, np.zeros(len(x), int), "seche", np.zeros(len(x)))
    a.rameaux(np.array([[-1.62, .05, 0.]]), np.array([[-1.3, .05, .0]]), .035)               # la base du pétiole
    return []


def modeles():
    SORTIE.mkdir(parents=True, exist_ok=True)
    fiches = []
    for nom, (forme, graine, loin) in MODELES.items():
        a = A.Arbre(7600 + graine)
        a.nom = nom
        morceaux = {"carre": carre, "terre": terre, "palme": palme}[forme](a)
        parties = A.terminer(a, np.zeros(3), np.array([1., .5, 1.]))
        for p in parties:
            p["couleurs"][:, 1] = 215                        # à plat sur le sol, tout voit le ciel
            p["couleurs"][:, 3] = 0                          # et le vent n'y prend pas
            if p["nom"] == "Ecorce":
                p["couleurs"][:, 2] = 0
            else:
                p["normales"] = A.unite(p["normales"] * .5 + [0, .8, 0])
                p["uv1"] = 0 * p["uv1"]                   # à plat sur le sol, le dehors est le ciel
            p["couleur"] = FEUILLES_MORTES["seche"]
        parties += [matiere("Muret", morceaux)] if morceaux else []
        ecrire_glb(SORTIE / f"{nom}.glb", parties)
        fiches.append({"nom": nom, "fichier": f"{nom}.glb", "couleurs": FEUILLES_MORTES, "triangles": int(sum(len(p["triangles"]) for p in parties)),
                       "haut_m": round(float(max(p["sommets"][:, 1].max() for p in parties)), 3), "efface_m": loin})
    (SORTIE / "pieds.json").write_text(json.dumps({"objets": fiches}, indent=1, ensure_ascii=False), encoding="utf-8")
    for f in fiches:
        print(f"{f['nom']:16} {f['triangles']:5} triangles, {f['haut_m']} m")


# ---------------------------------------------------------------- pose
def poser():
    rng = np.random.default_rng(76)
    modeles_, t = D.lire()
    noms = np.array([x.split("SM_")[-1] for x, _ in modeles_])[t["modele"]]
    fiches = {x["nom"]: x for x in json.loads(P.MODELES.read_text(encoding="utf-8"))["arbres"]}
    grand = ~np.char.startswith(noms, "fourre") & ~np.char.startswith(noms, "haie")
    t, noms = t[grand], noms[grand]
    p = en_metres(t)
    pied = np.array([fiches[n]["pied_m"] for n in noms]) * t["large"]
    cocotier, bananier = np.char.startswith(noms, "cocotier"), np.char.startswith(noms, "bananier")
    pied[bananier] = .6
    chaussee = shapely.from_wkb((importlib.import_module("78_rues").S.SORTIE / "chaussee.wkb").read_bytes())
    shapely.prepare(chaussee)
    murs = shapely.STRtree(shapely.force_2d(gpd.read_file(PRODUITS / "batiments.gpkg", columns=[]).geometry.values))
    q = shapely.points(p)

    def distance(formes, q, loin):
        r = np.full(len(q), loin)
        i, d = formes.query_nearest(q, max_distance=loin, return_distance=True, all_matches=False)
        r[i[0]] = d
        return r

    rue = distance(shapely.STRtree(shapely.get_parts(chaussee)), q, 45.)
    mur = distance(murs, q, 6.)
    masque = np.array(Image.open(PRODUITS / "unreal" / "sol" / "T_Sol_Masques.png"))
    herbe = ndi.maximum_filter(H.pousse(masque), 5)
    pave = ndi.maximum_filter(masque[..., 3], 3) > 90                                         # trottoirs pavés du centre
    i, j = np.clip(((CARRE_Y0 + CARRE - p[:, 1]) * 2).astype(int), 0, S.N - 1), np.clip(((p[:, 0] - CARRE_X0) * 2).astype(int), 0, S.N - 1)
    sol = Sol()
    e = np.array([(0, 0), (.7, 0), (-.7, 0), (0, .7), (0, -.7)])
    z = sol((p[:, None] + e).reshape(-1, 2)).reshape(-1, 5)
    plan = np.c_[(z[:, 1] - z[:, 2]) / 1.4, (z[:, 4] - z[:, 3]) / 1.4]                         # montée vers l'est, vers le sud
    pente, creux = np.hypot(*plan.T), np.abs(z[:, 1:].mean(1) - z[:, 0]) + np.abs(z[:, 1] + z[:, 2] - z[:, 3] - z[:, 4]) / 2
    bon = np.isfinite(z).all(1) & (rue > .1) & (rue < 45) & (z.min(1) > .3) & (mur > .02)
    dur = ((herbe[i, j] < .12) & (rue < 5.5)) | (pave[i, j] & (herbe[i, j] < .3))
    place = np.minimum(rue - .10, mur - .05)
    demi = np.minimum(np.clip(pied * .95 + .22, .55, 1.05), place)
    k = bon & dur & (pente < .09) & (creux < .035) & (demi > .40) & ~bananier
    l = bon & ~k & (pente < .30) & (creux < .10) & ~dur & (np.minimum(place, 2.) > .45)
    lignes, table = [], list(MODELES)

    def ajouter(nom, p, z, lacet, large, haut, plan):
        lignes.append((np.array([table.index(x) for x in nom]), p, z, lacet, large, haut, plan))

    # Un carré s'aligne sur sa rue
    n = np.flatnonzero(k)
    b = shapely.get_coordinates(shapely.shortest_line(q[n], shapely.boundary(chaussee))).reshape(-1, 2, 2)
    v = b[:, 1] - b[:, 0]
    ajouter(rng.choice(["pied_carre_a", "pied_carre_b"], len(n)), p[n], z[n, 0], -np.degrees(np.arctan2(v[:, 1], v[:, 0])) + 90 * rng.integers(0, 4, len(n)), demi[n] / COTE, np.ones(len(n)), plan[n])
    n = np.flatnonzero(l)
    ajouter(rng.choice(["pied_terre_a", "pied_terre_b", "pied_terre_c"], len(n)), p[n], z[n, 0] - .01, rng.uniform(0, 360, len(n)), np.minimum(np.clip(pied[n] * 1.15 + .30, .55, 1.5), place[n] + .35), np.ones(len(n)), plan[n])

    # Palmes tombées : sur l'herbe ou la terre, une pour quatre cocotiers
    n = np.flatnonzero(bon & cocotier & ~dur & (pente < .25) & (rng.random(len(t)) < .38))
    a, d = rng.uniform(0, 2 * np.pi, len(n)), rng.uniform(1.3, 2.8, len(n))
    c = p[n] + np.c_[np.cos(a), np.sin(a)] * d[:, None]
    cap = rng.uniform(0, 2 * np.pi, len(n))
    w = np.c_[np.cos(cap), np.sin(cap)]
    forme = shapely.buffer(shapely.linestrings(np.stack([c - 1.7 * w, c + 1.7 * w], 1)), .55)
    libre = ~shapely.intersects(chaussee, forme)
    genes = [murs, D.shapely.STRtree(q)]
    for f in ("mobilier", "osm", "bati", "limites", "rue", "rue_osm"):
        chemin = V.DONNEES_UE / f"instances_{f}.bin"
        if chemin.exists():
            m, o = D.lire(f)
            x = np.array([u.split("SM_")[-1] for u, _ in m])[o["modele"]]
            auto = np.isin(x, list(V.VEHICULES))
            genes.append(shapely.STRtree(shapely.points(en_metres(o[~auto]))))
            if auto.any():
                genes.append(shapely.STRtree(shapely.transform(V.boites(o[auto], x[auto])[2], lambda y: y + V.COIN)))
    f = V.DONNEES_UE / "vie_trottoirs.bin"
    if f.exists():
        x = f.read_bytes()
        m = struct.unpack_from("<6I", x, 4)
        genes.append(shapely.STRtree(shapely.points(np.frombuffer(x, "<f4", m[2] * 5, 28 + 28 * m[1]).reshape(-1, 5)[:, :2].astype("f8") * [1, -1] + ORIGINE)))
    for g in genes:
        libre[g.query(forme, "intersects")[0]] = False
    zc = sol((c[:, None] + np.stack([0 * w, w, -w], 1)).reshape(-1, 2)).reshape(-1, 3)
    zl = sol((c[:, None] + np.stack([gauche(w) * .5, -gauche(w) * .5], 1)).reshape(-1, 2)).reshape(-1, 2)
    libre &= np.isfinite(zc).all(1) & np.isfinite(zl).all(1)
    long, large = (zc[:, 1] - zc[:, 2]) / 2, zl[:, 0] - zl[:, 1]
    libre &= (np.abs(zc[:, 1:].mean(1) - zc[:, 0]) < .04) & (np.hypot(long, large) < .3)
    m = w * long[:, None] + gauche(w) * large[:, None]
    ajouter(rng.choice(["palme_tombee_a", "palme_tombee_b"], int(libre.sum())), c[libre], zc[libre, 0] + .01, -np.degrees(cap[libre]), rng.uniform(.75, 1.05, int(libre.sum())), np.ones(int(libre.sum())), np.c_[m[:, 0], -m[:, 1]][libre])

    r = np.zeros(sum(len(x[0]) for x in lignes), P.T_INSTANCE)
    c = [np.concatenate([x[i] for x in lignes]) for i in range(7)]
    r["modele"], r["z"], r["lacet"], r["large"], r["haut"], r["teinte"] = c[0], 100 * c[2], c[3], c[4], c[5], rng.uniform(.05, .95, len(r))
    r["x"], r["y"] = 100 * (c[1][:, 0] - ORIGINE[0]), 100 * (ORIGINE[1] - c[1][:, 1])
    P.ecrire_instances("pieds", [(f"Arbres/SM_{n}", MODELES[n][2]) for n in table], r, c[6])
    tri = np.array([x["triangles"] for x in json.loads((SORTIE / "pieds.json").read_text(encoding="utf-8"))["objets"]])
    carres = shapely.buffer(shapely.points(c[1][c[0] < 2]), c[4][c[0] < 2] * COTE * .98)
    bilan = {"carres_de_terre": int(k.sum()), "terre_nue": int(l.sum()), "palmes_tombees": int(libre.sum()), "triangles_millions": round(float(tri[c[0]].sum() / 1e6), 2),
             "carres_qui_mordent_la_chaussee": int(shapely.intersects(chaussee, carres).sum()), "carres_qui_touchent_un_mur": int(len(np.unique(murs.query(carres, "intersects")[0])))}
    (RAPPORTS / "pieds.json").write_text(json.dumps(bilan, indent=1, ensure_ascii=False), encoding="utf-8")
    print(json.dumps(bilan, ensure_ascii=False))


def gauche(v):
    return np.stack([-v[..., 1], v[..., 0]], -1)


if __name__ == "__main__":
    for etape in sys.argv[1:] or ["modeles", "poser"]:
        globals()[etape]()
