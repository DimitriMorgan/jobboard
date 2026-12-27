"""Rues et limites de terrain au net : lignes blanches, passages piétons, bordures, murs, clôtures, haies, piscines, pontons, quais,
enrochements et lignes des terrains de sport.

Mesuré : la place des lignes et des passages (brillance du laser 2015), des bords de chaussée, murs, clôtures et haies (BD carto),
et la hauteur des murs quand le laser les a touchés. Déduit : la largeur des traits, la hauteur des autres murs, leur aspect.
Sorties : produits/gltf/habillage/*.glb (une tuile de 512 m par fichier), produits/gltf/habillage_{rues,murs}.json,
          produits/modeles/clotures/*.glb, Donnees/instances_limites.bin, docs/rapports/rues.json
Usage : python scripts/78_rues.py [rues] [murs]       une à deux minutes, 6 Go de mémoire
"""
import importlib
import json
import sys
from concurrent.futures import ProcessPoolExecutor

import geopandas as gpd
import numpy as np
import shapely
from scipy import ndimage as ndi
from scipy.ndimage import maximum_filter1d, minimum_filter1d, uniform_filter1d
from scipy.sparse import diags
from scipy.sparse.linalg import splu
from scipy.spatial import cKDTree

from commun import CARRE, CARRE_X0, CARRE_Y0, ORIGINE, PRODUITS, RAPPORTS
from maillage import Sol, ecrire_glb, vers_gltf

S = importlib.import_module("36_sol")
P = importlib.import_module("76_planter")
TUILE = 512
PAS = .5
TRAIT = .12                     # m : largeur d'une ligne de chaussée en ville
BANDE, VIDE = .50, .60          # passage piéton : bandes de 50 cm, espacées de 50 à 80 cm par la règle française
SOULEVE = .012                  # m au-dessus du goudron ; la matière rapproche en plus les lignes de l'œil avec la distance
BORDURE_L, BORDURE_H = .15, .07
MURET_L, MURET_H = .22, .33                 # bordure des terre-pleins du boulevard Pomare, d'après les vues de rue de 2019
ECART_BORD = .12                            # m : une bordure lissée ne s'écarte pas plus du bord relevé
EST_TERRE = 227410                          # plus à l'est, les terre-pleins sont en herbe
# Devant le temple Siloama, la photo montre un muret à balustres : modelé dans 80_monuments.py, à la place du mur ordinaire
SANS_MUR = shapely.Polygon([(226695.4, 8058482.6), (226738.8, 8058502.8), (226735.4, 8058510.1), (226692.0, 8058489.9)]).buffer(1.2)
MURS = [((.62, .59, .53), 5), ((.55, .50, .41), 3), ((.36, .35, .33), 4), ((.66, .65, .62), 4), ((.52, .43, .28), 1), ((.42, .27, .20), 1), ((.36, .42, .33), 1)]
HAUTEUR = {"MUR": 1.8, "CLOTURE": 1.6, "HAIE": 1.7}       # faute de mesure
PANNEAU = 2.0


# Plates-formes au-dessus de l'eau : niveau et contour (est - 225500, nord - 8057000) lus dans les points laser de 2015. 33_batiments.py y pose ses murs
PLATES_FORMES = [(1.30, [(2182.3, 3189.3), (2183.5, 3188.5), (2188.8, 3189.3), (2190.6, 3181.2), (2190.6, 3178.6), (2193.7, 3178.6), (2192.5, 3183.5), (2191.4, 3190.2),
                         (2200.2, 3192.5), (2199.4, 3195.8), (2199.0, 3199.4), (2198.5, 3201.0), (2197.6, 3200.2), (2194.9, 3200.1), (2194.9, 3204.0), (2185.0, 3201.8), (2185.5, 3196.0), (2181.8, 3194.8)]),
                 (1.45, [(1681.8, 3616.2), (1677.6, 3621.6), (1679.0, 3623.4), (1680.2, 3624.4), (1680.0, 3627.1), (1682.3, 3628.4), (1685.2, 3627.5), (1689.2, 3621.7)])]


def lire(grille, e, n, ordre=1):
    return ndi.map_coordinates(grille, [(CARRE_Y0 + CARRE - n) / S.PAS - .5, (e - CARRE_X0) / S.PAS - .5], order=ordre, mode="constant")


def normales(p):
    t = np.gradient(p, axis=0)
    t /= np.maximum(np.hypot(*t.T), 1e-9)[:, None]
    return t, np.c_[-t[:, 1], t[:, 0]]


def points(ligne, pas):
    return shapely.get_coordinates(shapely.line_interpolate_point(ligne, np.linspace(0, ligne.length, max(2, int(np.ceil(ligne.length / pas)) + 1))))


# ---------- peinture

def troncons():
    """Axe redécoupé tous les 50 cm : classe, points, largeur à gauche et à droite, et la peinture lue en travers."""
    t = np.load(S.SORTIE / "troncons.npz")
    peinture = np.load(S.SORTIE / "peinture.npy")
    d = 0
    for classe, f in zip(t["classe"], t["fin"]):
        q, d = t["points"][d:f], f
        if classe == "PIETON" or len(q) < 4:
            continue
        s = np.r_[0, np.cumsum(np.hypot(*np.diff(q[:, :2], axis=0).T))]
        x = np.arange(0, s[-1], PAS)
        if len(x) < 6 or not S.CARRE_BOITE.buffer(-20).covers(shapely.LineString(q[:, :2])):
            continue
        p, g, r = np.c_[np.interp(x, s, q[:, 0]), np.interp(x, s, q[:, 1])], np.interp(x, s, q[:, 2]), np.interp(x, s, q[:, 3])
        _, n = normales(p)
        o = np.arange(-r.max() + .3, g.max() - .3, .25)
        b = lire(peinture, p[:, :1] + n[:, :1] * o, p[:, 1:] + n[:, 1:] * o)
        b[(o < -r[:, None] + .3) | (o > g[:, None] - .3)] = 0
        yield str(classe), p, n, g, r, o, b


def passages(liste):
    """Un passage : de la peinture sur presque toute la largeur, et sur 2 à 6 m de long."""
    r = []
    for classe, p, n, g, d, o, b in liste:
        large = g + d
        f = ndi.uniform_filter1d(b.sum(1) * .25 / np.maximum(large - .6, 1), 5)
        etale = (ndi.uniform_filter(b, (5, 3)) > .18).sum(1) * .25 / np.maximum(large - .6, 1)
        note = np.where((f > .19) & (etale > .58) & (large > 4), f, 0)
        while note.max() > 0:
            i = int(note.argmax())
            a = i
            while a > 0 and i - a < 6 and note[a - 1] > .5 * note[i]:
                a -= 1
            z = i
            while z < len(note) - 1 and z - i < 6 and note[z + 1] > .5 * note[i]:
                z += 1
            m = (a + z) // 2
            t = np.array([n[m, 1], -n[m, 0]])
            r.append((*p[m], *t, g[m], d[m], float(np.clip((z - a + 1) * PAS, 2.5, 4.)), f[i]))
            note[max(0, i - 12):i + 13] = 0
    r = np.array(sorted(r, key=lambda x: -x[-1]))
    garde, formes = [], []
    for x in r:                 # deux tronçons se recouvrent au carrefour : le plus net l'emporte
        t = x[2:4] * x[6] / 2
        n = np.array([-x[3], x[2]])
        f = shapely.Polygon([x[:2] - t - n * x[5], x[:2] + t - n * x[5], x[:2] + t + n * x[4], x[:2] - t + n * x[4]])
        if all(np.hypot(*(x[:2] - y[:2])) > 5 and f.intersection(h).area < 1 for y, h in zip(garde, formes)):
            garde.append(x)
            formes.append(f)
    return np.array(garde)


class HorsRue:
    """Un objet au bord de la rue ne se plante ni dans la chaussée finale, ni derrière une clôture : à moins de `loin` mètres du bord il s'y range, sinon il n'existe pas."""
    def __init__(self):
        self.rue = shapely.from_wkb((S.SORTIE / "chaussee.wkb").read_bytes())
        shapely.prepare(self.rue)
        self.bord = shapely.boundary(self.rue)
        g = S.couche("constructions_lineaires")
        self.murs = shapely.STRtree(shapely.force_2d(g.geometry[g.sous_categorie.isin(["MUR", "CLOTURE", "HAIE"])].values))
        self.compte = {"ranges_au_bord": 0, "devant_la_cloture": 0, "retires": 0}

    def __call__(self, x, jeu=.5, loin=3., cloture=False):
        x = np.asarray(x, "f8")
        p = shapely.Point(x)
        dedans = shapely.contains(self.rue, p)
        if dedans or cloture:
            b = shapely.get_coordinates(shapely.shortest_line(p, self.bord))[1]
            d = np.hypot(*(b - x))
        if dedans:
            if d > loin or d < 1e-6:
                self.compte["retires"] += 1
                return None
            x = b + (b - x) / d * jeu
            if shapely.dwithin(self.rue, shapely.Point(x), .6 * jeu):          # une langue de trottoir trop étroite, ou l'autre côté d'un angle
                self.compte["retires"] += 1
                return None
            self.compte["ranges_au_bord"] += 1
        elif cloture and .3 < d < 6:
            trait = shapely.LineString([x, b])
            k = self.murs.query(trait, "intersects")
            if len(k):
                e = d - max(trait.line_locate_point(q) if q.geom_type == "Point" else 0. for m in self.murs.geometries[k] for q in shapely.get_parts(trait.intersection(m)))
                if e < .45:                                                # pas la place entre la clôture et la rue
                    self.compte["retires"] += 1
                    return None
                x = b + (x - b) / d * (e - .25)
                self.compte["devant_la_cloture"] += 1
        return x


def lignes(liste, zebres):
    """Traits le long de la rue : là où la peinture s'aligne à distance constante de l'axe, trait par trait."""
    arbre = shapely.STRtree(shapely.points(zebres[:, :2]))
    r = []
    for classe, p, n, g, d, o, b in liste:
        if (g + d).mean() < 5 or len(p) < 24:
            continue
        pres = np.zeros(len(p), bool)
        pres[np.unique(arbre.query(shapely.points(p), predicate="dwithin", distance=4.)[0])] = True
        b = np.where(pres[:, None], 0, b)
        m = ndi.uniform_filter1d(b, 81, axis=0, mode="nearest")                              # moyenne sur 40 m
        fond = np.median(m, axis=1, keepdims=True)
        pic = (m > .07) & (m > 2.2 * fond + .02) & (m == ndi.maximum_filter1d(m, 5, axis=1))
        lab, k = ndi.label(pic, np.ones((3, 3)))
        for i, fenetre in enumerate(ndi.find_objects(lab), 1):
            u, w = np.nonzero(lab[fenetre] == i)
            u, w = u + fenetre[0].start, w + fenetre[1].start
            if np.ptp(u) < 30:
                continue
            s = np.arange(u.min(), u.max() + 1)
            place = ndi.gaussian_filter1d(np.interp(s, *[np.array(v) for v in zip(*sorted({a: o[c] for a, c in zip(u, w)}.items()))]), 6)
            q = p[s] + n[s] * place[:, None]
            j = np.clip(np.round((place - o[0]) / .25).astype(int), 1, len(o) - 2)
            v = ndi.uniform_filter1d(np.max([b[s, j - 1], b[s, j], b[s, j + 1]], 0), 3)
            on = ndi.binary_opening(ndi.binary_closing(v > .22, iterations=1), iterations=1)
            l2, k2 = ndi.label(on)
            for a, z in ((x[0].start, x[0].stop) for x in ndi.find_objects(l2)):
                if z - a >= 3:
                    r.append(q[a:z])
    return sans_doublons(r)


def sans_doublons(traits, ecart=.7):
    """La même ligne vue depuis deux tronçons voisins donne deux traits qui se longent ou se croisent en X : le plus long reste."""
    garde, vus = [], np.empty((0, 2))
    for lot in np.array_split(np.array(sorted(range(len(traits)), key=lambda i: -len(traits[i]))), 40):
        arbre, neufs = cKDTree(vus) if len(vus) else None, []
        for i in lot:
            q = traits[i]
            libre = np.ones(len(q), bool) if arbre is None else arbre.query(q)[0] > ecart
            if neufs:
                libre &= cKDTree(np.concatenate(neufs)).query(q)[0] > ecart
            l, k = ndi.label(libre)
            for x in ndi.find_objects(l):
                if x[0].stop - x[0].start >= 3:
                    neufs.append(q[x[0]])
        garde += neufs
        vus = np.concatenate([vus, *neufs])
    return garde


def voies(liste, zebres, traits):
    """Lignes discontinues entre les voies des grands axes, là où le laser n'a vu aucune peinture : déduit. Nombre de voies : celui que suivent les voitures
    (88_vie.py), d'après la largeur mesurée entre les bords et le sens de la rue. Rien aux carrefours ni aux passages piétons."""
    g_ = S.couche("routes")
    traces, unique = shapely.STRtree(shapely.force_2d(g_.geometry.values)), g_.sens.isin(["UNIQUE_NUM", "UNIQUE_INVNUM"]).values
    peint = np.concatenate(traits)
    vu = cKDTree(peint)
    pres = cKDTree(zebres[:, :2])

    def longe(m, t):
        """Une ligne relevée court-elle déjà ici, même interrompue entre deux tirets ? Écart en travers, et non distance au point peint le plus proche."""
        d = peint[vu.query_ball_point(m, 16)] - m
        return len(d) and (np.abs(d @ np.array([-t[1], t[0]])) < 2.4).any()

    axes = [(q[1], q[2], q[3], q[4]) for q in liste if q[0] in ("PRIMAIRE", "SECONDAIRE", "TERTIAIRE", "EXPRESS")]
    bouts = cKDTree(np.array([q[1][k] for q in liste for k in (0, -1)]))
    r = []
    for p, n, g, d in axes:
        if len(p) < 2 * 24 / PAS:
            continue
        g, d = (ndi.uniform_filter1d(x, 61, mode="nearest") for x in (g, d))
        w = float(np.median(g + d))
        nb = int(np.clip(w / 3., 1, 3)) if unique[traces.nearest(shapely.Point(p[len(p) // 2]))] else 4 if w >= 12 else 2
        for k in range(1, nb):
            q = p + n * ((g + d) * k / nb - d)[:, None]
            for a in range(int(12 / PAS), len(p) - int(15 / PAS), int(9 / PAS)):
                s = q[a:a + int(3 / PAS) + 1]
                m = s[len(s) // 2]
                if pres.query(m)[0] > 8 and bouts.query(m)[0] > 11 and np.hypot(*(s[-1] - s[0])) > 2.6 and not longe(m, (s[-1] - s[0]) / np.hypot(*(s[-1] - s[0]))):
                    r.append(s)
    return r


# ---------- géométrie

class Tas:
    """Morceaux rangés par tuile et par matière, écrits à la fin."""
    def __init__(self, nom):
        self.nom, self.d = nom, {}

    def ajouter(self, nom, xyz, tri, nor, uv, rvba):
        bon = np.isfinite(xyz).all(1) & np.isfinite(uv).all(1)              # au bord du carré, le sol n'est plus connu : rien n'y est posé
        if not bon.all():
            tri = np.asarray(tri)[bon[np.asarray(tri)].all(1)]
            if not len(tri):
                return
            xyz, uv = np.where(bon[:, None], xyz, xyz[bon][0]), np.where(bon[:, None], uv, 0)
        c = np.floor((xyz[:, :2].mean(0) - (CARRE_X0, CARRE_Y0)) / TUILE).astype(int)
        self.d.setdefault((int(c[0]), int(c[1])), {}).setdefault(nom, []).append((xyz, tri, nor, uv, np.broadcast_to(np.array(rvba, "u1"), (len(xyz), 4))))

    def ecrire(self):
        liste = []
        for (i, j), matieres in sorted(self.d.items()):
            c = np.array([CARRE_X0 + (i + .5) * TUILE, CARRE_Y0 + (j + .5) * TUILE, 0])
            parts = []
            for nom, l in sorted(matieres.items()):
                debut = np.cumsum([0] + [len(x[0]) for x in l[:-1]])
                parts.append({"nom": nom, "sommets": vers_gltf(np.concatenate([x[0] for x in l]) - c), "normales": vers_gltf(np.concatenate([x[2] for x in l])),
                              "triangles": np.concatenate([x[1] + k for x, k in zip(l, debut)]), "uv": np.concatenate([x[3] for x in l]),
                              "couleurs": np.concatenate([x[4] for x in l])})
            f = f"habillage/SM_{self.nom}_{i}_{j}.glb"
            ecrire_glb(PRODUITS / "gltf" / f, parts)
            liste.append({"fichier": f, "est": float(c[0]), "nord": float(c[1]), "triangles": int(sum(len(p["triangles"]) for p in parts)),
                          "position_unreal_cm": [100 * (c[0] - ORIGINE[0]), 100 * (ORIGINE[1] - c[1]), 0]})
        for f in (PRODUITS / "gltf" / "habillage").glob(f"SM_{self.nom}_*.glb"):         # tuiles d'un calcul précédent
            if f"habillage/{f.name}" not in {x["fichier"] for x in liste}:
                f.unlink()
        (PRODUITS / "gltf" / f"habillage_{self.nom}.json").write_text(json.dumps({"tuiles": liste}, indent=1), encoding="utf-8")
        return sum(x["triangles"] for x in liste)


def ruban(tas, nom, bords, hauts, nor, u, v, rvba):
    """Bande continue entre deux lignes de points. bords : deux tableaux n x 2 ; hauts : deux altitudes ; nor : normale (3) ou (n x 3)."""
    k = len(bords[0])
    xyz = np.concatenate([np.c_[bords[0], hauts[0]], np.c_[bords[1], hauts[1]]])
    i = np.arange(k - 1)
    tri = np.concatenate([np.c_[i, i + 1, i + k], np.c_[i + 1, i + k + 1, i + k]])
    nor = np.tile(nor, (k, 1)) if np.ndim(nor) == 1 else nor
    a = xyz[tri[0]]
    if np.dot(np.cross(a[1] - a[0], a[2] - a[0]), nor[0]) < 0:
        tri = tri[:, ::-1]
    tas.ajouter(nom, xyz, tri, np.concatenate([nor, nor]), np.concatenate([np.c_[u, np.broadcast_to(v[0], k)], np.c_[u, np.broadcast_to(v[1], k)]]), rvba)


def longueurs(p):
    return np.r_[0, np.cumsum(np.hypot(*np.diff(p, axis=0).T))]


def couper(p, pas=60):
    """Longues lignes en morceaux : chacun va dans sa tuile."""
    for a in range(0, len(p) - 1, pas):
        yield p[a:a + pas + 1]


HAUT = np.array([0., 0., 1.])


def peindre(tas, sol, zebres, traits):
    for x, y, tx, ty, g, d, l, _ in zebres:
        t, n = np.array([tx, ty]), np.array([-ty, tx])
        k = int((g + d - .6 + VIDE) / (BANDE + VIDE))
        for o in (np.arange(k) - (k - 1) / 2) * (BANDE + VIDE) + (g - d) / 2:
            c = np.array([x, y]) + n * o + t * np.linspace(-l / 2, l / 2, 5)[:, None]
            b = [c + n * BANDE / 2, c - n * BANDE / 2]
            ruban(tas, "Marquage", b, [sol(q) + SOULEVE for q in b], HAUT, np.linspace(0, l, 5), (0, BANDE), (255, 255, 255, 255))
    for q in traits:
        u, v = q[-1] - q[len(q) // 2], q[len(q) // 2] - q[0]
        if len(q) < 20 and (u[0] * v[1] - u[1] * v[0]) ** 2 > .1 * (u @ u) * (v @ v):          # un tiret ne se plie pas : l'axe relevé fait là un angle vif
            continue
        q = np.linspace(q[0], q[-1], len(q)) if len(q) < 9 else q
        for p in couper(q):
            _, n = normales(p)
            b = [p + n * TRAIT / 2, p - n * TRAIT / 2]
            ruban(tas, "Marquage", b, [sol(x) + SOULEVE for x in b], HAUT, longueurs(p), (0, TRAIT), (255, 255, 255, 255))


def tendre(anneau, murs):
    """Le bord relevé ondule d'une maille à l'autre. Courbe la plus tendue à moins de ECART_BORD de lui : ce qui ondule sur moins de 20 m s'efface, une rue qui
    tourne garde sa courbe. Un coin de rue, ou un bord contre un mur, ne bouge pas."""
    c = shapely.get_coordinates(anneau)
    if anneau.length < 16:
        return c
    n, pas = int(anneau.length / PAS), 6
    s = longueurs(c)
    p = np.stack([np.interp(np.arange(n) * s[-1] / n, s, x) for x in c.T], 1)
    a, b = p - np.roll(p, pas, 0), np.roll(p, -pas, 0) - p
    coin = maximum_filter1d(np.abs(np.arctan2(a[:, 0] * b[:, 1] - a[:, 1] * b[:, 0], (a * b).sum(1))), 7, mode="wrap") > .40
    coin[murs.query(shapely.points(p), predicate="dwithin", distance=ECART_BORD + .03)[0]] = True
    if coin.all():
        return c
    un = np.ones(n)
    D = diags([un[1:], -2 * un, un[1:], [1.], [1.]], [-1, 0, 1, n - 1, 1 - n], shape=(n, n))
    B = D.T @ diags(np.where(coin, 1e-4, 1.)) @ D * (22 / (2 * np.pi)) ** 4 / PAS ** 4
    poids = np.where(coin, 1e4, 1.)
    for _ in range(12):
        q = splu((B + diags(poids)).tocsc()).solve(poids[:, None] * p)
        d = np.hypot(*(q - p).T)
        if d.max() < ECART_BORD:
            break
        poids = np.clip(poids * np.maximum(d / (.9 * ECART_BORD), 1) ** 2, 0, 1e4)
    q = p + (q - p) * np.minimum(1, ECART_BORD / np.maximum(d, 1e-9))[:, None]
    q = shapely.get_coordinates(shapely.simplify(shapely.LineString(np.r_[q, q[:1]]), .01))
    return q if shapely.LinearRing(q).is_valid else c


def lisser(contour):
    """Tous les bords de chaussée, îlots compris."""
    murs, r = shapely.STRtree(np.concatenate([gpd.read_file(PRODUITS / f"{f}.gpkg").geometry.values for f in ("batiments", "batiments_osm")])), []
    for p in shapely.get_parts(contour):
        q = shapely.Polygon(tendre(p.exterior, murs), [tendre(i, murs) for i in p.interiors])
        r.append(q if q.is_valid else shapely.make_valid(q))
    return shapely.union_all(r)


def chaussee():
    """Contour de toutes les chaussées réunies, et la partie qui porte une bordure : les rues, pas les chemins de colline."""
    t = np.load(S.SORTIE / "troncons.npz")
    tout, rues, d = [], [], 0
    for classe, f in zip(t["classe"], t["fin"]):
        q, d = t["points"][d:f], f
        _, n = normales(q[:, :2])
        G, D = q[:, :2] + q[:, 2:3] * n, q[:, :2] - q[:, 3:4] * n
        z = shapely.Polygon(np.concatenate([G, D[::-1]]))
        if not z.is_valid:                  # virage serré : le bord se recoupe, on réunit maille par maille
            z = shapely.union_all(shapely.make_valid(shapely.polygons(np.stack([G[:-1], G[1:], D[1:], D[:-1]], 1))))
        z = shapely.simplify(z, .04)
        if classe != "PIETON":
            tout.append(z)
        if classe in ("PRIMAIRE", "SECONDAIRE", "TERTIAIRE", "EXPRESS") or (classe == "RESIDENTIEL" and (q[:, 2] + q[:, 3]).mean() > 6):
            rues.append(z)
    u = shapely.union_all(tout).buffer(1.2, quad_segs=4).buffer(-1.2, quad_segs=4)
    # Coins de carrefour : le relevé s'arrête aux tronçons, l'arrondi est déduit (4,5 m, une voiture tourne). Un îlot ou un terre-plein étroit, lui, ne se comble pas.
    creux = shapely.make_valid(shapely.unary_union([shapely.Polygon(t) for g in shapely.get_parts(u) for t in g.interiors if shapely.Polygon(t).area < 250])).buffer(.05)
    coins = [c for c in shapely.get_parts(u.buffer(4.5, quad_segs=6).buffer(-4.5, quad_segs=6).difference(u)) if .3 < c.area < 22 and c.length < 32 and not creux.contains(c)]
    u = shapely.union_all([u, *(c.buffer(.02) for c in coins)])
    u = u.buffer(-.8, quad_segs=4).buffer(.8, quad_segs=4).union(u.buffer(-1.4).buffer(1.41))      # et les saillies d'un tronçon à l'autre s'émoussent
    return lisser(u), shapely.union_all(rues).buffer(.4)


def pomare():
    """Le boulevard Pomare et ses abords, jusqu'où les vues de rue de 2019 montrent des terre-pleins en terre à haute bordure de béton."""
    v = S.couche("routes")
    return shapely.union_all(v[v.nom.astype(str).str.startswith("Bd. de la Reine Pomare IV")].geometry.values).buffer(16)


def en_terre(zones):
    return shapely.within(zones, pomare()) & (shapely.get_x(shapely.centroid(zones)) < EST_TERRE)


def terre_pleins(contour):
    """Bandes étroites entre deux chaussées : jusqu'à 6 m de large en moyenne."""
    trous = shapely.polygons([i for p in shapely.get_parts(contour) for i in p.interiors])
    large = 2 * shapely.area(trous) / shapely.length(trous)
    return trous[(large > .8) & (large < 6) & (shapely.area(trous) > 20) & (shapely.area(trous) < 4000)]


def au_plat(sol, q):
    """Bouts d'une ligne loin d'une paroi ou d'un talus : au pied d'une marche du relief, une bordure grimperait en dents de scie."""
    _, n = normales(q)
    plat = np.r_[False, np.abs(sol(q + n * .6) - sol(q - n * .6)) < .5, False]
    a, b = (np.nonzero(plat[1:] & ~plat[:-1])[0], np.nonzero(~plat[1:] & plat[:-1])[0])
    return [(i, j) for i, j in zip(a, b) if longueurs(q[i:j])[-1] > min(5, .9 * longueurs(q)[-1])]            # pas de tronçon isolé


def border(tas, sol, contour, rues, zebres):
    """Bordures peintes en jaune de part et d'autre des passages piétons, comme sur les photos : déduit."""
    pres = cKDTree(zebres[:, :2])
    haute = terre_pleins(contour)
    haute = shapely.union_all(haute[en_terre(haute)]).buffer(.3)
    shapely.prepare(haute)
    trait = shapely.intersection(shapely.intersection(shapely.simplify(contour, .02).boundary, rues), S.CARRE_BOITE.buffer(-1))      # au-delà, pas de sol précis
    (S.SORTIE / "bordures.wkb").write_bytes(trait.wkb)                                  # 79_mobilier.py en écarte les voitures
    total = 0
    for l in shapely.get_parts(shapely.line_merge(shapely.multilinestrings([x for x in shapely.get_parts(trait) if x.geom_type == "LineString"]))):
        if l.length < 1.5:
            continue
        total += l.length
        s = np.linspace(0, l.length, int(np.ceil(l.length / 1.5)) + 1)
        rampe = np.ones(len(s))
        if not l.is_ring and l.length > 3:                                  # un bout de bordure s'abaisse, il ne finit pas en bloc coupé
            s = np.unique(np.r_[s, [.35, .7, 1.05], l.length - np.array([.35, .7, 1.05])])
            rampe = np.clip(np.minimum(s, l.length - s) / 1.05, .06, 1)
        q = shapely.get_coordinates(shapely.line_interpolate_point(l, s))
        z = sol(q)
        droit = np.nan_to_num(np.clip(ndi.gaussian_filter1d(z, 2.5, mode="wrap" if l.is_ring else "nearest") - z, -.05, .05))           # posée au cordeau : le dessus ne suit pas les bosses du sol
        for p, baisse, cale in ((q[a:b][i:i + 61], rampe[a:b][i:i + 61], droit[a:b][i:i + 61]) for a, b in au_plat(sol, q) for i in range(0, b - a - 1, 60)):
            _, n = normales(p)
            if contour.contains(shapely.Point(p[len(p) // 2] + n[len(p) // 2] * .3)):
                n = -n                      # vers le trottoir
            u = longueurs(p)
            muret = haute.contains(shapely.Point(p[len(p) // 2] + n[len(p) // 2] * .1))
            L_, H_ = (MURET_L, MURET_H) if muret else (BORDURE_L, BORDURE_H)
            b = p + n * L_
            z0, z1 = sol(p), sol(b)
            h = np.maximum(z0, z1) + (H_ + cale) * baisse
            n3 = np.c_[n, np.zeros(len(n))]
            loin = pres.query(p)[0]
            jaune = (loin > 6.5) & (loin < 13)
            beton = (112, 100, 88, 255) if muret else (150, 147, 140, 255)
            c = np.tile(np.where(jaune[:, None] & (not muret), (150, 98, 14, 255), beton), (2, 1))
            ruban(tas, "Bordure", [p, p], [z0 - .05, h], -n3, u, (-.05, H_), c)
            ruban(tas, "Bordure", [p, b], [h, h], HAUT, u, (0, L_), c)
            ruban(tas, "Bordure", [b, b], [z1 - .05, h], n3, u, (-.05, H_), beton)
    return total


# ---------- murs, clôtures, haies

def hauteurs(p, laser, genre):
    """Hauteur au-dessus du sol lue par le laser le long de la ligne, si assez de points l'ont touchée. Un arbre qui dépasse
    fausserait la moyenne : on prend le tiers bas des hauteurs plausibles."""
    v = lire(laser, p[:, 0], p[:, 1], 0)
    k = v[(v > .5) & (v < 3.)]
    if len(k) >= 4 and len(k) > .35 * len(v):
        return float(np.clip(np.percentile(k, 35), .8, 2.6)), True
    return HAUTEUR[genre], False


def mur(tas, sol, p, h, rvb, epais=.16, chape=True, pas=2):
    """Mur plein, posé 20 cm sous le sol. En pente, de niveau par paliers de « pas » points, comme une maçonnerie ; à plat, d'un seul tenant."""
    _, n = normales(p)
    z = np.maximum(sol(p + n * epais / 2), sol(p - n * epais / 2))
    debuts = np.arange(0, len(p) - 1, pas)
    hauts = np.array([z[i:i + pas + 1].max() for i in debuts])
    paliers = pas == 1 or max(np.ptp(z[i:i + pas + 1]) for i in debuts) > .15
    if paliers:                                             # chaque joint compte deux fois : le haut d'un palier, puis celui du suivant
        k = np.concatenate([np.arange(i, min(i + pas, len(p) - 1) + 1) for i in debuts])
        niveau = np.concatenate([np.full(min(i + pas, len(p) - 1) + 1 - i, x) for i, x in zip(debuts, hauts)])
        p, n = p[k], n[k]
    u = longueurs(p)
    g, d = p + n * epais / 2, p - n * epais / 2
    zg, zd = sol(g), sol(d)
    bas, haut = minimum_filter1d(np.minimum(zg, zd), 5, mode="nearest") - .2, (niveau if paliers else uniform_filter1d(np.maximum(zg, zd), 3, mode="nearest")) + h
    c = (*(np.array(rvb) * 255).round().astype(int), 255)
    n3 = np.c_[n, np.zeros(len(n))]
    for b, m in ((g, n3), (d, -n3)):
        ruban(tas, "Muret", [b, b], [bas, haut], m, u, (np.zeros(len(u)), haut - bas), c)
    if chape:
        g2, d2 = p + n * (epais / 2 + .03), p - n * (epais / 2 + .03)
        ruban(tas, "Muret", [g2, g2], [haut, haut + .05], n3, u, (0, .05), (140, 137, 130, 255))
        ruban(tas, "Muret", [d2, d2], [haut, haut + .05], -n3, u, (0, .05), (140, 137, 130, 255))
        haut = haut + .05
        g, d = g2, d2
    # Le dessus, palier par palier ; entre deux paliers, la tranche du mur, dans sa couleur
    k, i = len(p), np.arange(len(p) - 1)
    marche = np.hypot(*np.diff(p, axis=0).T) < 1e-6
    dessus = np.concatenate([np.c_[i, i + 1, i + k], np.c_[i + 1, i + k + 1, i + k]])[np.tile(~marche, 2)]
    if np.cross(np.r_[g[1] - g[0], 0], np.r_[d[0] - g[0], 0])[2] < 0:
        dessus = dessus[:, ::-1]
    tas.ajouter("Muret", np.concatenate([np.c_[g, haut], np.c_[d, haut]]), dessus, np.tile(HAUT, (2 * k, 1)), np.concatenate([np.c_[u, 0 * u], np.c_[u, 0 * u + epais]]),
                (140, 137, 130, 255) if chape else c)
    i = i[marche & (np.abs(np.diff(haut)) > .01)]
    if len(i):
        sens = -np.sign(haut[i + 1] - haut[i])
        t = np.c_[n[i, 1], -n[i, 0], 0 * sens] * sens[:, None]
        a = np.stack([np.c_[g[i], haut[i]], np.c_[d[i], haut[i]], np.c_[d[i], haut[i + 1]], np.c_[g[i], haut[i + 1]]], 1)
        envers = (np.cross(a[:, 1] - a[:, 0], a[:, 2] - a[:, 0]) * t).sum(1) < 0
        a[envers] = a[envers][:, ::-1]
        q = 4 * np.arange(len(i))[:, None]
        z = np.abs(haut[i + 1] - haut[i])
        uv = np.stack([np.c_[0 * z, 0 * z], np.c_[0 * z + epais, 0 * z], np.c_[0 * z + epais, z], np.c_[0 * z, z]], 1)
        tas.ajouter("Muret", a.reshape(-1, 3), np.concatenate([q + (0, 1, 2), q + (0, 2, 3)]), np.repeat(t, 4, 0), uv.reshape(-1, 2), c)
    for i, s in ((0, -1), (-1, 1)):
        a = np.array([[*g[i], bas[i]], [*d[i], bas[i]], [*d[i], haut[i]], [*g[i], haut[i]]])
        t = np.array([n[i, 1], -n[i, 0], 0]) * s
        tri = np.array([[0, 1, 2], [0, 2, 3]])
        if np.dot(np.cross(a[1] - a[0], a[2] - a[0]), t) < 0:
            tri = tri[:, ::-1]
        tas.ajouter("Muret", a, tri, np.tile(t, (4, 1)), np.array([[0, 0], [epais, 0], [epais, haut[i] - bas[i]], [0, haut[i] - bas[i]]]), c)


def soutenement(tas, sol, p):
    """Le relief donne le haut et le bas : le mur remplit la marche."""
    _, n = normales(p)
    z = np.array([sol(p + n * o) for o in (-1.2, -.6, .6, 1.2)])
    bas, haut = z.min(0) - .3, uniform_filter1d(maximum_filter1d(z.max(0), 3, mode="nearest"), 5, mode="nearest") + .12      # une crête régulière, pas le relief au mètre
    if np.median(haut - bas) < .9:
        return False
    u = longueurs(p)
    n3 = np.c_[n, np.zeros(len(n))]
    c = (112, 108, 100, 255)
    g, d = p + n * .15, p - n * .15
    ruban(tas, "Muret", [g, g], [bas, haut], n3, u, (np.zeros(len(u)), haut - bas), c)
    ruban(tas, "Muret", [d, d], [bas, haut], -n3, u, (np.zeros(len(u)), haut - bas), c)
    ruban(tas, "Muret", [g, d], [haut, haut], HAUT, u, (0, .3), c)
    return True


def plateau(tas, nom, forme, z, rvba, bas=None, matiere_flanc=None, dessous=False, mini=.5):
    """Surface plane au contour donné. bas : altitude du pied des flancs, s'il y en a. dessous : la face du bas se voit. mini : les miettes plus petites (m²) sont laissées."""
    for p in shapely.get_parts(forme):
        if p.geom_type != "Polygon" or p.area < mini:
            continue
        t = shapely.get_coordinates(shapely.get_parts(shapely.constrained_delaunay_triangles(p))).reshape(-1, 4, 2)[:, :3]
        s = np.c_[t.reshape(-1, 2), np.full(len(t) * 3, z)]
        f = np.arange(len(s)).reshape(-1, 3)
        a = t[:, 1] - t[:, 0]
        b = t[:, 2] - t[:, 0]
        f = np.where((a[:, 0] * b[:, 1] - a[:, 1] * b[:, 0] < 0)[:, None], f[:, ::-1], f)
        tas.ajouter(nom, s, f, np.tile(HAUT, (len(s), 1)), s[:, :2] - s[0, :2], rvba)
        if dessous:
            tas.ajouter(nom, s - [0, 0, z - bas], f[:, ::-1], np.tile(-HAUT, (len(s), 1)), s[:, :2] - s[0, :2], rvba)
        if bas is None:
            continue
        for r in [p.exterior, *p.interiors]:
            c = shapely.get_coordinates(r)
            for a, b in zip(c[:-1], c[1:]):
                L = np.hypot(*(b - a))
                if L < .02:
                    continue
                n = np.array([b[1] - a[1], a[0] - b[0], 0]) / L
                if p.contains(shapely.Point((a + b) / 2 + n[:2] * .02)):
                    n = -n
                q = np.array([a, b])
                ruban(tas, matiere_flanc or nom, [q, q], [np.full(2, bas), np.full(2, z)], n, np.array([0, L]), (0, z - bas), rvba)


def habiller_ponton(tas, f, haut, relief):
    """Lisse de bois au bord, joint entre les caissons, pieux qui les guident : déduits. Le contour et la hauteur sont relevés."""
    plateau(tas, "Muret", f.difference(f.buffer(-.16, join_style="mitre")), haut + .05, (86, 68, 50, 255), haut - .22)
    c = shapely.get_coordinates(shapely.minimum_rotated_rectangle(f))[:4]
    if np.hypot(*(c[1] - c[0])) < np.hypot(*(c[2] - c[1])):
        c = np.roll(c, -1, 0)
    L, l = np.hypot(*(c[1] - c[0])), np.hypot(*(c[2] - c[1]))
    if L < 10 or L < 3 * l:
        return
    u, v = (c[1] - c[0]) / L, (c[2] - c[1]) / l
    n = max(int(round(L / 8)), 1)
    for k in range(1, n):
        m = c[0] + u * L * k / n
        joint = shapely.LineString([m, m + v * l]).buffer(.04, cap_style="flat").intersection(f.buffer(-.16))
        plateau(tas, "Muret", joint, haut + .012, (38, 36, 33, 255))
        if k % 2:
            pieu = m + v * (-.28 if k % 4 == 1 else l + .28)
            if f.distance(shapely.Point(pieu)) < .5 and lire(relief, pieu[:1], pieu[1:], 0)[0] < -.5:
                plateau(tas, "Muret", shapely.Point(pieu).buffer(.17, quad_segs=3), haut + 1.5, (150, 148, 142, 255), -6.)


def plates_formes(tas, relief):
    """Tablier de béton, poutre de rive et pieux jusqu'au fond, un tous les 3 m. Contour et niveau relevés ; épaisseur, poutre et pieux déduits."""
    beton, mouille = (76, 73, 66, 255), (30, 33, 25, 255)
    for z, c in PLATES_FORMES:
        f = shapely.Polygon(np.array(c) + (225500, 8057000))
        plateau(tas, "Muret", f, z, beton, z - .22, dessous=True)
        plateau(tas, "Muret", f.buffer(-.12).difference(f.buffer(-.42)), z - .2, beton, z - .55, dessous=True)
        r = shapely.get_coordinates(shapely.minimum_rotated_rectangle(f))[:4]
        u, v = r[1] - r[0], r[3] - r[0]
        k, l = (int(np.ceil((np.hypot(*x) - .54) / 3)) for x in (u, v))
        q = np.array([r[0] + u * (.27 + (np.hypot(*u) - .54) * i / k) / np.hypot(*u) + v * (.27 + (np.hypot(*v) - .54) * j / l) / np.hypot(*v) for i in range(k + 1) for j in range(l + 1)])
        rive = f.buffer(-.27)
        q = np.concatenate([q[shapely.contains_xy(rive.buffer(.02), *q.T)], points(rive.exterior, 3.)])
        q = q[[not i or np.hypot(*(q[:i] - q[i]).T).min() > 1.2 for i in range(len(q))]]
        for p, fond in zip(q, lire(relief, q[:, 0], q[:, 1])):
            if fond < z - .8:
                rond = shapely.Point(p).buffer(.15, quad_segs=3)
                plateau(tas, "Muret", rond, z - .3, beton, max(.35, fond - .2), mini=0)
                if fond < .35:
                    plateau(tas, "Muret", rond.buffer(.012), .35, mouille, fond - .6, mini=0)
    return len(PLATES_FORMES)


def surfaces(tas, sol):
    """Piscines (catégorie 2 de la BD carto : les deux piscines municipales y sont nommées) et pontons."""
    g = S.couche("constructions_surfaciques")
    bati = S.lire("bati")
    relief = S.relief()
    n = {"piscines": 0, "pontons": 0, "pontons_hauteur_laser": 0, "plates_formes": plates_formes(tas, relief)}
    dessus = relief + np.nan_to_num(np.array(S.lire("hauteur")))
    for categorie, genre, f in zip(g.categorie, g.sous_categorie, g.geometry):
        if not S.CARRE_BOITE.buffer(-5).contains(f):
            continue
        if categorie == 2:
            c = f.representative_point()
            if bati[int((CARRE_Y0 + CARRE - c.y) / S.PAS), int((c.x - CARRE_X0) / S.PAS)]:
                continue                    # sous un toit
            z = sol(np.concatenate([shapely.get_coordinates(f.buffer(.4)), [[c.x, c.y]]]))
            dans = shapely.get_coordinates(shapely.segmentize(f.buffer(-.3), 1.)) if not f.buffer(-.3).is_empty else shapely.get_coordinates(f)
            haut = float(np.percentile(z, 70)) + .10
            haut = max(haut, min(float(np.percentile(sol(dans), 97)) + .15, haut + .40))          # le terrain ne perce pas l'eau, sauf bassin posé en travers d'une pente
            plateau(tas, "Muret", f.buffer(.45, join_style="mitre").difference(f), haut, (165, 160, 148, 255), float(z.min()) - .3)
            plateau(tas, "Piscine", f, haut - .12, (255, 255, 255, 255))
            n["piscines"] += 1
        elif genre == "PONTON":
            p = shapely.get_coordinates(shapely.segmentize(f.buffer(-.4), 1.)) if not f.buffer(-.4).is_empty else shapely.get_coordinates(f)
            z = lire(dessus, p[:, 0], p[:, 1], 0)
            z = z[(z > .3) & (z < 3.5)]
            vu = len(z) > .3 * len(p)
            haut = float(np.median(z)) if vu else 1.2
            plateau(tas, "Muret", f, haut, (76, 73, 66, 255), haut - .55)                 # béton patiné, réflectance 0,29
            habiller_ponton(tas, f, haut, relief)
            n["pontons"] += 1
            n["pontons_hauteur_laser"] += int(vu)
    return n


def bords(l, z, pas):
    """Le long d'une ligne : points, direction du côté bas, et niveau de chaque côté, lu dans le relief à 2, 3 et 4 m."""
    p = points(l, pas)
    _, n = normales(p)
    cote = [np.median([lire(z, *(p + s * d * n).T) for d in (2, 3, 4)], 0) for s in (1, -1)]
    n = n * np.where(cote[0] < cote[1], 1, -1)[:, None]
    return p, n, np.maximum(*cote), np.minimum(*cote)


def rive(l, z, pas):
    """Le vrai bord le long d'un tracé, qui passe parfois 4 m à côté : la marche vue dans le relief, cherchée jusqu'à 8 m de chaque côté.
    Rend les points du tracé, la direction de l'eau, la distance au bord, l'altitude de la terre, celle de l'eau, et la largeur du talus
    (5 m quand la terre derrière n'est pas plate)."""
    p, o = points(l, pas), np.arange(-8, 8.1, .5)
    _, n = normales(p)
    q = lire(z, p[:, :1] + n[:, :1] * o, p[:, 1:] + n[:, 1:] * o)
    if np.median(q[:, o < 0].min(1)) < np.median(q[:, o > 0].min(1)):
        n, q = -n, q[:, ::-1]
    haut = np.percentile(q[:, o <= 0], 75, axis=1)
    noye, sec = q < np.minimum(haut - .8, .3)[:, None], q > haut[:, None] - .4
    noye[:, o < -4] = False
    i = noye.argmax(1)
    d = np.where(noye.any(1), o[i], np.nan)
    talus = np.array([(q[k, i[k]:] < -.7).argmax() + (i[k] - np.flatnonzero(sec[k, :i[k] + 1]).max(initial=0)) for k in range(len(p))]) * .5
    bas = np.array([q[k, i[k]:i[k] + 5].min() for k in range(len(p))])
    plat = np.abs(np.median(q[:, (o >= -7) & (o <= -3)], 1) - haut) < .6            # un terre-plein, pas une digue étroite
    return p, n, d, haut, np.where(np.isnan(d), 9, bas), np.where(plat, talus, 5)


def est_une_digue(z, bord, mer):
    """De l'eau des deux côtés et un talus de plus de 3 m vers le large : une digue d'enrochement, pas un mur de quai, même si la BD carto la range dans les quais."""
    o = np.arange(-16, 4.1, .5)
    q = lire(z, bord[:, :1] + mer[:, :1] * o, bord[:, 1:] + mer[:, 1:] * o)
    haut = np.percentile(q[:, (o > -8) & (o <= 0)], 90, axis=1) - .5
    a = np.array([np.flatnonzero(x[o <= 2] > h).max(initial=0) for x, h in zip(q, haut)])
    pente = np.array([(x[k:] < 0).argmax() * .5 if (x[k:] < 0).any() else 9 for x, k in zip(q, a)])
    return np.median(pente) >= 3 and (q[:, o < -6].min(1) < .2).mean() > .8


def rives_de_port(z):
    """Là où le relief montre la terre d'un côté et l'eau de l'autre, au bord d'un quai tracé dans la BD carto. Un morceau continu, un point par mètre :
    bord, direction de l'eau, dessus du couronnement, niveau de la dalle derrière, pied du mur, largeur de la dalle, digue ou non."""
    g = S.couche("constructions_lineaires")
    traces = [(l, True) for l in shapely.get_parts(shapely.line_merge(shapely.union_all(shapely.force_2d(g[g.sous_categorie == "QUAI"].geometry.values))))]
    # Ailleurs sur le rivage, une marche franche est un quai qui n'a pas été saisi comme tel
    cote = shapely.intersection(shapely.union_all(shapely.force_2d(S.couche("rivage").geometry.values)), S.CARRE_BOITE.buffer(-10))
    cote = shapely.difference(cote, shapely.buffer(shapely.union_all([l for l, _ in traces]), 9))
    traces += [(l, False) for l in shapely.get_parts(shapely.line_merge(cote))]
    for l, saisi in traces:
        if l.length < 6 or not S.CARRE_BOITE.buffer(-9).contains(l):
            continue
        p, n, d, haut, bas, talus = rive(l, z, 1.)
        seuil = .3 if saisi else .7
        bon = np.isfinite(d) & (haut > seuil) & (haut < 6) & (bas < -seuil) & (talus <= (9 if saisi else 3))
        lab, _ = ndi.label(ndi.binary_opening(ndi.binary_closing(bon, iterations=4), iterations=3))
        for a, b in ((x[0].start, x[0].stop) for x in ndi.find_objects(lab)):
            k = np.arange(a, b)
            if bon[k].mean() < .6 or len(k) < 6:
                continue
            f = np.interp(k, k[bon[k]], d[k][bon[k]])
            f = ndi.gaussian_filter1d(ndi.percentile_filter(f, 80, 13, mode="nearest"), 4, mode="nearest") + .3       # au large des ébréchures du relief
            bord = p[k] + n[k] * f[:, None]
            droit = shapely.simplify(shapely.LineString(bord), .5)              # un quai se construit droit : ses ondulations viennent du relief au mètre
            bord = shapely.get_coordinates(shapely.line_interpolate_point(droit, np.linspace(0, droit.length, len(k))))
            _, m = normales(bord)
            m = m * np.sign((m * n[k]).sum(1).mean())
            h = ndi.gaussian_filter1d(ndi.median_filter(haut[k], 15, mode="nearest"), 3, mode="nearest") + .06
            o = np.arange(.5, 7.1, .5)                       # derrière le mur : le niveau du quai, et jusqu'où le terrain s'y creuse
            derriere = lire(z, bord[:, :1] - m[:, :1] * o, bord[:, 1:] - m[:, 1:] * o)
            pave = np.minimum(ndi.gaussian_filter1d(ndi.median_filter(np.median(derriere[:, 5:], 1), 15, mode="nearest"), 4, mode="nearest") + .03, h - .12)
            creux = derriere < pave[:, None] - .06
            creux[:, 9:] = False
            large = np.where(creux.any(1), o[len(o) - 1 - creux[:, ::-1].argmax(1)], .5) + .5
            large = ndi.gaussian_filter1d(ndi.maximum_filter1d(large, 25, mode="nearest"), 8, mode="nearest")
            # La dalle passe au-dessus des petites bosses du relief, qui la perçaient ; au-delà de 40 cm, c'est un muret ou une borne
            bosse = np.where((o <= large[:, None] + .5) & (derriere < pave[:, None] + .4), derriere, -9).max(1) + .03
            pave = np.maximum(pave, ndi.gaussian_filter1d(ndi.maximum_filter1d(np.maximum(bosse, pave), 7, mode="nearest"), 1.5, mode="nearest"))
            h = np.maximum(h, pave + .10)
            yield {"bord": bord, "mer": m, "haut": h, "sol": pave, "bas": np.clip(ndi.minimum_filter1d(bas[k], 5), -5, -.6) - .4, "large": np.maximum(large, .8),
                   "saisi": saisi, "digue": saisi and est_une_digue(z, bord, m)}


def franchir(z, a, b, n):
    """Le quai continue-t-il de a à b ? Terre haute d'un côté, eau de l'autre, et une marche franche : une cale de mise à l'eau descend en pente douce et reste ouverte."""
    L = np.hypot(*(b - a))
    t = np.array([-(b - a)[1], (b - a)[0]]) / L
    t = t * np.sign(t @ n) if abs(t @ n) > .2 else t
    p, o = a + (b - a) * np.linspace(0, 1, max(int(L), 2) + 1)[:, None], np.arange(-6, 6.1, .5)
    q = lire(z, p[:, :1] + t[0] * o, p[:, 1:] + t[1] * o)
    terre, eau = q[:, o < -1].max(1), q[:, o > 1].min(1)
    marche = np.array([max(((x < .3) & (x > -.7)).sum() * .5, .5) for x in q])
    return np.mean((terre > .35) & (eau < -.6)) > .75 and np.median(marche) <= 2.5 and np.mean(marche > 4) < .3


def sans_crochet(k):
    """Un mur ne revient pas sur ses pas : les points où il tourne de plus de 110° d'un coup et les boucles de moins de 12 m sont ôtés, sinon la dalle passerait côté eau."""
    p, garde, i = k["bord"], list(range(len(k["bord"]))), 1
    while i < len(garde) - 1:
        u, v = p[garde[i]] - p[garde[i - 1]], p[garde[i + 1]] - p[garde[i]]
        if u @ v < -.35 * np.hypot(*u) * np.hypot(*v):
            del garde[i]
            i = max(i - 1, 1)
        else:
            i += 1
    s = shapely.linestrings(np.stack([p[garde[:-1]], p[garde[1:]]], 1))
    L, fin = np.r_[0, np.cumsum(shapely.length(s))], -1
    for a, b in sorted(zip(*shapely.STRtree(s).query(s, predicate="intersects"))):
        if b > a + 1 and a > fin and L[b] - L[a] < 12:
            garde[a + 1:b + 1], fin = [None] * (b - a), b
    garde = [i for i in garde if i is not None]
    return {c: x[garde] if isinstance(x, np.ndarray) and len(x) == len(p) else x for c, x in k.items()}


def murs_de_quai(z=None):
    """Les murs de quai, sans les digues. Deux morceaux que le tracé sépare (retour d'une jetée, encoche d'un ponton) mais que le relief montre d'un seul tenant sont réunis."""
    z = S.relief() if z is None else z
    murs = [sans_crochet(k) for k in rives_de_port(z) if not k["digue"]]
    cles = ("bord", "mer", "haut", "sol", "bas", "large")
    eau = lambda k, c: k["mer"][:12].mean(0) if c == 0 else k["mer"][-12:].mean(0)

    def bout(k, c):                                                                     # où va le mur à ce bout, sur 8 m
        m = min(8, len(k["bord"]) - 1)
        t = k["bord"][0] - k["bord"][m] if c == 0 else k["bord"][-1] - k["bord"][-1 - m]
        return t / np.hypot(*t)

    while True:
        bouts = [(i, c) for i in range(len(murs)) for c in (0, -1)]
        P = np.array([murs[i]["bord"][c] for i, c in bouts])
        paires = sorted((np.hypot(*(P[u] - P[v])), u, v) for u, v in cKDTree(P).query_pairs(25))
        for d, u, v in paires:
            (i, a), (j, b) = bouts[u], bouts[v]
            if i == j or min(bout(murs[i], a) @ (P[v] - P[u]), bout(murs[j], b) @ (P[u] - P[v])) < -.3 * d:                   # il reviendrait sur ses pas
                continue
            if not franchir(z, P[u], P[v], eau(murs[i], a) + eau(murs[j], b)):
                continue
            A = {c: murs[i][c][::-1] if a == 0 else murs[i][c] for c in cles}                  # A finit au raccord, B y commence
            B = {c: murs[j][c][::-1] if b == -1 else murs[j][c] for c in cles}
            for _ in range(8):                                                                      # un crochet au bout, là où la jetée cachait le bord : on le coupe
                if len(A["bord"]) > 10 and (A["bord"][-1] - A["bord"][-3]) @ (B["bord"][0] - A["bord"][-1]) < 0:
                    A = {c: x[:-1] for c, x in A.items()}
                if len(B["bord"]) > 10 and (B["bord"][0] - B["bord"][2]) @ (A["bord"][-1] - B["bord"][0]) < 0:
                    B = {c: x[1:] for c, x in B.items()}
            d = np.hypot(*(B["bord"][0] - A["bord"][-1]))
            f = np.linspace(0, 1, max(int(round(d)), 1) + 1)[1:-1, None]
            lien = lambda c: A[c][-1] * (1 - f) + B[c][0] * f if A[c].ndim == 2 else (A[c][-1] * (1 - f) + B[c][0] * f)[:, 0]
            r = {c: np.concatenate([A[c], lien(c), B[c]]) for c in cles}
            garde = np.r_[True, np.hypot(*np.diff(r["bord"], axis=0).T) > .05]
            r = sans_crochet({c: x[garde] for c, x in r.items()} | {"saisi": True})
            _, m = normales(r["bord"])
            r["mer"] = m * np.sign((m * r["mer"]).sum(1).mean())
            # Au raccord, le laser a vu la jetée plutôt que le bord : la dalle y prend le niveau du quai derrière elle, et passe d'un morceau à l'autre sans marche
            k, o = slice(max(len(A["bord"]) - 20, 0), len(A["bord"]) + len(f) + 20), np.arange(2.5, 6.1, .5)
            q = np.median(lire(z, r["bord"][k, :1] - r["mer"][k, :1] * o, r["bord"][k, 1:] - r["mer"][k, 1:] * o), 1)
            r["sol"][k] = np.maximum(r["sol"][k], ndi.gaussian_filter1d(ndi.median_filter(q, 9, mode="nearest"), 3, mode="nearest") + .03)
            r["haut"][k] = np.maximum(r["haut"][k], r["sol"][k] + .14)
            for c in ("haut", "sol"):
                r[c][k] = ndi.gaussian_filter1d(r[c], 2.5, mode="nearest")[k]
            r["large"][k] = np.maximum(r["large"][k], 3.)
            murs = [m for q, m in enumerate(murs) if q not in (i, j)] + [r]
            break
        else:
            for i, k in enumerate(murs):                                                                # un mur qui s'arrête juste avant le coin d'un autre va jusqu'à lui
                for c in (0, -1):
                    p, t = k["bord"][c], bout(k, c)
                    lignes = [shapely.LineString(m["bord"]) for j, m in enumerate(murs) if j != i]
                    d = shapely.distance(shapely.Point(p), shapely.intersection(shapely.LineString([p, p + 12 * t]), lignes))
                    d = np.nanmin(np.r_[d, np.inf])
                    if 1 < d < 12 and franchir(z, p, p + t * d, eau(k, c)):
                        n = int(np.ceil(d))
                        plus = {x: np.repeat(k[x][[c]], n, 0) for x in cles} | {"bord": p + t * np.linspace(d / n, d, n)[:, None]}
                        for x in cles:
                            k[x] = np.concatenate([plus[x][::-1], k[x]] if c == 0 else [k[x], plus[x]])
            return [k for k in murs if k["saisi"] or len(k["bord"]) > 14]                        # quelques mètres de mur supposés, seuls sur un rivage naturel : non


def digues(z):
    return [k for k in rives_de_port(z) if k["digue"]]


def dalles_de_quai(murs):
    """Emprise de la dalle entre deux points du bord, et son niveau : 32_terrain_gltf.py tient le terrain juste dessous."""
    for k in murs:
        a, b = k["bord"] + k["mer"] * .08, k["bord"] - k["mer"] * k["large"][:, None]
        yield from zip(shapely.make_valid(shapely.polygons(np.stack([a[:-1], a[1:], b[1:], b[:-1]], 1))), (k["sol"][:-1] + k["sol"][1:]) / 2)


def avancer(k, sol):
    """Dans un angle rentrant, un triangle du terrain coupe au plus court et perce le mur. Là, le mur avance de quelques décimètres : combien, à chaque point.
    Au-delà, c'est de la terre qui affleure devant le quai : elle reste."""
    o = np.arange(.08, .81, .06)

    def besoin(b, w):
        perce = np.stack([np.nan_to_num(sol(b + w * x), nan=-9.) > -.15 for x in o], 1)
        n = np.where(perce.any(1), o[len(o) - 1 - perce[:, ::-1].argmax(1)], 0.)
        return np.where(perce[:, -1], 0., n)
    b, w = k["bord"], k["mer"]
    n, m = besoin(b, w), besoin((b[:-1] + b[1:]) / 2, (w[:-1] + w[1:]) / 2)
    d = np.maximum(n, np.maximum(np.r_[0, m], np.r_[m, 0]))
    return np.maximum(d, ndi.gaussian_filter1d(ndi.maximum_filter1d(d, 3), 1.))


def quais(tas, sol):
    """Mur et couronnement de béton des quais, dalle derrière."""
    total, dalles = 0, []
    beton, vieux, algue, dalle = (92, 89, 82, 255), (74, 71, 64, 255), (30, 33, 25, 255), (60, 58, 53, 255)
    for k in murs_de_quai():
        pousse = avancer(k, sol)[:, None]
        k = k | {"bord": k["bord"] + k["mer"] * pousse, "large": k["large"] + pousse[:, 0]}
        for i in range(0, len(k["bord"]) - 1, 60):
            q, w, y, sol_, v, large = (k[c][i:i + 61] for c in ("bord", "mer", "haut", "sol", "bas", "large"))
            u, n3 = longueurs(q), np.c_[w, np.zeros(len(w))]
            nez, face, dos, fond = q + w * .16, q + w * .08, q - w * .42, q - w * large[:, None]
            total += u[-1]
            dalles.append(shapely.make_valid(shapely.Polygon(np.r_[nez, fond[::-1]])))
            un = np.ones(len(q))
            ruban(tas, "Muret", [dos, nez], [y, y], HAUT, u, (1., 1.6), beton)
            ruban(tas, "Muret", [fond, dos], [sol_, sol_], HAUT, u, (1., 5.6), dalle)
            ruban(tas, "Muret", [nez, nez], [y - .30, y], n3, u, (1., 1.3), beton)
            ruban(tas, "Muret", [face, nez], [y - .30, y - .30], -HAUT, u, (1., 1.1), beton)
            ruban(tas, "Muret", [face, face], [.3 * un, y - .30], n3, u, (un, 1. + y), vieux)
            ruban(tas, "Muret", [face, face], [v, .3 * un], n3, u, (un, 1. - v), algue)
            ruban(tas, "Muret", [dos, dos], [sol_ - .1, y], -n3, u, (1., 1.3), beton)
            # Derrière la dalle, un raccord en pente jusque sous le terrain : ni marche à pic, ni jour sous la dalle
            chute = np.clip(sol_ - np.fmin(sol(fond - w * .4), sol(fond - w * 1.)), 0, 6)
            pas = np.where(chute > .8, .05, .5 + chute)
            pied = fond - w * pas[:, None]
            nor = np.c_[-w * np.minimum(chute / pas, 8)[:, None], np.ones(len(w))]
            ruban(tas, "Muret", [pied, fond], [np.fmin(sol(pied), sol_) - .12, sol_], nor / np.linalg.norm(nor, axis=1)[:, None], u, (1., 1.5), dalle)
        for c, s in ((0, -1), (-1, 1)):                     # un bout de quai est fermé
            p, w, h, z, large = (k[x][c] for x in ("bord", "mer", "haut", "sol", "large"))
            t = np.array([w[1], -w[0]])
            t *= np.sign(t @ (k["bord"][c] - k["bord"][c - s])) or 1
            o = np.r_[-large, np.linspace(-large, -.42, 6)[1:], -.42, .08, .16]
            haut = np.r_[np.full(6, z), h, h, h]
            q, bas = p + w * o[:, None], np.full(9, k["bas"][c])
            bas[:7] = np.fmin(np.nanmin([sol(q[:7] + t * d) for d in (.1, .4)], 0) - .3, z - .3)
            bas[8] = h - .3
            ruban(tas, "Muret", [q, q], [bas, haut], np.r_[t, 0], o + large, (1., 2.), vieux)
    (S.SORTIE / "quais.wkb").write_bytes(shapely.union_all(dalles).wkb)                  # 85_herbe.py n'y sème rien
    return total


def rochers(sol, rng):
    """Blocs posés sur la pente des enrochements. Leur tracé est relevé ; chaque bloc est tiré au sort."""
    g, z, r = S.couche("constructions_lineaires"), S.relief(), []
    for l in shapely.get_parts(g[g.sous_categorie == "ENROCHEMENT"].geometry.values):
        if l.length < 3 or not S.CARRE_BOITE.buffer(-8).contains(l):
            continue
        p, n, haut, bas = bords(l, z, .85)
        for rang in range(5):
            k = (haut - bas > .5) & (rang * .85 < np.clip((haut - bas) * 1.7, .9, 4.4))
            if k.any():
                q = p[k] + n[k] * (rang * .85 + rng.uniform(-.3, .3, k.sum()))[:, None] + rng.uniform(-.25, .25, (k.sum(), 2))
                r.append(np.c_[q, sol(q)])
    for k in digues(z):                 # le tracé suit le pied du talus : les blocs montent vers la crête
        p = points(shapely.LineString(k["bord"]), .85)
        n = k["mer"][cKDTree(k["bord"]).query(p)[1]]
        for o in np.arange(-3.7, 1.3, .8):
            q = p + n * (o + rng.uniform(-.3, .3, len(p)))[:, None] + rng.uniform(-.25, .25, (len(p), 2))
            r.append(np.c_[q, sol(q)])
    r = np.concatenate(r)
    i, j = ((S.CARRE_Y0 + S.CARRE - r[:, 1]) / S.PAS).astype(int), ((r[:, 0] - S.CARRE_X0) / S.PAS).astype(int)
    routes = np.array(S.lire("routes")) >= 2
    if sol.ponts is not None:
        routes.ravel()[sol.ponts["maille"]] = True
    libre = ~ndi.binary_dilation(routes, iterations=2)[i, j]                    # une rampe de ferry ou un pont coupe l'enrochement
    libre[shapely.STRtree([q for q, _ in dalles_de_quai(murs_de_quai(z))]).query(shapely.points(r[:, :2]), predicate="dwithin", distance=.5)[0]] = False       # ni bloc posé sur un quai
    return r[np.isfinite(r).all(1) & (r[:, 2] > -2.2) & libre]


def terrains(tas, sol):
    """Lignes réglementaires des terrains de sport, centrées sur l'emprise relevée. Le tracé peint sur place n'est pas connu."""
    g, n = S.couche("constructions_surfaciques"), 0
    cercle = lambda x, r, a=0, b=2 * np.pi: np.c_[x + r * np.cos(np.linspace(a, b, 40)), r * np.sin(np.linspace(a, b, 40))]
    boite = lambda x0, x1, y: np.array([(x0, -y), (x1, -y), (x1, y), (x0, y), (x0, -y)])
    for genre, f in zip(g.sous_categorie, g.geometry):
        if genre not in ("TERRAIN_FOOT", "TERRAIN_TENNIS", "PLATEAU_MULTI_SPORT") or not S.CARRE_BOITE.buffer(-5).contains(f):
            continue
        r = shapely.get_coordinates(shapely.minimum_rotated_rectangle(f))[:4]
        if np.hypot(*(r[1] - r[0])) < np.hypot(*(r[2] - r[1])):
            r = np.roll(r, -1, 0)
        L, l = np.hypot(*(r[1] - r[0])), np.hypot(*(r[2] - r[1]))
        u = (r[1] - r[0]) / L
        v, c = np.array([-u[1], u[0]]), r.mean(0)
        if genre == "TERRAIN_FOOT" and l > 40:
            a, b, e = min(L * .93, 105) / 2, min(l * .93, 68) / 2, .12
            t = [boite(-a, a, b), np.array([(0, -b), (0, b)]), cercle(0, 9.15)]
            for s in (1, -1):
                t += [boite(s * a, s * (a - 16.5), min(20.16, b - 2)), boite(s * a, s * (a - 5.5), 9.16)]
        elif genre == "TERRAIN_TENNIS" and 9 < l < 13 and L > 21:
            e = .06
            t = [boite(-11.885, 11.885, 5.485), np.array([(-6.4, 0), (6.4, 0)])] + [np.array([(-11.885, y), (11.885, y)]) for y in (-4.115, 4.115)]
            t += [np.array([(x, -4.115), (x, 4.115)]) for x in (-6.4, 6.4)]
        elif L > 18 and L < 70:
            a, b, e = L / 2 - .4, l / 2 - .4, .06
            t = [boite(-a, a, b), np.array([(0, -b), (0, b)]), cercle(0, min(1.8, b / 2))] + [boite(s * a, s * (a - 5.8), 2.45) for s in (1, -1)]
        else:
            continue
        n += 1
        for q in t:
            q = np.concatenate([np.linspace(x, y, max(2, int(np.hypot(*(y - x)) / 3) + 1))[:-1] for x, y in zip(q[:-1], q[1:])] + [q[-1:]])
            for x, y in zip(q[:-1], q[1:]):                 # coins francs : un morceau par côté
                if np.hypot(*(y - x)) < 1e-6:
                    continue
                w = np.array([x, y])
                w = c + w[:, :1] * u + w[:, 1:] * v
                _, m = normales(w)
                b = [w + m * e / 2, w - m * e / 2]
                ruban(tas, "Marquage", b, [sol(k) + SOULEVE for k in b], HAUT, longueurs(w), (0, e), (255, 255, 255, 255))
    return n


def roche(graine):
    """Bloc de basalte d'un mètre de large : une boule taillée par quelques plans, arêtes usées, surface piquée, lichen clair et mousse sur le dessus."""
    rng = np.random.default_rng(graine)
    H, L = 60, 120
    i, j = np.meshgrid(np.linspace(0, np.pi, H + 1), np.linspace(0, 2 * np.pi, L + 1), indexing="ij")
    d = np.stack([np.sin(i) * np.cos(j), np.sin(i) * np.sin(j), np.cos(i)], -1)
    grille = [rng.normal(size=(24, 24, 24)) for _ in range(4)]
    bruit = lambda p, pas, k: ndi.map_coordinates(grille[k], (p / pas).reshape(-1, 3).T + 7, order=3, mode="grid-wrap").reshape(p.shape[:-1])
    a = rng.normal(size=(16, 3))
    a /= np.linalg.norm(a, axis=1)[:, None]
    plans = rng.uniform(.36, .52, 16) / np.maximum(d @ a.T, .25)
    r = np.minimum(-np.log(np.exp(-28 * plans).sum(-1)) / 28 + .02, .62)                                   # minimum adouci : une arête usée par la pluie
    creux = .022 * bruit(d, .42, 0) + .011 * bruit(d, .17, 1) + .005 * bruit(d, .07, 2)
    s = d * (r + creux)[..., None] * (1, .85, .72)
    n = np.cross(np.gradient(s, axis=0), np.gradient(s, axis=1))
    n[0], n[-1] = (0, 0, 1), (0, 0, -1)
    joint = n[:, 0] + n[:, -1]                                                                            # premier et dernier méridien : le même
    n[:, 0], n[:, -1] = joint, joint
    n /= np.maximum(np.linalg.norm(n, axis=-1), 1e-9)[..., None]
    k = np.arange(H * (L + 1)).reshape(H, L + 1)[:, :-1].ravel()
    f = np.concatenate([np.c_[k, k + L + 1, k + L + 2], np.c_[k, k + L + 2, k + 1]])
    marche = lambda x, y, v: (lambda u: u * u * (3 - 2 * u))(np.clip((v - x) / (y - x), 0, 1))
    lichen, mousse = marche(.5, 1.1, bruit(d, .2, 3)), marche(.25, .8, n[..., 2] + .35 * bruit(d, .3, 1)) * .65
    c = np.array([.056, .053, .049]) * np.exp(12 * creux + .22 * bruit(d, .05, 3))[..., None]                 # basalte sec ; les creux gardent la terre
    c = c * (1 - .45 * lichen[..., None]) + np.array([.13, .13, .115]) * .45 * lichen[..., None]
    c = c * (1 - mousse[..., None]) + np.array([.040, .052, .019]) * mousse[..., None]
    c = np.clip(c * 255, 0, 255).round().reshape(-1, 3)
    return {"nom": "Sombre", "sommets": vers_gltf(s.reshape(-1, 3)), "triangles": f, "normales": vers_gltf(n.reshape(-1, 3)),
            "uv": np.zeros((len(c), 2)), "couleurs": np.c_[c, np.full(len(c), 255)].astype("u1")}


def barre(a, b, l, e=None):
    """Barreau à quatre faces, du point a au point b."""
    a, b = np.array(a, "f8"), np.array(b, "f8")
    t = (b - a) / np.linalg.norm(b - a)
    x = np.cross(t, [0, 0, 1.]) if abs(t[2]) < .9 else np.array([1., 0, 0])
    x /= np.linalg.norm(x)
    y = np.cross(t, x)
    s, tri, nor = [], [], []
    for u, w, lu in ((x, y, l), (y, x, e or l), (-x, y, l), (-y, x, e or l)):
        autre = (e or l) if lu == l else l
        q = [a + u * lu / 2 - w * autre / 2, a + u * lu / 2 + w * autre / 2, b + u * lu / 2 + w * autre / 2, b + u * lu / 2 - w * autre / 2]
        k = len(s)
        f = [(k, k + 1, k + 2), (k, k + 2, k + 3)]
        if np.dot(np.cross(q[1] - q[0], q[2] - q[0]), u) < 0:
            f = [c[::-1] for c in f]
        s += q
        tri += f
        nor += [u] * 4
    return np.array(s), np.array(tri), np.array(nor)


def panneaux():
    """Trois clôtures de 2 m de long et 1 m de haut, étirées à la hauteur voulue : grillage, barreaux, tôle."""
    L = PANNEAU
    fil = [barre((-L / 2, 0, 0), (-L / 2, 0, 1.03), .05), barre((-L / 2, 0, .98), (L / 2, 0, .98), .025), barre((-L / 2, 0, .04), (L / 2, 0, .04), .012)]
    pas = .07
    for x in np.arange(-L / 2 - 1, L / 2, pas):
        for s in (1, -1):
            a, b = np.array([x * s, 0, .04]), np.array([(x + .94) * s, 0, .98])
            t0, t1 = 0., 1.
            for lim in (-L / 2, L / 2):     # coupe au bord du panneau
                t = (lim - a[0]) / (b[0] - a[0])
                if 0 < t < 1:
                    t0, t1 = (t, t1) if (a[0] < -L / 2 or a[0] > L / 2) and abs(lim - a[0]) < abs(lim - b[0]) + 2 and not -L / 2 <= a[0] <= L / 2 else (t0, t)
            q0, q1 = a + (b - a) * t0, a + (b - a) * t1
            if np.linalg.norm(q1 - q0) > .03 and max(abs(q0[0]), abs(q1[0])) <= L / 2 + 1e-6:
                fil.append(barre(q0, q1, .004))
    fer = [barre((-L / 2, 0, 0), (-L / 2, 0, 1.03), .06)] + [barre((-L / 2, 0, z), (L / 2, 0, z), .035, .02) for z in (.08, .90)]
    fer += [barre((x, 0, .03), (x, 0, 1.), .016) for x in np.arange(-L / 2 + .11, L / 2, .11)]
    tole = [barre((-L / 2, 0, 0), (-L / 2, 0, 1.), .05)]
    x = np.linspace(-L / 2, L / 2, 161)
    y = .012 * np.sin(x / .076 * 2 * np.pi)
    n = np.c_[-np.gradient(y, x), np.ones(len(x)), np.zeros(len(x))]
    n /= np.linalg.norm(n, axis=1)[:, None]
    k, i = len(x), np.arange(len(x) - 1)
    for s in (1, -1):
        v = np.concatenate([np.c_[x, y + s * .001, np.zeros(k)], np.c_[x, y + s * .001, np.ones(k)]])
        f = np.concatenate([np.c_[i, i + k, i + 1], np.c_[i + 1, i + k, i + k + 1]])
        tole.append((v, f if s > 0 else f[:, ::-1], np.concatenate([n, n]) * s))
    d = PRODUITS / "modeles" / "clotures"
    for nom, l, c in (("grillage", fil, (150, 155, 150)), ("barreaux", fer, (255, 255, 255)), ("tole", tole, (255, 255, 255))):
        debut = np.cumsum([0] + [len(m[0]) for m in l[:-1]])
        s = np.concatenate([m[0] for m in l])
        ecrire_glb(d / f"{nom}.glb", [{"nom": "Metal" if nom == "grillage" else "Peinture", "sommets": vers_gltf(s), "triangles": np.concatenate([m[1] + k for m, k in zip(l, debut)]),
                                       "normales": vers_gltf(np.concatenate([m[2] for m in l])), "uv": np.zeros((len(s), 2)),
                                       "couleurs": np.tile(np.array([*c, 255], "u1"), (len(s), 1))}])


def limites(tas, sol):
    for k, nom in enumerate("abc"):
        ecrire_glb(PRODUITS / "modeles" / "clotures" / f"rocher_{nom}.glb", [roche(k)])
    rng = np.random.default_rng(78)
    laser = np.nan_to_num(np.array(S.lire("hauteur")))
    laser = ndi.maximum_filter(np.where(laser < 3, laser, 0), 3)
    g = S.couche("constructions_lineaires")
    noms = ["clotures/SM_grillage", "clotures/SM_barreaux", "clotures/SM_tole", "Arbres/SM_haie_rouge", "Arbres/SM_haie_rose", "Arbres/SM_haie_verte",
            "clotures/SM_rocher_a", "clotures/SM_rocher_b", "clotures/SM_rocher_c"]
    table, km, mesure, poids = [], {}, {}, np.array([p for _, p in MURS], "f8")
    # La largeur des rues est déduite, la clôture est relevée : là où la chaussée déborde dessus, un trait en pleine rue serait pire que rien
    rue = shapely.from_wkb((S.SORTIE / "chaussee.wkb").read_bytes())
    vide, bord = shapely.union(SANS_MUR, shapely.buffer(rue, -.5)), shapely.boundary(rue)
    shapely.prepare(vide)
    shapely.prepare(bord)
    for genre in ("MUR", "CLOTURE", "HAIE", "MUR_SOUTENEMENT"):
        for l in shapely.get_parts(shapely.difference(shapely.intersection(g[g.sous_categorie == genre].geometry.values, S.CARRE_BOITE.buffer(-.5)), vide)):
            if l.length < 1.5 or not S.CARRE_BOITE.contains(l):
                continue
            km[genre] = km.get(genre, 0) + l.length / 1000
            if genre == "MUR_SOUTENEMENT":
                for p in couper(points(l, 1.)):
                    soutenement(tas, sol, p)
                continue
            h, vu = hauteurs(points(l, .5), laser, genre)
            mesure[genre] = mesure.get(genre, 0) + vu * l.length / 1000
            rvb = MURS[rng.choice(len(MURS), p=poids / poids.sum())][0]
            if genre == "MUR":
                for p in couper(points(l, 1.5)):
                    mur(tas, sol, p, h, rvb)
                continue
            if genre == "HAIE":
                p = points(l, .95)
                k = np.where(rng.uniform(size=len(p)) < .12, rng.integers(3, 5, len(p)), 5)          # surtout des haies taillées, quelques pieds fleuris
                if rng.uniform() < .16:
                    k[:] = rng.integers(3, 5)
                z = sol(p) - .05
                serre = np.where(shapely.dwithin(bord, shapely.points(p), 1.2), .6, 1.)          # au bord de la rue, une haie est taillée à l'aplomb : le trottoir reste libre
                table += [(m, *q, a, rng.uniform(0, 360), s * rng.uniform(.75, 1.), h / {3: 1.6, 4: 2.3, 5: 1.7}[m] * rng.uniform(.9, 1.1), rng.uniform()) for m, q, a, s in zip(k, p, z, serre)]
                continue
            m = int(rng.choice(3, p=[.5, .32, .18]))
            pied = .0 if m == 2 else float(rng.choice([0, .4, .6], p=[.4, .35, .25]))      # soubassement maçonné
            pied = min(pied, h - .7)
            pied = pied if pied > .2 else 0
            teinte = rng.uniform()
            c = shapely.get_coordinates(l)
            for a, b in zip(c[:-1], c[1:]):             # panneaux droits entre deux sommets
                L = np.hypot(*(b - a))
                if L < .3:
                    continue
                n = max(1, round(L / PANNEAU))
                q = a + (b - a) * ((np.arange(n) + .5) / n)[:, None]
                if pied:                                # un palier par panneau : le grillage s'y pose sans jour
                    for p in couper(a + (b - a) * (np.arange(n + 1) / n)[:, None]):
                        mur(tas, sol, p, pied, rvb, chape=False, pas=1)
                demi = (b - a) / n / 2
                z0, z1 = sol(q - demi), sol(q + demi)
                lacet = -np.degrees(np.arctan2(b[1] - a[1], b[0] - a[0]))
                if pied:
                    table += [(m, *x, y, lacet, L / n / PANNEAU, h - pied, teinte) for x, y in zip(q, np.maximum(z0, z1) + pied - .03)]
                    continue
                for x, u, v in zip(q, z0, z1):          # à même le sol : posé sur le bout le plus bas, et plus haut d'autant ; en pente raide, des panneaux d'un mètre
                    k = 1 if abs(u - v) < .35 else max(1, round(L / n))
                    for i in range(k):
                        c0, c1 = u + (v - u) * i / k, u + (v - u) * (i + 1) / k
                        table.append((m, *(x + demi * ((2 * i + 1) / k - 1)), min(c0, c1) - .03, lacet, L / n / k / PANNEAU, h + abs(c1 - c0), teinte))
    blocs = rochers(sol, rng)
    k = len(blocs)
    taille = rng.uniform(.8, 1.7, k)
    a = np.concatenate([np.array(table, "f8"), np.c_[rng.integers(6, 9, k), blocs[:, :2], blocs[:, 2] + .12 * taille, rng.uniform(0, 360, k), taille, taille * rng.uniform(.75, 1.1, k),
                                                     rng.uniform(size=k)]])
    t = np.zeros(len(a), P.T_INSTANCE)
    t["modele"] = a[:, 0]
    t["x"], t["y"], t["z"] = 100 * (a[:, 1] - ORIGINE[0]), 100 * (ORIGINE[1] - a[:, 2]), 100 * a[:, 3]
    for i, c in enumerate(("lacet", "large", "haut", "teinte"), 4):
        t[c] = a[:, i]
    assert np.isfinite(a).all(), "objet hors du relief"
    P.ecrire_instances("limites", [(n, 900. if n.startswith("clotures") else 0.) for n in noms], t)
    return {"km": {k: round(v, 1) for k, v in km.items()}, "km_hauteur_laser": {k: round(v, 1) for k, v in mesure.items()}, "objets": len(t), "blocs_d_enrochement": k}


def rues():
    sol, tas = Sol(), Tas("rues")
    liste = list(troncons())
    zebres = passages(liste)
    traits = lignes(liste, zebres)
    np.save(S.SORTIE / "passages.npy", zebres)
    deduits = voies(liste, zebres, traits)
    peindre(tas, sol, zebres, traits + deduits)
    sport = terrains(tas, sol)
    contour, rues = chaussee()
    shapely.prepare(contour)
    (S.SORTIE / "chaussee.wkb").write_bytes(contour.wkb)
    return {"passages_pietons": len(zebres), "terrains_de_sport": sport, "traits_km": round(float(sum(longueurs(q)[-1] for q in traits)) / 1000, 1),
            "traits_deduits": len(deduits),
            "bordures_km": round(border(tas, sol, contour, rues, zebres) / 1000, 1), "triangles_rues": tas.ecrire()}


def murs():
    panneaux()
    tas = Tas("murs")
    sol = Sol()
    return {**limites(tas, sol), **surfaces(tas, sol), "quais_km": round(quais(tas, sol) / 1000, 1), "triangles_murs": tas.ecrire()}


def main():
    f = RAPPORTS / "rues.json"
    bilan = json.loads(f.read_text(encoding="utf-8")) if f.exists() else {}
    parts = [globals()[x] for x in sys.argv[1:]] or [rues, murs]
    with ProcessPoolExecutor(len(parts)) as ex:
        for r in [ex.submit(p) for p in parts]:
            bilan |= r.result()
    f.write_text(json.dumps(bilan, indent=1, ensure_ascii=False), encoding="utf-8")
    print(json.dumps(bilan, ensure_ascii=False))


if __name__ == "__main__":
    main()
