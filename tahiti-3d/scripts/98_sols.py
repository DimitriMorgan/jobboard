"""Ce que l'on a sous les pieds en ville : caniveaux de béton et terre qui s'y dépose, pied des murs, goudron repris et recousu, regards, taches, traces de pneus,
herbes folles. Tout est déduit, d'après une cinquantaine de vues de rue libres de 2019 et de 2025 ; voir docs/habillage.md.

La place des rues, des bordures, des murs et des clôtures est relevée ; ce script ne la change pas. Rien n'a d'épaisseur : des calques plaqués au sol
(domaine « Deferred Decal » d'Unreal, scripts/ue/usure.py), que la matière du sol, des ponts et des trottoirs reçoit sans une instruction de plus par motif.
Seules les touffes d'herbe ont un volume ; elles restent à l'écart des lignes de marche, des portes et des passages.
Sorties : produits/unreal/sol/T_Sols_D.png et T_Sols_N.png (motifs), produits/gltf/habillage/SM_sols_*.glb, produits/gltf/habillage_sols.json,
          produits/modeles/sols/*.glb, Donnees/instances_sols.bin, docs/rapports/sols.json
Usage : python scripts/98_sols.py [images] [modeles] [poser]          après 95_chaussee.py et 76c_pieds.py ; deux minutes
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
from scipy.spatial import cKDTree

from commun import CARRE, CARRE_X0, CARRE_Y0, ORIGINE, PRODUITS, RAPPORTS

R, F, P, V = (importlib.import_module(n) for n in ("78_rues", "87_volumes", "76_planter", "88_vie"))
S = R.S
SOL = PRODUITS / "unreal" / "sol"
MODELES = PRODUITS / "modeles" / "sols"
LEVE = .006                             # m au-dessus du sol : sous la peinture (78_rues.py), qui reste lisible
CANIVEAU, PIED = .30, .42               # m de large
PART_BETON = .6, .85                    # part des rues à caniveau de béton : partout, au centre
CASE, COTE = 512, 4                     # motifs : pixels par case, cases par côté
TENUE = .04                         # m : écart au sol affiché, au milieu d'un triangle, au-delà duquel rien n'est posé
HERBES = {"touffe_a": (1, 45.), "touffe_b": (2, 45.), "touffe_c": (3, 60.)}
TEINTES = {"feuille": (.085, .135, .035), "seche": (.27, .20, .095), "ecorce": (.16, .12, .08)}
(REGARD, REGARD_BETON, PLAQUES, PETITE, HUILE, PNEU, RUSTINE, GRAVIER, GOMMES) = (0, 1, 2, 3, (4, 5, 6, 7), (8, 9), (10, 11), (12, 13), 14)


# ---------------------------------------------------------------- motifs

def bruit(rng, n, s):
    b = ndi.gaussian_filter(rng.standard_normal((n, n), "f4"), s, mode="wrap")
    return b / b.std()


def marche(a, b, x):
    t = np.clip((x - a) / (b - a), 0, 1)
    return t * t * (3 - 2 * t)


def fonte(rng, y, x, n):
    """Teinte et relief d'une plaque de fonte : pavés en damier, dessus poli, creux terreux."""
    k = 22
    u, v = np.abs((x * k) % 1 - .5), np.abs((y * k) % 1 - .5)
    plot = marche(.40, .32, np.maximum(u, v)) * ((np.floor(x * k) + np.floor(y * k)) % 2)
    ton = (.058 + .042 * plot + .010 * bruit(rng, n, 9) + .006 * bruit(rng, n, 1))[..., None] * (1., .90, .78)
    return ton, plot * 1.2


def images():
    """Seize motifs : couleur et opacité ; relief et rugosité."""
    n = CASE
    D, H, G = np.zeros((COTE * n, COTE * n, 4), "f4"), np.zeros((COTE * n, COTE * n), "f4"), np.full((COTE * n, COTE * n), .85, "f4")
    y, x = (np.mgrid[:n, :n] + .5) / n - .5
    for k in range(COTE * COTE):
        rng = np.random.default_rng(980 + k)
        s = np.s_[k // COTE * n:(k // COTE + 1) * n, k % COTE * n:(k % COTE + 1) * n]
        r, ang = np.hypot(x, y), np.arctan2(y, x)
        c, a, h, g = np.zeros((n, n, 3), "f4"), np.zeros((n, n), "f4"), np.zeros((n, n), "f4"), np.full((n, n), .85, "f4")
        net = 1.5 / n
        if k in (REGARD, REGARD_BETON, PLAQUES, PETITE):
            ton, plot = fonte(rng, y, x, n)
            beton = (.20 + .012 * bruit(rng, n, 2) + .018 * bruit(rng, n, 20))[..., None] * (1., .95, .86)
            if k in (REGARD, REGARD_BETON):
                q = 1. if k == REGARD else .74
                dedans, cadre = marche(net, -net, r - .400 * q), marche(net, -net, r - .455 * q)
                fente = np.exp(-((r - .407 * q) / .006) ** 2)
                cle = np.maximum(*(marche(.020, .012, np.hypot(x * q ** -1 - e, y)) for e in (-.26, .26)))
                dehors = marche(net, -net, np.maximum(np.abs(x), np.abs(y)) - .475) if k == REGARD_BETON else cadre
            else:                                       # deux trappes dans un cadre, ou une seule petite
                nb = 2 if k == PLAQUES else 1
                u = np.abs(((x + .5) * nb) % 1 - .5) / nb
                bord = np.maximum(u - (.5 / nb - .045), np.abs(y) - .44)
                dedans, cadre = marche(net, -net, bord), marche(net, -net, np.maximum(np.abs(x), np.abs(y)) - .480)
                fente = np.exp(-((bord - .004) / .006) ** 2)
                cle = np.maximum(*(marche(.018, .010, np.hypot(u, y - e)) for e in (-.30, .30)))
                dehors = cadre
            ton = np.where(dedans[..., None] > .5, ton, (.088 + .01 * bruit(rng, n, 3))[..., None] * (1., .90, .78))
            c = beton * (1 - cadre[..., None]) + ton * cadre[..., None] if k == REGARD_BETON else ton
            sale = marche(.2, 1.6, bruit(rng, n, 26))[..., None]
            c = c * (1 - .45 * sale) + np.array([.105, .072, .045]) * .45 * sale
            c = c * (1 - .9 * np.maximum(fente, cle)[..., None])
            a, h = dehors, plot * dedans - 2.5 * fente - 2 * cle
            g = np.where(cadre > .5, .55 + .2 * sale[..., 0], .85)
        elif k in HUILE:
            f = np.zeros((n, n))
            for _ in range(rng.integers(3, 7)):
                m, e = rng.normal(0, .10, 2), rng.uniform(.045, .13)
                f += rng.uniform(.5, 1) * np.exp(-(((x - m[0]) / e) ** 2 + ((y - m[1]) / (e * rng.uniform(.7, 1.3))) ** 2))
            for _ in range(rng.integers(12, 40)):       # gouttes
                m, e = rng.normal(0, .17, 2), rng.uniform(.004, .014)
                f += .9 * np.exp(-(((x - m[0]) ** 2 + (y - m[1]) ** 2) / e ** 2) ** 2)
            f *= 1 + .28 * bruit(rng, n, 7) + .12 * bruit(rng, n, 2)
            a = (.72 * marche(.22, .85, f) + .16 * marche(.05, .3, f)) * marche(.49, .38, r)
            c[:] = (.020, .018, .016)
            g = .85 - .40 * marche(.4, 1., f)
        elif k in PNEU:                                 # une roue, en long : la gomme s'épaissit vers l'arrêt
            t = x + .5
            f = sum(np.exp(-((y - o + .02 * np.sin(5 * t + k)) / .055) ** 2) for o in (-.17, 0., .17)) + .5 * marche(.30, .22, np.abs(y))
            a = .62 * np.clip(f, 0, 1) * marche(0, .55, t) * marche(1., .96, t) * np.clip(.75 + .22 * bruit(rng, n, 5) + .18 * bruit(rng, n, 1), 0, 1)
            c[:] = (.022, .021, .021)
        elif k in RUSTINE:                              # nid-de-poule rebouché à la pelle
            bord = .33 + .035 * np.sin(2 * ang + rng.uniform(0, 6)) + .025 * np.sin(3 * ang + rng.uniform(0, 6)) + .012 * np.sin(7 * ang + rng.uniform(0, 6)) + .008 * bruit(rng, n, 4)
            grain = bruit(rng, n, 1.3)
            a = marche(.012, -.004, r - bord - .006 * grain) * .96
            c = (.040 + .010 * grain + .006 * bruit(rng, n, 16))[..., None] * (1., .98, .95)
            c *= 1 - .55 * np.exp(-((r - bord + .012) / .012) ** 2)[..., None]
            h = .5 * grain + 7 * marche(.02, -.07, r - bord)
        elif k in GRAVIER:
            e, f = 3, np.zeros((n, n), "f4")
            m = rng.normal(0, .17, (2600, 2)) * (1.25, .8)
            for (u, v), w in zip(m[(np.abs(m) < .47).all(1)], rng.uniform(.0022, .0075, 2600)):
                i, j, q = int((v + .5) * n), int((u + .5) * n), int(w * n) + 2
                z = np.s_[max(i - q, 0):i + q + 1, max(j - q, 0):j + q + 1]
                d = np.hypot(x[z] - u, (y[z] - v) * rng.uniform(.8, 1.4)) / w
                p = d < 1
                c[z][p] = np.array([(.20, .18, .15), (.13, .12, .11), (.155, .105, .07), (.26, .24, .20)][rng.integers(4)]) * rng.uniform(.75, 1.15)
                f[z] = np.maximum(f[z], np.clip(1.15 - d, 0, 1) * w * 900)
                a[z] = np.maximum(a[z], marche(1.05, .8, d))
            sable = .55 * marche(.9, 0, np.hypot(x / 1.25, y / .8) / .32 + .25 * bruit(rng, n, 12)) * np.clip(.6 + .3 * bruit(rng, n, 1), 0, 1)
            c = np.where(a[..., None] > .2, c, (.165, .118, .078))
            a, h = np.maximum(a, sable), f
        elif k == GOMMES:                               # vieilles gommes à mâcher écrasées
            for u, v in rng.uniform(-.46, .46, (46, 2)):
                w = rng.uniform(.0035, .0085)
                d = np.hypot(x - u, (y - v) * rng.uniform(.75, 1.3)) / w + .12 * bruit(rng, n, 2)
                p = marche(1.1, .8, d)
                c = c * (1 - p[..., None]) + np.array(rng.choice([.030, .055, .22], p=[.55, .3, .15])) * p[..., None]
                a = np.maximum(a, .75 * p)
        D[s], H[s], G[s] = np.dstack([c, a]), h, g
        # La teinte des bords transparents déborde : de loin, l'image réduite y mêlerait du noir
        if 0 < (a > .05).mean() < 1:
            i = ndi.distance_transform_edt(a <= .05, return_distances=False, return_indices=True)
            D[s][..., :3] = D[s][..., :3][i[0], i[1]]
    dx, dy = np.gradient(ndi.gaussian_filter(H, .7))[::-1]
    v = np.dstack([-dx * .45, -dy * .45, np.ones_like(dx)])
    v /= np.linalg.norm(v, axis=-1, keepdims=True)
    lin = np.clip(D[..., :3], 0, 1)
    srgb = np.where(lin <= .0031308, lin * 12.92, 1.055 * lin ** (1 / 2.4) - .055)
    SOL.mkdir(parents=True, exist_ok=True)
    Image.fromarray((np.dstack([srgb, np.clip(D[..., 3], 0, 1)]) * 255).round().astype("u1")).save(SOL / "T_Sols_D.png", compress_level=2)
    Image.fromarray((np.dstack([v[..., :2] * .5 + .5, np.clip(G, 0, 1)]) * 255).round().astype("u1")).save(SOL / "T_Sols_N.png", compress_level=2)
    print("motifs", D.shape)


def modeles():
    """Herbes folles d'un pied de mur : lames courtes, vertes et sèches. La même matière que les feuillages (ue/vegetation.py)."""
    A = importlib.import_module("76c_pieds").A
    MODELES.mkdir(parents=True, exist_ok=True)
    fiches = []
    for nom, (graine, loin) in HERBES.items():
        a = A.Arbre(9800 + graine)
        a.nom, al = nom, a.al
        nb, rayon, haut = {1: (34, .05, .11), 2: (52, .09, .19), 3: (60, .20, .09)}[graine]
        t, d = al.uniform(0, 6.283, nb), rayon * al.random(nb) ** .6
        q = np.c_[d * np.cos(t), np.full(nb, -.012), d * np.sin(t)]
        penche = np.c_[np.cos(t), np.zeros(nb), np.sin(t)] * al.uniform(.15, .95, nb)[:, None] + al.normal(0, .18, (nb, 3))
        sec = al.random(nb) < .28
        for v, teinte in ((~sec, "verte"), (sec, "seche")):
            k = int(v.sum())
            a.feuilles("lame", q[v], A.unite(penche[v] * [1, 0, 1] + [0, 1, 0]), al.normal(0, 1, (k, 3)), haut * al.uniform(.45, 1.15, k), .007, teinte, al.random(k))
        if graine != 1:                                  # une plante à feuilles larges au milieu
            k = 9
            t = np.arange(k) * 2.4 + al.uniform(0, 6)
            w = np.c_[np.cos(t), al.uniform(.25, .9, k), np.sin(t)]
            a.feuilles("lancee", np.c_[.01 * np.cos(t), np.full(k, .004), .01 * np.sin(t)], A.unite(w), np.tile([0., 1., 0.], (k, 1)), al.uniform(.07, .12, k), al.uniform(.022, .034, k), "verte", al.random(k), galbe=.2)
        k = 3                                            # brins secs
        w = np.c_[al.normal(0, .3, k), np.ones(k), al.normal(0, .3, k)] * haut * .9
        o = np.c_[al.normal(0, rayon / 3, k), np.full(k, -.01), al.normal(0, rayon / 3, k)]
        a.rameaux(o, o + w, .0018)
        parties = A.terminer(a, np.zeros(3), np.array([1., .5, 1.]))
        for p in parties:
            p["couleurs"][:, 1] = 190
            p["couleurs"][:, 3] = 0
            p["couleur"] = TEINTES["feuille"]
        R.ecrire_glb(MODELES / f"{nom}.glb", parties)
        fiches.append({"nom": nom, "fichier": f"{nom}.glb", "couleurs": TEINTES, "matieres": [p["nom"] for p in parties], "triangles": int(sum(len(p["triangles"]) for p in parties)), "efface_m": loin})
    (MODELES / "sols.json").write_text(json.dumps({"objets": fiches}, indent=1, ensure_ascii=False), encoding="utf-8")
    print([(f["nom"], f["triangles"], f["matieres"]) for f in fiches])


# ---------------------------------------------------------------- pose

def hache(p, sel=0.):
    """Entre 0 et 1, toujours le même au même endroit."""
    p = np.asarray(p, "f8") - (CARRE_X0, CARRE_Y0)
    return np.abs(np.sin(np.round(p, 1) @ (12.9898, 78.233) + sel * 37.719) * 43758.5453) % 1


def onde(p, sel=0.):
    """Bruit lisse de 0 à 1, à deux échelles : trois et douze mètres."""
    x, y = (np.asarray(p, "f8") - (CARRE_X0, CARRE_Y0)).T
    return .5 + .22 * np.sin(x / 1.9 + 2.1 * np.sin(y / 3.7 + sel)) * np.sin(y / 2.3 + 1.7 * np.sin(x / 4.1 - sel)) + .28 * np.sin(x / 8.3 + sel + 2 * np.sin(y / 13.)) * np.sin(y / 7.1 + 2 * np.sin(x / 11.))


class Terrain:
    """Ce que toutes les poses consultent."""

    def __init__(self):
        lire = lambda n: shapely.from_wkb((S.SORTIE / f"{n}.wkb").read_bytes())
        self.sol = importlib.import_module("maillage").Sol()
        self.rue, self.bordures = lire("chaussee"), lire("bordures")
        shapely.prepare(self.rue)
        q = [shapely.get_coordinates(l) for l in shapely.get_parts(shapely.boundary(shapely.get_parts(self.rue)))]
        self.bord = shapely.STRtree(shapely.linestrings(np.concatenate([np.stack([x[:-1], x[1:]], 1) for x in q])))
        z = np.load(S.SORTIE / "passages.npy")
        n = np.c_[-z[:, 3], z[:, 2]]
        self.passages, self.zebres = z, shapely.polygons(np.stack([z[:, :2] + s * n * z[:, k, None] + e * z[:, 2:4] * (z[:, 6, None] / 2 + .4) for s, k, e in ((1, 4, 1), (-1, 5, 1), (-1, 5, -1), (1, 4, -1))], 1))
        self.pleins = shapely.STRtree(R.terre_pleins(self.rue))
        self.avaloirs = np.load(S.SORTIE / "avaloirs.npy")
        self.bati = shapely.STRtree(np.concatenate([shapely.force_2d(gpd.read_file(PRODUITS / f"{f}.gpkg", columns=[]).geometry.values) for f in ("batiments", "batiments_osm")]))
        self.centre = S.quartiers()["centre"]
        shapely.prepare(self.centre)
        self.feuilles = np.array(Image.open(SOL / "T_Sol_Trafic.png"))[..., 1] / 255.
        # Une rue porte ou non un caniveau de béton : tirage par nom
        g = S.couche("routes", ["nom"])
        self.axes, qui = shapely.get_coordinates(shapely.segmentize(shapely.force_2d(g.geometry.values), 5.), return_index=True)
        noms = g.nom.astype(str).where(g.nom.notna() & (g.nom.astype(str).str.len() > 3), g.index.astype(str)).values
        rang = np.unique(noms, return_inverse=True)[1]
        self.tirage, self.pres = np.random.default_rng(98).uniform(size=rang.max() + 1)[rang[qui]], cKDTree(self.axes)

    def loin(self, p):
        """Distance au bord de rue le plus proche."""
        return self.bord.query_nearest(shapely.points(p), return_distance=True, all_matches=False)[1]

    def feuillage(self, p):
        i, j = ((CARRE_Y0 + CARRE - p[:, 1]) / 2).astype(int), ((p[:, 0] - CARRE_X0) / 2).astype(int)
        return self.feuilles[np.clip(i, 0, len(self.feuilles) - 1), np.clip(j, 0, len(self.feuilles) - 1)]

    def dans_un_mur(self, p):
        r = np.zeros(len(p), bool)
        r[self.bati.query(shapely.points(p), "intersects")[0]] = True
        return r


def colle(T, q, z, tri):
    """Triangles qui touchent le sol affiché en leur milieu, à TENUE près : ni pont, ni marche, ni trémie enjambés."""
    return np.abs(np.nan_to_num(z[tri].mean(1) - T.sol(q[tri].mean(1)), nan=9.)) < TENUE


def bande(T, tas, nom, a, b, za, zb, u, v, c, garde):
    """Ruban entre deux lignes de points, moins les intervalles refusés ; coupé tous les 40 points pour aller dans sa tuile."""
    n = len(a)
    i = np.arange(n - 1)
    garde = garde & np.all([colle(T, np.r_[a, b], np.r_[za, zb], np.c_[x]) for x in ((i, i + 1, n + i), (n + i, i + 1, n + i + 1))], 0)
    lab, n = ndi.label(garde)
    for (s,) in ndi.find_objects(lab):
        for i in range(s.start, s.stop, 40):
            k = slice(i, min(i + 40, s.stop) + 1)
            R.ruban(tas, nom, [a[k], b[k]], [za[k] + LEVE, zb[k] + LEVE], R.HAUT, u[k], v, np.tile(c[k], (2, 1)))


def octets(*x):
    return (np.clip(np.stack(np.broadcast_arrays(*x), -1), 0, 1) * 255).round().astype("u1")


def caniveaux(T, tas):
    """Au pied de chaque bordure : béton coulé par longueurs d'un mètre dans une partie des rues, terre et feuilles partout. Interrompu à chaque avaloir."""
    grilles, km, beton_km = shapely.STRtree(shapely.points(T.avaloirs)), 0, 0
    for l in shapely.get_parts(shapely.line_merge(shapely.multilinestrings([x for x in shapely.get_parts(T.bordures) if x.geom_type == "LineString"]))):
        if l.length < 3:
            continue
        s = np.linspace(0, l.length, int(np.ceil(l.length)) + 1)
        k = grilles.query(l, predicate="dwithin", distance=.7)
        a = l.project(shapely.points(T.avaloirs[k])) if len(k) else np.zeros(0)
        s = np.unique(np.clip(np.r_[s, a - .53, a + .53], 0, l.length))
        p = shapely.get_coordinates(shapely.line_interpolate_point(l, s))
        _, n = R.normales(p)
        if shapely.contains_xy(T.rue, *(p + n * .25).T).mean() < .5:
            n = -n                                      # vers la rue
        b = p + n * CANIVEAU
        za, zb = T.sol(p + n * .01), T.sol(b)
        bon = shapely.contains_xy(T.rue, *(p + n * (CANIVEAU - .05)).T) & (np.abs(za - zb) < .10)
        m = (s[1:] + s[:-1]) / 2
        garde = bon[1:] & bon[:-1] & (np.abs(np.diff(za)) < .3) & (np.abs(m[:, None] - a).min(1, initial=9) > .52)
        tirage = T.tirage[T.pres.query(p)[1]]
        centre = shapely.contains_xy(T.centre, *p.T)
        beton = ndi.median_filter((tirage < np.where(centre, PART_BETON[1], PART_BETON[0])).astype("u1"), 15, mode="nearest")
        sale = .16 + .52 * onde(p, 3.) + .55 * T.feuillage(p) - .12 * centre
        bande(T, tas, "Caniveau", p, b, za, zb, s, (0, CANIVEAU), octets(beton, sale, 0., 1.), garde)
        km += np.diff(s)[garde].sum()
        beton_km += np.diff(s)[garde & (beton[1:] > 0)].sum()
    return {"caniveaux_km": round(float(km) / 1000, 1), "dont_en_beton_km": round(float(beton_km) / 1000, 1)}


def facades(T):
    """Murs de bâtiment qui regardent une rue à moins de 9 m, et ce qui s'y ouvre au sol : (de, à, balayé)."""
    g, r = PRODUITS / "gltf", []
    for t in json.loads((g / "batiments.json").read_text(encoding="utf-8"))["tuiles"]:
        for m in F.murs(F.lire(g / t["fichier"])["Mur"], np.array([t["est"], t["nord"], 0.])):
            c = m["a"] + m["t"] * m["L"] / 2
            if m["L"] > .5 and shapely.dwithin(T.rue, shapely.Point(c), 9.) and T.rue.intersects(shapely.LineString([c, c + m["n"] * 9.])):
                trous = []
                for i, e, nature, u, l, *_ in F.travees(m):
                    if nature == 4:                     # une vitrine : sa porte est ouverte, le reste seulement balayé (92b_poser_rue.devant_les_portes)
                        k = max(1, round(l / 1.5))
                        d = u + int(F.hasard(i * 2.3 + 37.3, e * 2.3 + 37.3, m["teinte"]) * round(l / 1.5)) * l / k
                        trous += [(d, d + l / k, True), (u, u + l, False)]
                    elif nature in (2, 5):
                        trous.append((u, u + l, True))
                r.append((m, trous))
    return r


def pieds_de_mur(T, tas):
    """Terre rejaillie, sable et humidité au pied des façades et des clôtures du côté de la rue. Rien devant une porte. Rend les points où l'herbe peut pousser."""
    A, B, U, C, qui = [], [], [], [], []
    def ajouter(p, n, u, sale):
        A.append(p + n * .005), B.append(p + n * PIED), U.append(u), C.append(sale), qui.append(np.full(len(p), len(qui)))
    km = 0
    for m, trous in facades(T):
        ferme = sorted((a - .08, b + .08) for a, b, porte in trous if porte)
        x, libres = 0., []
        for a, b in [*ferme, (m["L"], m["L"])]:
            if a - x > .25:
                libres.append((x, a))
            x = max(x, b)
        for a, b in libres:
            u = np.linspace(a, b, max(2, int(np.ceil((b - a) / 1.5)) + 1))
            balaye = np.zeros(len(u), bool)
            for g, d, porte in trous:
                balaye |= ~np.bool_(porte) & (u > g - .1) & (u < d + .1)
            p = m["a"] + m["t"] * u[:, None]
            ajouter(p, np.tile(m["n"], (len(u), 1)), u, np.where(balaye, .10, .30 + .55 * onde(p, 1.)))
            pose = m["z0"] + m["bas"]
            C[-1] = np.c_[C[-1], np.full(len(u), pose)]
    nb = len(A)
    g = S.couche("constructions_lineaires")
    g = g.geometry[g.sous_categorie.isin(["MUR", "CLOTURE", "MUR_SOUTENEMENT"])].values
    for l in shapely.get_parts(shapely.difference(shapely.intersection(g, S.CARRE_BOITE.buffer(-.8)), R.SANS_MUR)):
        if l.length < 1.5 or not shapely.dwithin(T.rue, l, 6.):
            continue
        p = R.points(l, 1.5)
        _, n = R.normales(p)
        n = n if T.loin(p + .5 * n).mean() < T.loin(p - .5 * n).mean() else -n
        ajouter(p + n * .085, n, R.longueurs(p), np.c_[.42 + .58 * onde(p, 2.), np.full(len(p), -99.)])
    k = np.concatenate(qui)
    a, b, u, c = np.concatenate(A), np.concatenate(B), np.concatenate(U), np.concatenate(C)
    za, zb = T.sol(a), T.sol(b)
    rue = np.where(shapely.contains_xy(T.rue, *a.T), 0, T.loin(a))
    bon = (np.abs(za - zb) < .12) & (rue < 9) & (rue > PIED + .16) & ~T.dans_un_mur(b) & (c[:, 1] < za + .12)          # un mur suspendu n'a pas de pied
    garde = (k[1:] == k[:-1]) & bon[1:] & bon[:-1] & (np.abs(np.diff(za)) < .35)
    km = [np.hypot(*np.diff(a, axis=0).T)[garde & s].sum() / 1000 for s in (k[1:] < nb, k[1:] >= nb)]
    sale = np.clip(c[:, 0] + .25 * T.feuillage(a), 0, 1)
    bande(T, tas, "Caniveau", a, b, za, zb, u, (0, PIED), octets(0., sale, 1., 1.), garde)
    n = (b - a) / np.maximum(np.hypot(*(b - a).T), 1e-6)[:, None]
    m = np.flatnonzero(garde)
    return {"pied_des_facades_km": round(float(km[0]), 1), "pied_des_clotures_km": round(float(km[1]), 1)}, (a[m], a[m + 1], n[m], sale[m])


def nappe(tas, nom, T, axe, n, o0, o1, ton, joint=.10, alpha=1.):
    """Pièce de goudron le long d'un axe, de o0 à o1 en travers. Le vert du sommet vaut 1 au bord et 0 à `joint` : la matière y trace le joint de bitume."""
    s = R.longueurs(axe)
    large = float(np.mean(o1 - o0))
    f = np.unique(np.r_[0, joint / large, np.linspace(joint / large, 1 - joint / large, max(2, int(np.ceil((large - 2 * joint) / 1.2)) + 1)), 1])
    o = o0[:, None] + (o1 - o0)[:, None] * f
    q = axe[:, None] + n[:, None] * o[..., None]
    k, m = o.shape
    bord = np.zeros((k, m))
    bord[[0, -1]] = 1
    bord[:, [0, -1]] = 1
    q = q.reshape(-1, 2)
    i = (np.arange(k - 1)[:, None] * m + np.arange(m - 1)).ravel()
    tri = np.concatenate([np.c_[i, i + m, i + 1], np.c_[i + 1, i + m, i + m + 1]])
    e = q[tri[0]]
    if (e[1, 0] - e[0, 0]) * (e[2, 1] - e[0, 1]) - (e[1, 1] - e[0, 1]) * (e[2, 0] - e[0, 0]) < 0:
        tri = tri[:, ::-1]
    z = T.sol(q)
    if not colle(T, q, z, tri).all():
        return False
    tas.ajouter(nom, np.c_[q, z + LEVE], tri, np.tile(R.HAUT, (len(q), 1)), np.c_[np.repeat(s, m), o.ravel()], octets(np.full(k * m, ton), bord.ravel(), 0., alpha))
    return True


def troncons():
    """Axes des rues tous les mètres, avec la largeur à gauche et à droite."""
    t, d = np.load(S.SORTIE / "troncons.npz"), 0
    for classe, f in zip(t["classe"], t["fin"]):
        q, d = t["points"][d:f], f
        if classe == "PIETON" or len(q) < 3:
            continue
        s = R.longueurs(q[:, :2])
        if s[-1] < 12:
            continue
        x = np.arange(0, s[-1], 1.)
        p = np.c_[np.interp(x, s, q[:, 0]), np.interp(x, s, q[:, 1])]
        p = ndi.gaussian_filter1d(p, 2, axis=0, mode="nearest")
        yield str(classe), p, R.normales(p)[1], np.interp(x, s, q[:, 2]), np.interp(x, s, q[:, 3])


def reprises(T, tas, rng):
    """Tranchées rebouchées, pièces de goudron, sections refaites, fissure du milieu. Rend les formes posées."""
    fiches, formes = [], []
    for classe, p, n, g, d in troncons():
        fin = len(p) - 1
        s = rng.exponential(22.)
        while s < fin - 3:
            large = float(np.interp(s, np.arange(len(p)), g + d))
            q = rng.random()
            marge = .42
            if q < .34:                                 # pièce rectangulaire
                L, W = rng.uniform(1.1, 5.), rng.uniform(.8, min(2.6, max(large * .45, .85)))
                c = rng.uniform(-1, 1) * (large - W - 2 * marge) / 2
                genre = 0
            elif q < .62:                               # tranchée en travers, d'un bord à l'autre
                L, W, c, genre = rng.uniform(.45, .8), None, 0., 1
            elif q < .84:                               # tranchée en long
                L, W = rng.uniform(10, 42), rng.uniform(.5, .9)
                c, genre = rng.choice([-1, 1]) * max(large / 2 - marge - W / 2 - rng.uniform(.1, 1.2), 0), 2
            else:                                       # section refaite sur toute la largeur
                L, W, c, genre = rng.uniform(12, 38), None, 0., 3
            a, b = s, min(s + L, fin - 1.)
            s = b + rng.exponential(34.) + 2
            if b - a < min(L, 4.) * .9 or large < 3:
                continue
            j = .10 if genre != 3 else .12
            x = np.unique(np.r_[a, a + j, np.arange(np.ceil(a + j + .3), b - j - .3), b - j, b])
            i = np.arange(len(p))
            ax = np.c_[np.interp(x, i, p[:, 0]), np.interp(x, i, p[:, 1])]
            nn = np.c_[np.interp(x, i, n[:, 0]), np.interp(x, i, n[:, 1])]
            gg, dd = np.interp(x, i, ndi.gaussian_filter1d(g, 3)), np.interp(x, i, ndi.gaussian_filter1d(d, 3))
            m = (gg - dd) / 2
            o0, o1 = (m + c - W / 2, m + c + W / 2) if W else (-dd + marge, gg - marge)
            if (o1 - o0).min() < .4:
                continue
            f = shapely.Polygon(np.concatenate([ax + nn * o0[:, None], (ax + nn * o1[:, None])[::-1]]))
            if f.is_valid:
                ton = rng.choice([rng.uniform(0, .25), rng.uniform(.35, .6), rng.uniform(.7, 1.)], p=[.45, .35, .20])
                fiches.append((genre, ax, nn, o0, o1, ton, j)), formes.append(f)
    formes = np.array(formes, object)
    place = shapely.simplify(T.rue, .02).buffer(-.30)
    shapely.prepare(place)
    dedans = shapely.contains(place, formes)
    genes = shapely.STRtree(np.concatenate([T.zebres, shapely.buffer(shapely.points(T.avaloirs), 1.)]))
    dedans[genes.query(formes, "intersects")[0]] = False
    i, j = shapely.STRtree(formes).query(formes, "dwithin", distance=.4)
    pris = np.zeros(len(formes), bool)
    voisins = {}
    for u, v in zip(i[i > j], j[i > j]):
        voisins.setdefault(u, []).append(v)
    for u in range(len(formes)):                        # la première posée l'emporte
        pris[u] = dedans[u] and not any(pris[v] for v in voisins.get(u, ()))
    compte = np.zeros(4, int)
    for u in np.flatnonzero(pris):
        genre, ax, nn, o0, o1, ton, joint = fiches[u]
        pris[u] = nappe(tas, "Reprise", T, ax, nn, o0, o1, ton, joint)
        compte[genre] += pris[u]
    posees, fissures = shapely.STRtree(formes[pris]), 0.
    # La fissure du milieu suit le joint entre les deux bandes du finisseur
    for classe, p, n, g, d in troncons():
        if (g + d).mean() < 5 or len(p) < 24 or hache(p[0], 5.) > .5:
            continue
        p, n, m = p[5:-5], n[5:-5], ((g - d) / 2)[5:-5]
        q = p + n * m[:, None]
        z = [T.sol(q + n * e) for e in (-.10, .10)]
        bon = shapely.contains_xy(T.rue, *q.T) & np.isfinite(z[0]) & np.isfinite(z[1])
        pt = shapely.points(q)
        for a in (posees, shapely.STRtree(T.zebres)):
            bon[a.query(pt, "dwithin", distance=.5)[0]] = False
        bon &= onde(q, 7.) > .36
        s = np.arange(len(q)) * 1.
        garde = bon[1:] & bon[:-1]
        bande(T, tas, "Reprise", q - n * .10, q + n * .10, *z, s + 50 * hache(q[0]), (-.10, .10), octets(.5, 0., 1., .55 + .4 * onde(q, 8.)), garde)
        fissures += garde.sum()
    return dict(zip(("pieces_de_goudron", "tranchees_en_travers", "tranchees_en_long", "sections_refaites"), compte.tolist())) | {"fissures_km": round(fissures / 1000, 1)}, formes[pris]


def carreaux(T, tas, p, cap, L, W, motif, teinte, alpha):
    """Motifs de T_Sols_D posés à plat, quatre mailles chacun pour suivre le sol. Rend ceux qui sont posés."""
    n = len(p)
    u, v = np.meshgrid([0, .5, 1], [0, .5, 1], indexing="ij")
    u, v = u.ravel(), v.ravel()
    c, s = np.cos(cap), np.sin(cap)
    d, e = np.c_[c, s], np.c_[-s, c]
    q = p[:, None] + d[:, None] * ((u - .5) * np.asarray(L)[:, None])[..., None] + e[:, None] * ((v - .5) * np.asarray(W)[:, None])[..., None]
    z = T.sol(q.reshape(-1, 2)).reshape(n, 9)
    ok = np.isfinite(z).all(1) & (np.abs(z - z[:, 4:5]).max(1) < .10 + .06 * np.maximum(L, W))
    tri = np.concatenate([[(3 * i + j, 3 * i + 3 + j, 3 * i + 1 + j), (3 * i + 1 + j, 3 * i + 3 + j, 3 * i + 4 + j)] for i in (0, 1) for j in (0, 1)])
    ok &= np.all([colle(T, q.reshape(-1, 2), z.ravel(), 9 * np.arange(n)[:, None] + x) for x in tri], 0)
    motif = np.asarray(motif)
    marge = 3 / CASE
    uv = np.stack([(motif % COTE)[:, None] + marge + (1 - 2 * marge) * u, (motif // COTE)[:, None] + marge + (1 - 2 * marge) * (1 - v)], -1) / COTE
    for k in np.flatnonzero(ok):
        tas.ajouter("Tache", np.c_[q[k], z[k] + LEVE + .001], tri, np.tile(R.HAUT, (9, 1)), uv[k], (*(np.array(teinte[k]) * 255).round().astype(int), int(255 * alpha[k])))
    return ok


def taches(T, tas, rng, formes):
    """Regards, plaques, rustines, huile sous les voitures garées, traces de freinage avant les passages, gravier."""
    lot, compte = [], {}
    reprises_, zebres = shapely.STRtree(formes), shapely.STRtree(T.zebres)
    grilles = cKDTree(T.avaloirs)

    def poser(nom, p, cap, L, W, motif, teinte=1., alpha=1., marge=.0, ou="rue"):
        p = np.asarray(p, "f8").reshape(-1, 2)
        n = len(p)
        if not n:
            return
        L, W, motif, teinte, alpha = (np.broadcast_to(x, n) for x in (L, W, motif, teinte, alpha))
        c, s = np.cos(cap), np.sin(cap)
        d, e = np.c_[c, s] * L[:, None] / 2, np.c_[-s, c] * W[:, None] / 2
        f = shapely.polygons(np.stack([p + d + e, p - d + e, p - d - e, p + d - e], 1))
        ok = shapely.contains(T.rue, f) if ou == "rue" else ~shapely.intersects(T.rue, f) if ou == "trottoir" else np.ones(n, bool)
        if marge is not None:
            ok[reprises_.query(f, "dwithin", distance=marge)[0]] = False
            ok[zebres.query(f, "dwithin", distance=marge)[0]] = False
        ok &= grilles.query(p)[0] > 1.1
        ok[T.bati.query(f, "intersects")[0]] = False
        ok[T.pleins.query(shapely.points(p), "dwithin", distance=.6)[0]] = False
        i = np.flatnonzero(ok)
        ok = carreaux(T, tas, p[i], np.asarray(cap)[i], L[i], W[i], motif[i], np.repeat(teinte[i, None], 3, 1), alpha[i])
        compte[nom] = compte.get(nom, 0) + int(ok.sum())
        lot.append(f[i][ok])

    regards, rustines, gravier = [], [], []
    for classe, p, n, g, d in troncons():
        fin, i = len(p), np.arange(len(p))
        for liste, pas in ((regards, 38.), (rustines, 55.), (gravier, 60.)):
            s = rng.uniform(.2, 1.) * pas
            while s < fin - 2:
                k = int(s)
                l = g[k] + d[k]
                nb = int(np.clip(round(l / 3.3), 1, 4))
                voie = l * (rng.integers(nb) + .5) / nb - d[k]
                o = {38.: voie + rng.normal(0, .35), 55.: voie + rng.choice([-.76, .76]) + rng.normal(0, .15), 60.: rng.choice([-d[k] + .75, g[k] - .75])}[pas]
                liste.append((*(p[k] + n[k] * o), np.arctan2(-n[k, 0], n[k, 1])))
                s += pas * rng.uniform(.5, 1.6)
    q = np.array(regards)
    beton = rng.random(len(q)) < .4
    poser("regards", q[:, :2], q[:, 2] + rng.normal(0, .05, len(q)), np.where(beton, .98, .80), np.where(beton, .98, .80), np.where(beton, REGARD_BETON, REGARD), rng.uniform(.75, 1., len(q)) * np.where(beton, .65, 1.), marge=.25)
    q = np.array(rustines)
    L = rng.uniform(.5, 1.25, len(q))
    poser("nids_de_poule_rebouches", q[:, :2], q[:, 2] + rng.normal(0, .3, len(q)), L * 1.3, L * rng.uniform(.7, 1., len(q)), rng.choice(RUSTINE, len(q)), rng.uniform(.8, 1., len(q)), marge=.1)
    q = np.array(gravier)
    L = rng.uniform(1., 2.2, len(q))
    poser("gravier", q[:, :2], q[:, 2] + rng.normal(0, .1, len(q)), L, L * .55, rng.choice(GRAVIER, len(q)), rng.uniform(.75, 1., len(q)), rng.uniform(.6, 1., len(q)), marge=None)

    # Plaques d'eau, de téléphone et d'électricité sur les trottoirs, alignées sur la bordure, là où il reste de la place jusqu'au mur
    plaques, gommes = [], []
    for l in shapely.get_parts(shapely.line_merge(shapely.multilinestrings([x for x in shapely.get_parts(T.bordures) if x.geom_type == "LineString"]))):
        if l.length < 8:
            continue
        for liste, pas in ((plaques, 26.), (gommes, 7.)):
            s = np.cumsum(rng.uniform(.5, 1.5, int(l.length / pas * 2) + 1) * pas)
            s = s[s < l.length - 2]
            a, b = (shapely.get_coordinates(shapely.line_interpolate_point(l, s + e)) for e in (-.4, .4))
            t = (b - a) / np.maximum(np.hypot(*(b - a).T), 1e-6)[:, None]
            m, c = np.c_[-t[:, 1], t[:, 0]], (a + b) / 2
            m = np.where(shapely.contains_xy(T.rue, *(c + m * .4).T)[:, None], -m, m)
            liste.append(np.c_[c, m, np.arctan2(t[:, 1], t[:, 0])])
    q = np.concatenate(plaques)
    petite = rng.random(len(q)) < .6
    W = np.where(petite, .28, .72)
    c = q[:, :2] + q[:, 2:4] * (.15 + .12 + W / 2 + rng.uniform(0, .5, len(q)))[:, None]
    libre = shapely.distance(shapely.points(c), shapely.union_all(T.zebres)) > 1.5
    poser("plaques_de_trottoir", c[libre], q[libre, 4], np.where(petite, .40, 1.25)[libre], W[libre], np.where(petite, PETITE, PLAQUES)[libre], rng.uniform(.75, 1., int(libre.sum())), ou="trottoir")
    q = np.concatenate(gommes)
    q = q[shapely.contains_xy(T.centre, *q[:, :2].T)]
    c = q[:, :2] + q[:, 2:4] * rng.uniform(1., 1.9, (len(q), 1))
    poser("gommes", c, rng.uniform(0, 6.28, len(c)), 1.5, 1.5, GOMMES, 1., rng.uniform(.5, .9, len(c)), ou="trottoir")

    # Huile : sous le moteur des voitures garées, qui dépasse un peu, et sur les places vides de la même file
    noms, c, t = importlib.import_module("92b_poser_rue").instances("mobilier")
    k = np.isin(noms, list(V.VEHICULES))
    _, sens, _ = V.boites(t[k], noms[k])
    c, long = c[k], np.array([V.VEHICULES[x][0] for x in noms[k]])
    voitures = cKDTree(c)
    q = np.concatenate([c + sens * (long * .34)[:, None], *(c + sens * (e * (long + 1.))[:, None] for e in (-1, 1))])
    cap = np.tile(np.arctan2(sens[:, 1], sens[:, 0]), 3)
    libre = (voitures.query(q)[0] > 2.2) | (np.arange(len(q)) < len(c))
    libre &= rng.random(len(q)) < np.where(np.arange(len(q)) < len(c), .75, .45)
    q, cap = q[libre] + rng.normal(0, .25, (int(libre.sum()), 2)), cap[libre]
    L = rng.uniform(.8, 1.9, len(q))
    poser("taches_d_huile", q, cap + rng.uniform(0, 6.28, len(q)), L, L, rng.choice(HUILE, len(q)), 1., rng.uniform(.55, 1., len(q)), marge=None, ou="partout")

    # Freinages : deux roues, juste avant un passage piéton
    q = []
    for x, y, tx, ty, g, d, l, _ in T.passages:
        a, n = np.array([tx, ty]), np.array([-ty, tx])
        nb = int(np.clip(round((g + d) / 3.3), 1, 4))
        for k in range(nb):
            if rng.random() > .55:
                continue
            o, droite = (g + d) * (k + .5) / nb - d + rng.normal(0, .15), 1 if k >= nb / 2 else -1          # on roule à droite
            o, droite = (o, -droite) if nb == 1 and rng.random() < .5 else (o, droite)
            L, arret = rng.uniform(3.5, 9.), l / 2 + rng.uniform(.6, 2.)
            for r in (-.74, .74):
                q.append((*(np.array([x, y]) + n * (o + r) + a * droite * (arret + L / 2)), np.arctan2(-droite * ty, -droite * tx), L, rng.uniform(.45, 1.)))
    q = np.array(q)
    poser("traces_de_pneus", q[:, :2], q[:, 2], q[:, 3], .24, rng.choice(PNEU, len(q)), 1., q[:, 4], marge=None)
    return compte, np.concatenate(lot)


def lignes_de_marche():
    """Lignes suivies par les passants (91_trottoirs.py)."""
    x = (V.DONNEES_UE / "vie_trottoirs.bin").read_bytes()
    n = struct.unpack_from("<4s6I", x)[2:]
    a = np.frombuffer(x, [(c, "<u4") for c in "pnabg"] + [("l", "<f4"), ("f", "<f4")], n[0], 28)
    p = np.frombuffer(x, "<f4", n[1] * 5, 28 + a.nbytes).reshape(-1, 5)[:, :2].astype("f8") * [1, -1] + ORIGINE
    return shapely.linestrings(np.concatenate([p[i:i + k] for i, k in zip(a["p"], a["n"]) if k > 1]), indices=np.repeat(np.arange((a["n"] > 1).sum()), a["n"][a["n"] > 1]))


def herbes(T, rng, pieds):
    """Touffes au pied des clôtures et des murs, et derrière les bordures, par paquets : là où personne ne marche ni n'ouvre de porte."""
    a, b, n, sale = pieds
    L = np.hypot(*(b - a).T)
    k = np.repeat(np.arange(len(a)), rng.poisson(L * 1.5 * np.clip(2.2 * sale - .75, 0, 1.4)))
    p = a[k] + (b - a)[k] * rng.random((len(k), 1)) + n[k] * (.02 + rng.exponential(.035, (len(k), 1)).clip(0, .16))
    l = shapely.get_parts(T.bordures)
    l = l[shapely.length(l) > 2]
    s = [rng.uniform(0, x, rng.poisson(x * .16)) for x in shapely.length(l)]
    i = np.repeat(np.arange(len(l)), [len(x) for x in s])
    s = np.concatenate(s)
    q, u = (shapely.get_coordinates(shapely.line_interpolate_point(l[i], s + e)) for e in (0., .3))
    t = (u - q) / np.maximum(np.hypot(*(u - q).T), 1e-6)[:, None]
    m = np.c_[-t[:, 1], t[:, 0]]
    m = np.where(shapely.contains_xy(T.rue, *(q + m * .4).T)[:, None], -m, m)
    q = q + m * (R.BORDURE_L + .02 + rng.exponential(.03, (len(q), 1)).clip(0, .1))
    q = q[(onde(q, 5.) > .52) & ~(shapely.contains_xy(T.centre, *q.T) & (rng.random(len(q)) < .8)) & (np.hypot(*(u - q).T) > .05)]
    p, mur = np.concatenate([p, q]), np.r_[np.ones(len(p), bool), np.zeros(len(q), bool)]
    pt = shapely.points(p)
    garde = np.isfinite(T.sol(p)) & ~T.dans_un_mur(p) & ~shapely.contains_xy(T.rue, *p.T)
    portes = np.load(S.SORTIE / "bateaux.npy")
    interdits = [(lignes_de_marche(), .30), (T.zebres, 1.6), (shapely.buffer(shapely.points(portes[:, :2]), portes[:, 2]), .3), (shapely.points(T.avaloirs), .7)]
    for g, marge in interdits:
        garde[shapely.STRtree(g).query(pt, "dwithin", distance=marge)[0]] = False
    p, mur = p[garde], mur[garde]
    r = np.zeros(len(p), P.T_INSTANCE)
    r["modele"] = np.where(mur, rng.choice(3, len(p), p=[.45, .35, .20]), rng.choice(3, len(p), p=[.65, .10, .25]))
    r["x"], r["y"], r["z"] = 100 * (p[:, 0] - ORIGINE[0]), 100 * (ORIGINE[1] - p[:, 1]), 100 * T.sol(p)
    r["lacet"], r["large"], r["haut"], r["teinte"] = rng.uniform(0, 360, len(p)), rng.uniform(.7, 1.35, len(p)), rng.uniform(.6, 1.3, len(p)), rng.uniform(.05, .95, len(p))
    P.ecrire_instances("sols", [(f"Arbres/SM_{n}", d) for n, (_, d) in HERBES.items()], r)
    return {"touffes": len(p), "dont_pied_de_mur": int(mur.sum())}, p


def controler(T, touffes, poses):
    """Relit les fichiers écrits : écart de chaque calque au sol affiché, au milieu des triangles ; ce qui sort de la rue ou touche une ligne de marche."""
    M, ecarts, n, aires = importlib.import_module("maillage"), [], {}, {}
    appels = []
    for t in json.loads((PRODUITS / "gltf" / "habillage_sols.json").read_text(encoding="utf-8"))["tuiles"]:
        f = PRODUITS / "gltf" / t["fichier"]
        c = M.lire_glb(f).mean(1) + np.array([t["est"], t["nord"], 0.])
        ecarts.append(c[:, 2] - T.sol(c[:, :2]))
        x = F.lire(f)
        for k in x:
            n[k] = n.get(k, 0) + len(x[k]["I"])
            q = x[k]["POSITION"][x[k]["I"]]
            a, b = q[:, 1, :2] - q[:, 0, :2], q[:, 2, :2] - q[:, 0, :2]
            aires[k] = aires.get(k, 0) + float(np.abs(a[:, 0] * b[:, 1] - a[:, 1] * b[:, 0]).sum() / 2)
            appels.append((t["est"], t["nord"]))
    e = np.concatenate(ecarts)
    e = e[np.isfinite(e)]
    # Au pire : toutes les tuiles dont le milieu est à moins de la distance d'effacement (ue/usure.py), sans compter celles qui sont derrière
    d = cKDTree(np.array(appels)).query_ball_point(T.axes[::40, :2], 610., return_length=True)
    marche_ = shapely.STRtree(lignes_de_marche()).query_nearest(shapely.points(touffes), return_distance=True, all_matches=False)[1]
    return {"triangles": n, "tuiles": len(ecarts), "surface_m2": {k: round(v) for k, v in aires.items()}, "part_de_la_chaussee": round(sum(aires.values()) / T.rue.area, 3),
            "appels_de_dessin": {"en_tout": len(appels), "a_portee_median": int(np.median(d)), "a_portee_max": int(d.max())}, "ecart_au_sol_mm": {"median": round(1000 * float(np.median(e)), 1), "p01": round(1000 * float(np.percentile(e, 1)), 1), "p99": round(1000 * float(np.percentile(e, 99)), 1),
                                                                      "max": round(1000 * float(e.max()), 1), "sous_le_sol_de_plus_de_1_cm": round(float((e < -.01).mean()), 4), "triangles_a_plus_de_5_cm": int((np.abs(e) > .05).sum())},
            "touffes_a_moins_de_30_cm_d_une_ligne_de_marche": int((marche_ < .30).sum()), "touffes_sur_la_chaussee": int(shapely.contains_xy(T.rue, *touffes.T).sum()),
            "touffes_dans_un_mur": int(T.dans_un_mur(touffes).sum()), "motifs_dans_un_mur": int(len(np.unique(T.bati.query(poses, "intersects")[0])))}


def poser():
    T, tas, rng = Terrain(), R.Tas("sols"), np.random.default_rng(98)
    bilan = caniveaux(T, tas)
    print(bilan, flush=True)
    b, pieds = pieds_de_mur(T, tas)
    bilan |= b
    b, formes = reprises(T, tas, rng)
    bilan |= b
    print(bilan, flush=True)
    b, poses = taches(T, tas, rng, formes)
    bilan |= b
    tas.ecrire()
    b, touffes = herbes(T, rng, pieds)
    bilan |= b | controler(T, touffes, poses)
    (RAPPORTS / "sols.json").write_text(json.dumps(bilan, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
    print(json.dumps(bilan, ensure_ascii=False))


if __name__ == "__main__":
    for etape in sys.argv[1:] or ["images", "modeles", "poser"]:
        globals()[etape]()
