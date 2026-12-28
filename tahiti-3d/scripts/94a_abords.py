"""Entrées de parcelle et abords des maisons : portails, piliers, allées en béton, tour de maison bétonné, lianes sur les clôtures.

Mesuré : les ouvertures (le vide entre deux limites de la BD carto), les murs des maisons, le bord de la chaussée. Rien de tout cela ne bouge.
Déduit : tout le reste. Un portail est toujours dessiné ouvert, ses vantaux rabattus dans la cour ou glissé derrière son mur : l'entrée reste libre jusqu'à la rue.
Là où un vantail ouvert toucherait un bâtiment, un tronc, une voiture ou une autre clôture, il n'y en a pas : seulement deux piliers.
Les allées et le tour des maisons viennent de l'orthophoto par drone de la vallée de la Hamuta (2023), regardée à l'œil : dalles d'environ 3 m, joints
où pousse l'herbe, bande de 50 à 70 cm au pied des murs.
Entrées : unreal/limites.npz (78b_limites.py), tables d'objets de 79, 76b, 92b. À lancer après elles et avant 94b_jardin_poser.py, qui range ses objets autour.
Sorties : modeles/clotures/{vantail,coulissant,poteau}_*.glb, gltf/habillage/SM_abords_*.glb et habillage_abords.json, unreal/abords.npz (surfaces et contours),
          Donnees/instances_abords.bin, docs/rapports/abords.json. Dans instances_mobilier.bin, une voiture garée sur une dalle monte de l'épaisseur de la dalle :
          96_nuit.py, qui pose les ombres sous les voitures, passe donc après.
Usage : python scripts/94a_abords.py [modeles] [poser]     (rien : tout) ; deux minutes
"""
import importlib
import json
import sys

import geopandas as gpd
import numpy as np
import shapely
from scipy import ndimage as ndi
from scipy.spatial import cKDTree

from commun import CARRE, CARRE_X0, CARRE_Y0, ORIGINE, PRODUITS, RAPPORTS
from maillage import Sol

L_, V, T = (importlib.import_module(n) for n in ("78b_limites", "88_vie", "91_trottoirs"))
R, S, P = L_.R, L_.S, L_.P
COIN = np.array([CARRE_X0, CARRE_Y0], "f8")
SORTIE = PRODUITS / "unreal" / "abords.npz"
VANTAUX = {"vantail_tole": 1.6, "vantail_barreaux": 1.6, "vantail_grillage": 1.6, "vantail_lames": 1.6}      # hauteur dessinée ; tous font 1,5 m de large
COULISSANTS = {"coulissant_tole": 1.7, "coulissant_barreaux": 1.7}                                             # 3,6 m de large
POTEAUX = {"poteau_tendeur": 1.6, "poteau_carre": 1.6}
BETON = (.34, .325, .29)
MAISON = (55, 330, 2.2, 8.5)            # m², m : les mêmes maisons que 94b_jardin_poser.py


def vers(a):
    return np.stack([np.cos(a), np.sin(a)], -1)


def gauche(v):
    return np.stack([-v[..., 1], v[..., 0]], -1)


# ---------------------------------------------------------------- modèles
def cadre(m, l, H, e=.045, peint=1., rouille=.35, bas=.06):
    for x in (e / 2 + .02, l - e / 2):
        m.barre((x, 0, bas), (x, 0, H), e, peint=peint, rouille=rouille)
    for z in (bas + e / 2, H - e / 2):
        m.barre((.02, 0, z), (l, 0, z), e, peint=peint, rouille=rouille + .1)


def gonds(m, H, peint=0.):
    for z in (.32, H - .30):
        m.tube((.005, 0, z - .05), (.005, 0, z + .05), .016, rouille=.7, peint=peint)


def modeles():
    r = {}
    for nom, H in VANTAUX.items():
        m, l = L_.Modele(), 1.5
        gonds(m, H)
        if nom == "vantail_tole":
            cadre(m, l, H)
            m.barre((.04, -.004, .85), (l - .03, -.004, .85), .04, .03, rouille=.5)
            L_.nervures(m, .05, l - .03, .09, H - .03, rouille=.45)
        elif nom == "vantail_barreaux":                     # soubassement plein, barreaux en pointe
            cadre(m, l, H - .10)
            m.barre((.04, 0, .62), (l - .03, 0, .62), .04, .03, rouille=.5)
            for s in (1, -1):
                m.face([(.05, s * .004, .10), (l - .03, s * .004, .10), (l - .03, s * .004, .62), (.05, s * .004, .62)], np.array([0, s, 0.]), .96, .55)
            for x in np.arange(.15, l - .06, .115):
                m.barre((x, 0, .62), (x, 0, H - .05), .016, pointe=.05)
        elif nom == "vantail_grillage":                     # cadre et diagonale galvanisés
            for x in (.045, l - .024):
                m.tube((x, 0, .06), (x, 0, H), .021, rouille=.4)
            for z in (.08, H - .03, H * .52):
                m.tube((.045, 0, z), (l - .024, 0, z), .019, rouille=.45, bouchon=False)
            m.tube((.05, 0, .10), (l - .03, 0, H * .52), .014, 6, rouille=.5, bouchon=False)
            m.maille(0, .045, l - .024, [(.022, .08), (.022, H - .03)], rouille=.45)
        else:                                               # lames d'aluminium horizontales
            cadre(m, l, H, .06, rouille=0.)
            for z in np.arange(.14, H - .10, .118):
                m.barre((.06, 0, z + .05), (l - .04, 0, z + .05), .10, .022, ton=.97, rouille=0.)
        m.barre((l - .10, .03, 1.0), (l - .10, -.03, 1.0), .05, .09, ton=.6, peint=0., rouille=.5)       # serrure
        r[nom] = m.ecrire(nom, H)
    for nom, H in COULISSANTS.items():
        m, l = L_.Modele(), 3.6
        cadre(m, l, H, .06)
        for x in (1.2, 2.4):
            m.barre((x, -.01, .12), (x, -.01, H - .06), .045)
        if nom == "coulissant_tole":
            L_.nervures(m, .05, l - .04, .12, H - .05, rouille=.45)
        else:
            for x in np.arange(.15, l - .06, .12):
                m.barre((x, 0, .12), (x, 0, H - .06), .018)
        for x in (.5, l - .5):                              # galets
            m.tube((x, -.02, .035), (x, .02, .035), .035, 12, rouille=.8)
        r[nom] = m.ecrire(nom, H)
    for nom, H in POTEAUX.items():
        m = L_.Modele()
        if nom == "poteau_tendeur":                         # fin de ligne d'un grillage : la jambe de force part vers les panneaux, +X
            m.tube((0, 0, 0), (0, 0, H + .05), .030, rouille=.45)
            m.tube((.02, .03, H * .80), (.95, .03, 0), .019, rouille=.5, bouchon=False)
        else:
            m.barre((0, 0, 0), (0, 0, H + .04), .05, pointe=.012)
        r[nom] = m.ecrire(nom, H)
    print("portails et poteaux, triangles :", r, flush=True)


# ---------------------------------------------------------------- ouvertures
def jambages(b, limites, batiments):
    """En face d'un bout libre, à moins de 6 m dans son prolongement : le flanc d'une autre limite ou le mur d'une maison ferme aussi l'entrée.
    Ce point est ajouté à la liste des bouts, comme un mur qui tient déjà debout."""
    p, s = b[:, :2], b[:, 2:4]
    murs = np.concatenate([limites, shapely.boundary(batiments)])
    arbre, rayon = shapely.STRtree(murs), shapely.linestrings(np.stack([p - s * .3, p - s * 6.2], 1))
    i, j = arbre.query(rayon, predicate="intersects")
    c = shapely.intersection(rayon[i], murs[j])
    d = shapely.distance(c, shapely.points(p[i]))
    r = []
    for k in np.unique(i):
        l = d[i == k].min()
        if l > 1.:
            r.append(np.r_[p[k] - s[k] * l, -s[k], 0, b[k, 5], b[k, 6], 0, -1, -1, b[k, 10:]])
    return np.concatenate([b, np.array(r).reshape(-1, b.shape[1])])


def ouvertures(b, chaussee, limites):
    """Paires de bouts libres qui se font face au bord d'une rue : (i, j, largeur, milieu, direction de la cour)."""
    p, s = b[:, :2], b[:, 2:4]
    arbre, r = cKDTree(p), []
    for i, j in arbre.query_pairs(6.2):
        d = p[j] - p[i]
        l = np.hypot(*d)
        if l < .95 or s[i] @ d > .3 * l or s[j] @ d < -.3 * l:                          # aucune des deux ne revient vers l'autre
            continue
        r.append((l, i, j))
    ligne = shapely.STRtree(limites)
    pris, ok = set(), []
    shapely.prepare(chaussee)
    for l, i, j in sorted(r):
        if i in pris or j in pris:
            continue
        m, t = (p[i] + p[j]) / 2, (p[j] - p[i]) / l
        q = shapely.LineString([p[i] + t * .3, p[j] - t * .3]) if l > .9 else shapely.Point(m)
        dist = chaussee.distance(shapely.Point(m))
        if not .5 < dist < 9 or chaussee.intersects(q) or len(ligne.query(q, predicate="intersects")):
            continue
        rue = shapely.get_coordinates(shapely.shortest_line(shapely.Point(m), chaussee))[1] - m
        n = gauche(t)
        if abs(n @ rue) < .55 * np.hypot(*rue):              # l'ouverture doit regarder la rue
            continue
        pris |= {i, j}
        ok.append((i, j, l, *m, *(n * -np.sign(n @ rue)), dist))
    return np.array(ok)


def couloirs(trous):
    """Ce qui doit rester libre pour entrer : 64 cm à pied, 90 cm en voiture, de 1,5 m avant l'ouverture à 3 m après."""
    m, d = trous[:, 3:5], trous[:, 5:7]
    return shapely.buffer(shapely.linestrings(np.stack([m - d * 1.5, m + d * 3.], 1)), np.where(trous[:, 2] < 1.75, .32, .45))


class Place:
    """Ce qu'un vantail, une allée ou une dalle ne doit pas toucher."""
    def __init__(self, batiments, limites):
        nm, pm, tm = T.instances("mobilier")
        auto = np.isin(nm, list(V.VEHICULES))
        self.voitures = shapely.transform(V.boites(tm[auto], nm[auto])[2], lambda c: c + V.COIN)
        rayon = T.troncs()[0]
        pa = T.instances("arbres")[1]
        self.troncs = shapely.buffer(shapely.points(pa), np.maximum(rayon, .12))
        self.gros_troncs = shapely.STRtree(self.troncs[rayon > 0])
        objets = [pm[~auto]] + [T.instances(n)[1] for n in ("osm", "rue", "rue_osm")]
        self.arbres = [(shapely.STRtree(batiments), .06), (shapely.STRtree(self.troncs), .05), (shapely.STRtree(self.voitures), .10),
                       (shapely.STRtree(shapely.buffer(shapely.points(np.concatenate(objets)), .3)), 0.)]
        self.limites, self.batiments = shapely.STRtree(limites), self.arbres[0][0]

    def libre(self, f, jeu_limite=None):
        if any(len(a.query(f, predicate="dwithin", distance=d)) for a, d in self.arbres):
            return False
        return jeu_limite is None or not len(self.limites.query(f, predicate="dwithin", distance=jeu_limite))


def table(l, modeles_):
    t = np.zeros(len(l), P.T_INSTANCE)
    a = np.array([x[1:] for x in l], "f8")
    assert np.isfinite(a).all(), "objet hors du relief"
    t["modele"] = [modeles_.index(x[0]) for x in l]
    t["x"], t["y"], t["z"], t["lacet"] = 100 * (a[:, 0] - ORIGINE[0]), 100 * (ORIGINE[1] - a[:, 1]), 100 * a[:, 2], -np.degrees(a[:, 3])
    t["large"], t["haut"], t["teinte"] = a[:, 4:].T
    return t


def tirage(graine, p):
    """Un hasard propre à chaque lieu : une entrée changée ailleurs ne change pas celle-ci."""
    return np.random.default_rng([graine, *np.asarray(p, int)])


def rattrapage(b, sol):
    """De combien le dernier panneau d'une ligne dépasse la hauteur de la clôture à son bout : il est calé sur le plus haut de ses deux bouts."""
    return np.nan_to_num(np.clip(sol(b[:, :2] + b[:, 2:4] * 2.3) - sol(b[:, :2]), 0, .5)) * (b[:, 4] == 1)


def portails(b, trous, sol, place, tas):
    """Piliers et vantaux de chaque ouverture. Rend les objets posés, les emprises des vantaux et ce qu'on a trouvé."""
    objets, formes, n, plus = [], [], {}, rattrapage(b, sol)
    noter = lambda k: n.__setitem__(k, n.get(k, 0) + 1)
    for i, j, l, mx, my, cx, cy, _ in trous:
        i, j, m, dedans, al = int(i), int(j), np.array([mx, my]), np.array([cx, cy]), tirage(9410, (mx, my))
        t = (b[j, :2] - b[i, :2]) / l
        fiche = b[i] if b[i, 4] >= b[j, 4] else b[j]
        h = float(np.clip(max(b[i, 5], b[j, 5]), 1.15, 1.95))
        teinte = float(al.uniform(0, .34) if al.random() < .6 else fiche[9] if fiche[4] else al.uniform())                    # blanc le plus souvent
        # Un pilier maçonné existe déjà au bout d'un mur ou d'un soubassement (78b_limites.py) ; ailleurs, un pilier de béton carré
        largeur = []
        for k, s in ((i, 1), (j, -1)):
            maconne = b[k, 4] == 0 or b[k, 7] > 0
            if not maconne:
                c = b[k, :2] - t * s * .06
                q = shapely.box(*(c - .12), *(c + .12))
                if place.libre(q):
                    z = sol(c[None])[0]
                    L_.piliers(tas, c[None], t[None], .20, z - .3, z + max(h, b[i, 5] + plus[i], b[j, 5] + plus[j]) + .15, z, L_.teinte(BETON if al.random() < .5 else L_.MURS[al.integers(4)][0], L_.ENDUIT, al.uniform()))
                    noter("piliers_ajoutes")
            largeur.append(.03 if maconne else .05)
        if l > 5.8 or al.random() < .18:
            noter("ouvertures_sans_portail")
            continue
        jeu, seul = sum(largeur) + .03, l < 1.75
        genre = ["vantail_tole", "vantail_barreaux", "vantail_grillage", "vantail_lames"][al.choice(4, p=[.38, .30, .20, .12] if fiche[4] == 0 or fiche[7] else [.26, .20, .46, .08])]
        cotes = [(i, 1, (l - jeu))] if seul else [(i, 1, (l - jeu) / 2 - .02), (j, -1, (l - jeu) / 2 - .02)]
        poses = []
        for k, s, w in cotes:
            gond = b[k, :2] + t * s * largeur[0 if k == i else 1] + dedans * .04
            z0 = sol(gond[None])[0]
            for a in np.radians(al.permutation([90, 95, 101, 98 if seul else 82]).tolist() + [108, 116, 124, 86, 135, 150]):
                d = t * s * np.cos(a) + dedans * np.sin(a)
                q = gond + d * np.linspace(.1, w, 6)[:, None]
                f = shapely.LineString([gond + d * .12, gond + d * w]).buffer(.05, cap_style="flat")
                z = sol(q)
                if not np.isfinite(z).all() or z.max() - z0 > .16 or z0 - z.min() > .30 or not place.libre(f):
                    continue
                c = place.limites.query(f, predicate="dwithin", distance=.03)
                if len(c):
                    continue
                poses.append((genre, *gond, max(z.max(), z0) - .015, float(np.arctan2(d[1], d[0])), w / 1.5, h, teinte))
                formes.append(f)
                break
        if len(poses) < len(cotes):                          # un vantail coulissant, rangé derrière la clôture d'un côté
            formes = formes[:len(formes) - len(poses)]
            poses = []
            if not seul and l > 2.2:
                for k, s in ((i, -1), (j, 1)):
                    d, w = t * s, l + .12                    # le long de la clôture, en s'éloignant de l'ouverture
                    a0 = b[k, :2] + dedans * .24 - d * .05
                    f = shapely.LineString([a0, a0 + d * w]).buffer(.05, cap_style="flat")
                    q = a0 + d * np.linspace(0, w, 8)[:, None]
                    z = sol(q)
                    if np.isfinite(z).all() and np.ptp(z) < .16 and place.libre(f) and not len(place.limites.query(f, predicate="dwithin", distance=.06)):
                        poses = [(("coulissant_barreaux", "coulissant_tole")[al.integers(2)], *a0, z.max() + .01, float(np.arctan2(d[1], d[0])), w / 3.6, h, teinte)]
                        formes.append(f)
                        zr = sol(np.array([a0, a0 - d * l]))
                        if np.isfinite(zr).all() and np.ptp(zr) < .10:
                            L_.blocs(tas, (a0 - d * l / 2)[None], t[None], l / 2, .02, zr.min() - .05, zr.max() + .012, zr.min(), L_.teinte((.12, .10, .09), L_.ENDUIT, .02))
                        break
        if poses:
            objets += poses
            noter(("portillons" if seul else "portails_coulissants" if poses[0][0].startswith("coul") else "portails_a_deux_vantaux"))
        else:
            noter("ouvertures_sans_place_pour_un_vantail")
    barre = set(shapely.STRtree(formes).query(couloirs(trous), predicate="intersects")[1])                                    # le vantail du voisin peut gêner aussi
    n["vantaux_retires_d_un_passage"] = len(barre)
    return ([x for i, x in enumerate(objets) if i not in barre], [x for i, x in enumerate(formes) if i not in barre], n)


# ---------------------------------------------------------------- dalles
def dalle(tas, sol, f, c, eps=.022, pas=1.1, plan=None):
    """Dalle de béton drapée sur le sol, tranche enterrée. Uw.x : la distance au bord, où la terre et la mousse gagnent. plan : (a, b, c), la dalle est plane."""
    f = shapely.segmentize(shapely.make_valid(f), pas)
    r = 0
    for p in shapely.get_parts(f):
        if p.geom_type != "Polygon" or p.area < .15:
            continue
        coeur = next((shapely.segmentize(k, pas) for d in (.25, .12, .05) if not (k := p.buffer(-d, join_style="mitre")).is_empty), shapely.Polygon())
        morceaux = [p.difference(coeur), coeur]              # sans la couronne, tous les sommets sont au bord et la terre couvre la dalle entière
        tri = np.concatenate([shapely.get_coordinates(shapely.get_parts(shapely.constrained_delaunay_triangles(m))).reshape(-1, 4, 2)[:, :3] for m in morceaux if not m.is_empty])
        s, i = np.unique(np.round(tri.reshape(-1, 2), 4), axis=0, return_inverse=True)
        i = np.ravel(i).reshape(-1, 3)
        if plan is None:
            z = np.nanmax([sol(s + d) for d in ((0, 0), (.3, 0), (-.3, 0), (0, .3), (0, -.3))], 0) + eps
            milieu = s[i].mean(1)                            # le sol ne doit percer aucun triangle
            dz = sol(milieu) + eps * .6 - z[i].mean(1)
            np.maximum.at(z, i.ravel(), (z[i] + np.maximum(dz, 0)[:, None]).ravel())
        else:
            z = (s - plan[3:]) @ plan[:2] + plan[2]
        u, v = s[i[:, 1]] - s[i[:, 0]], s[i[:, 2]] - s[i[:, 0]]
        i = np.where((u[:, 0] * v[:, 1] - u[:, 1] * v[:, 0] < 0)[:, None], i[:, ::-1], i)
        bord = shapely.distance(shapely.points(s), shapely.boundary(p))
        q = s - s[0]
        tas.ajouter("MurCloture", np.c_[s, z], i, np.tile(R.HAUT, (len(s), 1)), np.c_[q, bord, 0 * z], c)
        r += len(i)
        hz = {tuple(k): v for k, v in zip(s, z)}
        for a in (p.exterior, *p.interiors):
            w = np.round(shapely.get_coordinates(a), 4)
            y = np.array([hz.get(tuple(k), np.nan) for k in w])
            n = np.array([w[1:, 1] - w[:-1, 1], w[:-1, 0] - w[1:, 0]]).T
            n = n / np.maximum(np.hypot(*n.T), 1e-9)[:, None] * (1 if a.is_ccw else -1) * (1 if a is p.exterior else -1)
            o = np.zeros(len(w) - 1)
            qd = np.stack([np.c_[w[:-1], y[:-1] - .16], np.c_[w[1:], y[1:] - .16], np.c_[w[1:], y[1:]], np.c_[w[:-1], y[:-1]]], 1)
            uv = np.stack([np.c_[o, o, o + .1, o - .1], np.c_[o + pas, o, o + .1, o - .1], np.c_[o + pas, o + .16, o, o + .05], np.c_[o, o + .16, o, o + .05]], 1)
            L_.carres(tas, qd, np.c_[n, o], uv, c)
            r += 2 * len(qd)
    return r


def travees(sol, a, d, w, longueur, place, interdit, al, deux_bandes):
    """Dalles planes de 2,4 à 3,2 m l'une après l'autre, de a dans la direction d. S'arrête au premier obstacle ou là où le sol n'est plus plan."""
    g, x, r = gauche(d), 0., []
    while x < longueur - .5:
        l = min(al.uniform(2.4, 3.2), longueur - x)
        l = longueur - x if longueur - x - l < .7 else l
        coin = lambda u, v: a + d * u + g * v
        f = shapely.Polygon([coin(x + .008, -w / 2), coin(x + l - .008, -w / 2), coin(x + l - .008, w / 2), coin(x + .008, w / 2)])
        if interdit.intersects(f) or len(place.gros_troncs.query(f, predicate="dwithin", distance=.05)):
            break
        U, W = np.meshgrid(np.linspace(x, x + l, 6), np.linspace(-w / 2, w / 2, 6))
        q = a + U.reshape(-1, 1) * d + W.reshape(-1, 1) * g
        z = sol(q)
        if not np.isfinite(z).all() or z.min() < .4:
            break
        k, *_ = np.linalg.lstsq(np.c_[q - a, np.ones(len(q))], z, rcond=None)
        e = z - np.c_[q - a, np.ones(len(q))] @ k
        if np.ptp(e) > .13 or np.hypot(*k[:2]) > .28:
            break
        plan = np.r_[k[:2], k[2] + e.max() + .012, a]
        r.append(([f] if not deux_bandes else [shapely.Polygon([coin(x + .008, v - .30), coin(x + l - .008, v - .30), coin(x + l - .008, v + .30), coin(x + .008, v + .30)]) for v in (-.75, .75)], plan))
        x += l
    return r, x


def allees(b, trous, sol, place, chaussee, batiments, tas):
    """Par chaque ouverture : une allée droite, du bord de la chaussée jusqu'à la maison ou au plus 13 m dans la cour."""
    faits, n = [], {"allees_de_voiture": 0, "allees_pietonnes": 0, "metres": 0., "sur_deux_bandes": 0}
    interdits = shapely.STRtree(np.concatenate([batiments, shapely.buffer(place.limites.geometries, .05)]))
    pres_rue = chaussee.buffer(.12)
    shapely.prepare(pres_rue)
    for _, _, l, mx, my, cx, cy, dist in trous:
        al = tirage(9411, (mx, my))
        if al.random() < .16:                                # quelques entrées restent en terre
            continue
        m, d = np.array([mx, my]), np.array([cx, cy])
        voiture = l > 2.25
        w = min(l - .16, 3.4) if voiture else min(l - .16, 1.3)
        # vers la rue : jusqu'au bord de la chaussée
        k = np.arange(0, 11, .1)
        dehors = shapely.contains_xy(pres_rue, *(m - d * k[:, None]).T)
        if not dehors.any():
            continue
        x0 = k[dehors.argmax()]
        k = np.arange(.2, 13.1, .1)
        c = m + d * k[:, None]
        bandes_ = shapely.linestrings(np.stack([c - gauche(d) * (w / 2 - .1), c + gauche(d) * (w / 2 - .1)], 1))
        mur = np.zeros(len(k), bool)
        mur[place.batiments.query(bandes_, predicate="intersects")[0]] = True
        x1 = k[mur.argmax()] - .1 if mur.any() else float(al.uniform(6, 13) if voiture else al.uniform(3, 8))
        a = m - d * x0
        zone = shapely.LineString([a, m + d * x1]).buffer(w / 2 + .3)
        i = interdits.query(zone, predicate="intersects")
        mien = shapely.union_all(interdits.geometries[i]) if len(i) else shapely.Polygon()
        bande = voiture and w > 2.2 and al.random() < .17
        r, x = travees(sol, a, d, w, x0 + x1, place, mien, al, bande)
        if x < x0 * .8 or not r:
            continue
        ton, alea = np.array(BETON) * al.uniform(.78, 1.18), al.uniform()
        for formes, plan in r:
            c = L_.teinte(np.clip(ton * al.uniform(.94, 1.06), 0, 1), L_.BANCHE, alea)
            for f in formes:
                if pres_rue.intersects(f):                   # le bord de la chaussée est rarement d'équerre
                    x_, y_, X_, Y_ = f.bounds
                    f = f.difference(shapely.clip_by_rect(chaussee, x_ - 1, y_ - 1, X_ + 1, Y_ + 1).buffer(.03))
                dalle(tas, sol, f, c, plan=plan, pas=9.)
                faits.append(f)
        n["allees_de_voiture" if voiture else "allees_pietonnes"] += 1
        n["metres"] += x
        n["sur_deux_bandes"] += bool(bande)
    n["metres"] = round(n["metres"])
    return faits, n


def tours_de_maison(sol, place, maisons, batiments, chaussee, deja, tas):
    """Bande de béton de 45 à 75 cm au pied des murs, plus large d'un côté : la terrasse ou le coin lavage. Rien sur une pente."""
    arbre, limites, allee = shapely.STRtree(batiments), place.limites, shapely.STRtree(deja)
    faits, n = [], {"maisons": len(maisons), "tours_poses": 0, "trop_en_pente": 0, "m2": 0.}
    for f in maisons:
        al = tirage(9412, shapely.get_coordinates(shapely.centroid(f))[0])
        if al.random() < .14:
            continue
        c = shapely.get_coordinates(shapely.segmentize(f.exterior if f.geom_type == "Polygon" else shapely.convex_hull(f).exterior, 1.))
        z = sol(c)
        if not np.isfinite(z).all() or np.percentile(z, 95) - np.percentile(z, 5) > .85 or z.min() < .5:
            n["trop_en_pente"] += 1
            continue
        r = al.uniform(.45, .75)
        zone = f.buffer(r, join_style="mitre", mitre_limit=2.)
        if al.random() < .45:                                # terrasse sans toit : le côté le plus long s'élargit
            q = shapely.get_coordinates(shapely.minimum_rotated_rectangle(f))[:4]
            k = al.integers(4)
            t = q[(k + 1) % 4] - q[k]
            t = t / np.hypot(*t)
            o = gauche(t) if not f.contains(shapely.Point((q[k] + q[(k + 1) % 4]) / 2 + gauche(t) * .5)) else -gauche(t)
            large = al.uniform(1.2, 2.4)
            zone = zone.union(shapely.Polygon([q[k], q[(k + 1) % 4], q[(k + 1) % 4] + o * large, q[k] + o * large]))
        gene = [f.buffer(.02)]
        v = zone.buffer(.1)
        gene += [x.buffer(.02) for x in batiments[arbre.query(v, predicate="intersects")]]
        gene += [x.buffer(.12) for x in limites.geometries[limites.query(v, predicate="intersects")]]
        gene += [x.buffer(.15) for x in place.gros_troncs.geometries[place.gros_troncs.query(v, predicate="intersects")]]
        gene += [x.buffer(.015) for x in allee.geometries[allee.query(v, predicate="intersects")]]
        zone = zone.difference(shapely.union_all(gene))
        if chaussee.intersects(v):
            x0, y0, x1, y1 = v.bounds
            zone = zone.difference(shapely.clip_by_rect(chaussee, x0 - 1, y0 - 1, x1 + 1, y1 + 1).buffer(.3))
        zone = zone.buffer(-.06, join_style="mitre").buffer(.06, join_style="mitre").simplify(.02).difference(shapely.union_all([f, *batiments[arbre.query(v, predicate="intersects")]]))
        if zone.is_empty or zone.area < 2:
            continue
        ton = np.clip(np.array(BETON) * al.uniform(.75, 1.2), 0, 1)
        dalle(tas, sol, zone, L_.teinte(ton, L_.BANCHE, al.uniform()))
        faits.append(zone)
        n["tours_poses"] += 1
        n["m2"] += zone.area
    n["m2"] = round(n["m2"])
    return faits, n


# ---------------------------------------------------------------- lianes et bouts de clôture
def lianes(sol, chaussee, place, vantaux, trous):
    """Lianes et rameaux qui débordent : par paquets de 2 à 5 panneaux, sur une limite sur sept. Jamais au-dessus de la chaussée ni d'une entrée."""
    noms, p, t = T.instances("limites")
    droit = np.isin(noms, list(L_.CLOTURES))
    p, t, noms = p[droit], t[droit], noms[droit]
    cap = np.radians(-t["lacet"].astype("f8"))
    suite = np.r_[True, (np.hypot(*np.diff(p, axis=0).T) > 2.6) | (np.abs(np.diff(t["teinte"])) > 1e-5)]                # une ligne de panneaux, dans l'ordre de la table
    ligne = np.cumsum(suite) - 1
    r = []
    interdit = shapely.STRtree(np.concatenate([shapely.buffer(shapely.points(trous[:, 3:5]), trous[:, 2] / 2 + .9), np.array(vantaux, object)]))
    for k in np.split(np.arange(len(p)), np.flatnonzero(suite)[1:]):
        al = tirage(9413, p[k[0]])
        if len(k) < 3 or al.random() > .30:
            continue
        for _ in range(1 + len(k) // 22):
            a = int(al.integers(0, len(k) - 1))
            fleurie = al.random() < .35
            for i in k[a:a + int(al.integers(2, 6))]:
                if t["large"][i] < .7:
                    continue
                r.append(("liane_fleurie" if fleurie else "liane", *p[i], t["z"][i] / 100. - .02, cap[i] + (np.pi if al.random() < .5 else 0), float(t["large"][i]) * al.uniform(.98, 1.12),
                          float(t["haut"][i]) * al.uniform(.92, 1.15), al.uniform(.05, .95)))
    if not r:
        return []
    q = np.array([x[1:3] for x in r])
    c = shapely.buffer(shapely.points(q), .9)
    mal = shapely.distance(chaussee, shapely.points(q)) < .75
    mal[interdit.query(shapely.points(q), predicate="intersects")[0]] = True
    mal[place.batiments.query(shapely.buffer(shapely.points(q), .5), predicate="intersects")[0]] = True
    mal[place.arbres[3][0].query(shapely.buffer(shapely.points(q), .45), predicate="intersects")[0]] = True
    return [x for x, m in zip(r, mal) if not m]


def bouts_de_cloture(b, sol):
    """Le poteau qui manque au dernier panneau d'une ligne, et sa jambe de force."""
    r, z, plus = [], sol(b[:, :2]), rattrapage(b, sol)
    for k in np.flatnonzero((b[:, 4] == 1) & (b[:, 7] == 0)):
        nom = list(L_.CLOTURES)[int(b[k, 8])]
        souple = nom.startswith("grillage") or nom == "voile"
        r.append(("poteau_tendeur" if souple else "poteau_carre", *b[k, :2], z[k] - .03, float(np.arctan2(b[k, 3], b[k, 2])), 1., b[k, 5] + plus[k], b[k, 9]))
    return r


# ---------------------------------------------------------------- voitures garées dans une cour
def rendre_les_voitures():
    """Un passage précédent a relevé des voitures de quelques centimètres : elles retrouvent d'abord le sol, pour ne pas monter deux fois."""
    f = V.DONNEES_UE / "instances_mobilier.bin"
    m, t = V.lire_instances(f)
    if SORTIE.exists() and "voitures" in (d := np.load(SORTIE)):
        for v in d["voitures"]:
            t[(t["x"] == v["x"]) & (t["y"] == v["y"]) & (t["modele"] == v["modele"]) & (np.abs(t["z"] - v["z"]) < 25)] = v
        V.ecrire_lignes("mobilier", m, t)


def roues(m, t, choix):
    """Les quatre appuis de chaque voiture garée retenue : (n, 4, 2)."""
    nom = np.array([x[0].split("SM_")[-1] for x in m])[t["modele"]]
    c, u, _ = V.boites(t[choix], nom[choix])
    c = c + V.COIN
    L, W = (np.array([V.VEHICULES[n][i] for n in nom[choix]]) for i in (0, 3))
    return c, np.stack([c + u * (a * .30 * L)[:, None] + gauche(u) * (b * .40 * W)[:, None] for a in (1, -1) for b in (1, -1)], 1)


def garees(m, t):
    return np.flatnonzero(np.isin(np.array([x[0].split("SM_")[-1] for x in m])[t["modele"]], list(V.VEHICULES)))


def roues_enfoncees(sol, dessus):
    """Roues à plus de 1 cm sous le dessus d'une dalle, relues dans le fichier écrit."""
    m, t = V.lire_instances(V.DONNEES_UE / "instances_mobilier.bin")
    k = garees(m, t)
    c, q = roues(m, t, k)
    zs, zd = (g(q.reshape(-1, 2)).reshape(-1, 4) for g in (sol, dessus))
    z = t["z"][k, None] / 100. + (q[..., 0] - c[:, :1]) * t["vers_est"][k, None] - (q[..., 1] - c[:, 1:]) * t["vers_sud"][k, None]
    return int(((zd - zs > .003) & (zd - z > .01)).sum())


def relever_les_voitures(sol):
    """Les roues d'une voiture garée se posent sur la dalle, pas dedans. Sa place et son cap ne changent pas."""
    f = V.DONNEES_UE / "instances_mobilier.bin"
    m, t = V.lire_instances(f)
    k = garees(m, t)
    dessus = importlib.import_module("94b_jardin_poser").Dessus(sol, S.CARRE_BOITE, "abords")
    c, r = roues(m, t, k)
    zs, zd = (g(r.reshape(-1, 2)).reshape(-1, 4) for g in (sol, dessus))
    zd = np.where(np.isfinite(zd), np.maximum(zd, zs), zs)       # une roue peut être sur la dalle et l'autre à côté
    sur = np.isfinite(zs).all(1) & ((zd - zs).max(1) > .003)
    avant = t[k[sur]].copy()
    for i, q, a, b, o in zip(k[sur], r[sur], zs[sur], zd[sur], c[sur]):
        A = np.c_[q - o, np.ones(4)]
        d = np.linalg.lstsq(A, b, rcond=None)[0] - np.linalg.lstsq(A, a, rcond=None)[0]
        t["z"][i] += 100 * d[2]
        t["vers_est"][i] += d[0]
        t["vers_sud"][i] -= d[1]
        plan = t["z"][i] / 100. + A[:, 0] * t["vers_est"][i] - A[:, 1] * t["vers_sud"][i]
        t["z"][i] += 100 * max(np.where(b - a > .003, b - plan, 0).max() - .005, 0)     # aucune roue sous la dalle
    V.ecrire_lignes("mobilier", m, t)
    e = t["z"][k[sur]] - avant["z"]
    return avant, {"voitures_relevees": int(sur.sum()), "relevees_de_cm": [round(float(v), 1) for v in np.percentile(e, (0, 50, 100))] if sur.any() else []}


# ---------------------------------------------------------------- tout
def poser():
    rendre_les_voitures()
    sol, tas = Sol(), R.Tas("abords")
    b = np.load(PRODUITS / "unreal" / "limites.npz")["bouts"]
    limites = L_.lire_traces()
    batiments = np.concatenate([gpd.read_file(PRODUITS / f"{f}.gpkg", columns=[]).geometry.values for f in ("batiments", "batiments_osm")])
    batiments = shapely.buffer(shapely.make_valid(shapely.force_2d(batiments)), 0)
    batiments = batiments[~shapely.is_empty(batiments)]
    chaussee = shapely.from_wkb((S.SORTIE / "chaussee.wkb").read_bytes())
    place = Place(batiments, limites)
    b = jambages(b, limites, batiments)
    trous = ouvertures(b, chaussee, limites)
    print(len(trous), "ouvertures sur rue", flush=True)
    objets, vantaux, bilan = portails(b, trous, sol, place, tas)
    bilan = {"ouvertures_sur_rue": len(trous), **bilan}
    print(bilan, flush=True)
    voies, n = allees(b, trous, sol, place, chaussee, batiments, tas)
    bilan |= n
    print(n, flush=True)
    m = gpd.read_file(PRODUITS / "batiments.gpkg", columns=["surface_m2", "hauteur"])
    hors = shapely.union_all([*S.quartiers().values()])
    k = (m.surface_m2 > MAISON[0]) & (m.surface_m2 < MAISON[1]) & (m.hauteur > MAISON[2]) & (m.hauteur < MAISON[3]) & ~shapely.contains(hors, shapely.point_on_surface(m.geometry.values))
    maisons = shapely.buffer(shapely.force_2d(m.geometry.values[k]), 0)
    maisons = np.array([x for f in maisons for x in shapely.get_parts(f) if x.area > 30], object)
    maisons = maisons[shapely.contains(S.CARRE_BOITE.buffer(-12), maisons)]
    tours, n = tours_de_maison(sol, place, maisons, batiments, chaussee, np.array(voies, object), tas)
    bilan |= n
    print(n, flush=True)
    objets += bouts_de_cloture(b, sol)
    feuilles = lianes(sol, chaussee, place, vantaux, trous)
    bilan |= {"poteaux_de_bout": int(sum(x[0].startswith("poteau") for x in objets)), "panneaux_couverts_de_lianes": len(feuilles)}
    noms = sorted({x[0] for x in objets + feuilles})
    P.ecrire_instances("abords", [((f"Arbres/SM_{x}", 1400.) if x.startswith("liane") else (f"clotures/SM_{x}", 700.)) for x in noms], table(objets + feuilles, noms))
    bilan["triangles_abords"] = tas.ecrire()
    avant, n = relever_les_voitures(sol)
    bilan |= n
    np.savez(SORTIE, voitures=avant, vantaux=L_.emballer(vantaux), allees=L_.emballer(voies), tours=L_.emballer(tours), trous=trous)
    bilan["controle"] = controler(sol, batiments, chaussee, limites, place)
    (RAPPORTS / "abords.json").write_text(json.dumps(bilan, indent=1, ensure_ascii=False), encoding="utf-8")
    print(json.dumps(bilan, ensure_ascii=False))


def lire():
    """Contours posés : vantaux, allées, tours de maison."""
    d = np.load(SORTIE)
    return {k: L_.deballer(d[k]) for k in ("vantaux", "allees", "tours")}


def controler(sol, batiments, chaussee, limites, place):
    """Relu dans les fichiers écrits."""
    from maillage import lire_glb
    q, r = lire(), {}
    arbres = {"batiment": shapely.STRtree(batiments), "tronc": place.gros_troncs}
    r["vantaux_contre_une_voiture_garee"] = int(len(shapely.STRtree(place.voitures).query(q["vantaux"], predicate="intersects")[0]))
    for k, f in q.items():
        r[k] = {"nombre": len(f), "m2": round(float(shapely.area(f).sum()))}
        for nom, a in arbres.items():
            i, j = a.query(f, predicate="intersects")
            r[k][f"dans_un_{nom}"] = int((shapely.area(shapely.intersection(f[i], a.geometries[j])) > .002).sum()) if len(i) else 0
        r[k]["sur_la_chaussee_m2"] = round(float(shapely.area(shapely.intersection(f, chaussee)).sum()), 2)
    r["entrees_barrees_par_un_vantail"] = int(len(set(shapely.STRtree(q["vantaux"]).query(couloirs(np.load(SORTIE)["trous"]), predicate="intersects")[0])))
    dessus = importlib.import_module("94b_jardin_poser").Dessus(sol, S.CARRE_BOITE, "abords")
    for k in ("allees", "tours"):                             # le bord d'une dalle descend de 16 cm : plus haut, il laisserait un jour
        c = shapely.get_coordinates(shapely.segmentize(shapely.boundary(shapely.buffer(q[k][~shapely.is_empty(q[k])], -.03)), .5))
        e = dessus(c) - sol(c)
        e = e[e < .6]                                          # plus haut, c'est le chapeau d'un pilier voisin
        r[k]["bord_au_dessus_du_sol_cm"] = [round(100 * float(v), 1) for v in np.nanpercentile(e, (1, 50, 99, 100))]
        r[k]["bords_qui_flottent"] = f"{int((e > .16).sum())} points sur {len(e)}"
    r["roues_enfoncees_dans_une_dalle"] = roues_enfoncees(sol, dessus)
    nom, p, t = T.instances("abords")
    k = ~np.char.startswith(nom, "liane")
    e = 100 * (t["z"][k] / 100. - sol(p[k]))
    r["pied_moins_sol_cm"] = {str(n): [round(float(v), 1) for v in np.percentile(e[nom[k] == n], (0, 50, 100))] for n in np.unique(nom[k])}
    haut, sous = [], 0
    for x in json.loads((PRODUITS / "gltf" / "habillage_abords.json").read_text(encoding="utf-8"))["tuiles"]:
        a = lire_glb(PRODUITS / "gltf" / x["fichier"]) + np.array([x["est"], x["nord"], 0.])
        n = np.cross(a[:, 1] - a[:, 0], a[:, 2] - a[:, 0])
        a = a[(n[:, 2] > .9 * np.linalg.norm(n, axis=1)) & (np.linalg.norm(n, axis=1) > .08)]
        c = a.mean(1)
        haut.append(c[:, 2] - sol(c[:, :2]))
    haut = np.concatenate(haut)
    haut = haut[haut < .6]                                    # les chapeaux de pilier n'en sont pas
    r["dalle_moins_sol_cm"] = [round(100 * float(v), 1) for v in np.nanpercentile(haut, (0, 1, 50, 99, 100))]
    r["dalles_percees_par_le_sol"] = int((haut < 0).sum())
    return r


if __name__ == "__main__":
    for f in sys.argv[1:] or ("modeles", "poser"):
        globals()[f]()
