"""Pose le petit mobilier des rues fabriqué par 92_rue.py : trottoirs, devantures, bord des routes. Tout est déduit, rien n'est un relevé.

Fréquences : comptées sur soixante vues de rue libres de 2019 (dimanche en fin d'après-midi, 3,1 km de grandes rues) et dix-sept de 2025 ; voir COMPTE et
docs/habillage.md. Une terrasse ou un portant ne se pose que devant une activité d'OpenStreetMap qui s'y prête (89_enseignes.py).
Règles de pose, vérifiées objet par objet : hors de la chaussée et du passage des voitures ; bande libre d'au moins 1,3 m autour des lignes de marche ;
passages piétons dégagés ; rien devant une porte (1,5 m), une entrée de garage (4 m) ni l'ouverture d'une clôture (1,5 m) ; hors des murs, clôtures, feuillages, arbres, mobilier et voitures déjà posés.
Le sol de vie_trottoirs.bin ne bouge pas : seul l'écart permis de part et d'autre d'une ligne se resserre à côté d'un nouvel objet (`resserrer`).
Sorties : Donnees/instances_rue.bin, Donnees/instances_rue_osm.bin (ce que place une activité d'OpenStreetMap, à part comme le demande docs/sources.md), les deux marges de Donnees/vie_trottoirs.bin, docs/rapports/rue.json
Usage : python scripts/92b_poser_rue.py [controler]          après 91_trottoirs.py et 89_enseignes.py
"""
import importlib
import json
import re
import struct
import sys
import time
from collections import Counter, defaultdict

import geopandas as gpd
import numpy as np
import shapely
from scipy import ndimage as ndi
from scipy.spatial import cKDTree

from commun import CARRE, CARRE_X0, CARRE_Y0, ORIGINE, PRODUITS, RAPPORTS
from maillage import Sol

T, F, P76, LIMITES = (importlib.import_module(n) for n in ("91_trottoirs", "87_volumes", "76_planter", "78b_limites"))
S, V, R = T.S, T.V, F.R
MOBILIER = PRODUITS / "modeles" / "rue_mobilier" / "rue_mobilier.json"
FICHES = {o["nom"]: o for o in json.loads(MOBILIER.read_text(encoding="utf-8"))["objets"]}
BAS = {n: (max(o["bas_m"], .05), o["bas_m"] + o["dimensions_m"][1]) for n, o in FICHES.items()}          # bas et haut de chaque modèle
CASES = {g: len(c) for g, c in json.loads(MOBILIER.read_text(encoding="utf-8"))["cases"].items()}
LIBRE = .65                             # m de part et d'autre d'une ligne de marche : 1,3 m où l'on passe toujours
GRANDES = ("PRIMAIRE", "SECONDAIRE", "TERTIAIRE")
MANGER = {"RESTAURANT", "SNACK", "CAFÉ", "BAR", "BRASSERIE", "BOULANGERIE", "PÂTISSERIE", "CONFISERIE"}
HABITS = {"VÊTEMENTS", "TISSUS", "CADEAUX", "BAZAR", "SPORTS"}
VIVRES = {"ALIMENTATION", "PRIMEUR", "SUPERMARCHÉ"}
PLANTES = MANGER | {"HÔTEL", "BANQUE", "PENSION", "FLEURS", "COIFFURE", "BEAUTÉ", "MÉDECIN", "PHARMACIE", "GALERIE D'ART", "BIJOUTERIE"}
# Vus sur les 3,1 km de 2019, un dimanche : un minimum pour les boutiques et les deux-roues, que l'on pose plus nombreux
COMPTE = {"panneaux d'affichage sur pied": 10, "grandes affiches sur un mur ou un toit": 4, "banderoles": 9, "oriflammes": 2, "deux-roues garés": 20, "groupes de bacs à ordures": 3, "bornes d'incendie": 2, "bacs plantés": 2,
          "transformateurs sur poteau": 1, "étals": 1}
# Emprise au sol quand elle est plus petite que celle du corps : demi-longueur, demi-largeur (m) ; et corps, pour les murs, troncs et poteaux seulement
PIEDS = {"parasol": (.29, .29), "pot_palme": (.26, .26), "signal_rond": (.14, .14), "signal_carre": (.14, .14), "signal_cedez": (.14, .14)}
DEBOUT = {"panneau_moyen", "panneau_grand", "signal_rond", "signal_carre", "signal_cedez", "potelet", "coffret", "borne_incendie", "parasol"}          # reste d'aplomb sur une pente
FINS = {"potelet", "borne_incendie", "signal_rond", "signal_carre", "signal_cedez", "coffret", "bac_roulant"}
PASSAGE, PASSAGE_FIN = 1.2, .9          # m libres entre un objet et la chaussée, ou entre lui et le mur : on passe toujours d'un côté, même là où aucune ligne de marche ne va
# Arbres dont les branches descendent sous 2,1 m : rayon, à l'échelle 1, où elles cacheraient un objet
BASSES = {"manguier_a": 3., "manguier_b": 2.5, "manguier_c": 4.3, "badamier_a": 2.6, "bananier_a": 1.6, "bananier_b": 1.7}
RECLAME = ("panneau_grand", "panneau_moyen", "panneau_mur", "banderole", "oriflamme")
ACCROCHES = {"panneau_mur", "banderole", "oriflamme", "transformateur"}                 # ne touchent pas le sol


def instances(nom):
    """Comme 91_trottoirs.instances, mais en double précision : à 8 059 000 m, un nombre de 32 bits arrondit le nord au demi-mètre."""
    noms, _, t = T.instances(nom)
    t = t.astype([(c, "<f8" if c in "xy" else t.dtype[c]) for c in t.dtype.names])
    return noms, np.c_[t["x"] / 100. + ORIGINE[0], ORIGINE[1] - t["y"] / 100.], t


def direction(a):
    return np.stack([np.cos(a), np.sin(a)], -1)


def rectangle(p, cap, x0, x1, z0, z1):
    """Emprise d'un modèle : x devant, z à droite."""
    d, c = direction(cap), direction(cap - np.pi / 2)
    return shapely.polygons(np.stack([p + d * x + c * z for x, z in ((x0, z0), (x1, z0), (x1, z1), (x0, z1))]))


def facades(contour):
    """Murs à moins de 30 m d'une chaussée : repère, ouvertures. Les mêmes que ue/bati.py dessine."""
    g, r = PRODUITS / "gltf", []
    for t in json.loads((g / "batiments.json").read_text(encoding="utf-8"))["tuiles"]:
        x = F.lire(g / t["fichier"])
        for m in F.murs(x["Mur"], np.array([t["est"], t["nord"], 0.])):
            if m["L"] > 1.2 and shapely.dwithin(contour, shapely.Point(m["a"] + m["t"] * m["L"] / 2), 30.):
                m["trous"] = F.travees(m)
                r.append(m)
    return r


def devant_les_portes(murs, marge):
    """Sol à laisser libre : 1,5 m devant une porte, y compris celle d'une vitrine, ou un rideau de boutique, 4 m devant une entrée de garage."""
    r = []
    for m in murs:
        for i, e, nature, g, l, bas, h in m["trous"]:
            if nature == 4:                                          # une porte par vitrine, là où ue/bati.py la dessine
                k = max(1, round(l / 1.5))
                g, l = g + int(F.hasard(i * 2.3 + 37.3, e * 2.3 + 37.3, m["teinte"]) * round(l / 1.5)) * l / k, l / k
            if nature in (2, 4, 5):
                fond = 1.5 if nature in (2, 4) or m["genre"] == 1 else 4.
                a, b = m["a"] + m["t"] * (g - marge), m["a"] + m["t"] * (g + l + marge)
                r.append([a, b, b + m["n"] * fond, a + m["n"] * fond])
    return shapely.polygons(np.array(r))


class Place:
    """Tout ce qu'un objet ne doit pas toucher, et ce qui est déjà posé."""

    def __init__(self, contour):
        self.contour = contour
        shapely.prepare(contour)
        self.refus = Counter()
        formes, genre = [], []

        def garder(nom, l):
            l = np.asarray(l, object)
            formes.append(l)
            genre.append(np.full(len(l), nom))
        garder("batiment", gpd.read_file(PRODUITS / "batiments.gpkg").geometry.values)
        garder("voiture", T.passage_des_voitures())
        aretes = lire_trottoirs()
        self.lignes = np.concatenate([a["p"] for a in aretes])
        q = []
        for a in aretes:
            p, g = a["p"], V.a_gauche(V.tangentes(a["p"]))
            b = shapely.LineString(p).buffer(LIBRE, cap_style="round") if len(p) > 1 else shapely.Point(p[0]).buffer(LIBRE)
            q.append(b)
        garder("marche", q)
        garder("marche", shapely.buffer(shapely.points(lire_haltes()), .45))
        z = np.load(S.SORTIE / "passages.npy")
        n = np.c_[-z[:, 3], z[:, 2]]
        t = z[:, 2:4]
        for s, b in ((1, 4), (-1, 5)):                 # le passage et 2,5 m de trottoir à chaque bout
            a = z[:, :2] + s * n * (z[:, b, None] - .5)
            c = a + s * n * 3.
            l = t * (z[:, 6, None] / 2 + .3)
            garder("passage", shapely.polygons(np.stack([a - l, a + l, c + l, c - l], 1)))
        for f in ("mobilier", "osm"):
            nom, p, t = instances(f)
            auto = np.isin(nom, list(V.VEHICULES))
            if auto.any():
                garder("garee", shapely.buffer(shapely.transform(V.boites(t[auto], nom[auto])[2], lambda c: c + V.COIN), .22))
            gros = np.char.startswith(nom, "conteneur") | np.isin(nom, ["grue_quai", "ferry"])
            garder("mobilier", shapely.buffer(shapely.points(p[gros]), 4.))
            garder("mobilier", shapely.buffer(shapely.points(p[nom == "abribus"]), 2.3))
            garder("mobilier", shapely.buffer(shapely.points(p[nom == "barriere_croix"]), 1.0))
            garder("mobilier", shapely.buffer(shapely.points(p[nom == "banc"]), 1.2))
            garder("mobilier", shapely.buffer(shapely.points(p[~auto & ~gros & ~np.isin(nom, ["abribus", "barriere_croix", "banc"])]), .28))
        garder("mobilier", shapely.buffer(shapely.points(np.load(S.SORTIE / "avaloirs.npy")), .8))              # dalles de 95_chaussee.py
        loin = ndi.distance_transform_edt(np.asarray(S.lire("routes")) < 2) * S.PAS
        for f in ("arbres", "limites"):
            nom, p, t = instances(f)
            k = ((p > (CARRE_X0 + 2, CARRE_Y0 + 2)) & (p < (CARRE_X0 + CARRE - 2, CARRE_Y0 + CARRE - 2))).all(1)
            k[k] &= loin[T.case(p[k])] < 32
            nom, p, t = nom[k], p[k], t[k]
            if f == "arbres":
                r = np.where(np.char.startswith(nom, "fourre"), .75, np.where(np.char.startswith(nom, "haie"), .6, .45))
                garder("arbre", shapely.buffer(shapely.points(p), r))
                k = np.isin(nom, list(BASSES))
                garder("branches", shapely.buffer(shapely.points(p[k]), np.array([BASSES[n] for n in nom[k]]) * t["large"][k]))
            else:
                a = np.radians(-t["lacet"].astype("f8"))
                droit = np.isin(nom, list(LIMITES.CLOTURES))
                u, w = direction(a) * (1.03 * t["large"])[:, None], direction(a + np.pi / 2) * .05
                garder("cloture", shapely.polygons(np.stack([p + u + w, p - u + w, p - u - w, p + u - w], 1)[droit]))
                garder("haie", shapely.buffer(shapely.points(p[~droit]), .55))
                self.clotures = nom[droit], p[droit], t[droit]
        g = S.couche("constructions_lineaires")
        garder("cloture", g.geometry[g.sous_categorie.isin(["MUR", "CLOTURE", "HAIE", "MUR_SOUTENEMENT"])].buffer(.10).values)
        self.murs = facades(contour)
        garder("porte", devant_les_portes(self.murs, .25))
        self.formes, self.genre = np.concatenate(formes), np.concatenate(genre)
        ok = ~shapely.is_empty(self.formes)
        self.formes, self.genre = self.formes[ok], self.genre[ok]
        self.arbre = shapely.STRtree(self.formes)
        self.compte = dict(Counter(self.genre.tolist()))
        self.poses, self.carreaux, self.osm = [], defaultdict(list), False
        self.feuillage = np.asarray(S.lire("arbres")) > 0
        self.loin = loin

    def gene(self, forme, marge=.03, sauf=(), seulement=None, chaussee=True):
        """Ce que touche la forme, ou None."""
        if chaussee and self.contour.intersects(forme):
            return "chaussee"
        k = self.arbre.query(forme, predicate="dwithin", distance=marge)
        for g in self.genre[k]:
            if g not in sauf and (seulement is None or g in seulement):
                return str(g)
        x, y = forme.centroid.x, forme.centroid.y
        for i in range(int(x // 6) - 1, int(x // 6) + 2):
            for j in range(int(y // 6) - 1, int(y // 6) + 2):
                for f, _ in self.carreaux.get((i, j), ()):
                    if f.dwithin(forme, max(marge, .05)):
                        return "pose"
        return None

    def cote(self, forme, nom):
        """Vrai au bord de la chaussée, faux ailleurs ; None si l'objet boucherait le trottoir, seul ou avec ceux d'en face."""
        m = PASSAGE_FIN if nom in FINS else PASSAGE
        bord = bool(self.contour.dwithin(forme, m))
        if bord and np.isin(self.genre[self.arbre.query(forme, predicate="dwithin", distance=m)], ["batiment", "cloture", "haie"]).any():
            return None
        if not bord and self.contour.dwithin(forme, 2.6) and (self.genre[self.arbre.query(forme, predicate="dwithin", distance=PASSAGE_FIN)] == "mobilier").any():
            return None
        x, y = forme.centroid.x, forme.centroid.y
        for i in range(int(x // 6) - 1, int(x // 6) + 2):
            for j in range(int(y // 6) - 1, int(y // 6) + 2):
                if any(b != bord and f.dwithin(forme, m) for f, b in self.carreaux.get((i, j), ())):
                    return None
        return bord

    def essayer(self, objets, marge=.03, sauf=(), chaussee=True):
        """Pose tous les objets du groupe, ou aucun. Un objet : (modèle, position, cap, réglages)."""
        formes = []
        for nom, p, cap, k in objets:
            f, e = FICHES[nom], k.get("large", 1.)
            x0, x1, z0, z1 = np.array(f["emprise_m"]) * e
            corps = rectangle(p, cap, x0, x1, z0, z1)
            if nom == "panneau_grand":
                pied = [rectangle(p + direction(cap - np.pi / 2) * s * 1.22, cap, -.40, .38, -.32, .32) for s in (-1, 1)]
            elif nom in PIEDS:
                a, b = PIEDS[nom]
                pied = [rectangle(p, cap, -a * e, a * e, -b * e, b * e)]
            else:
                pied = [corps]
            g = next((g for q in pied if (g := self.gene(q, marge, sauf, chaussee=chaussee))), None)
            if not g and (nom in PIEDS or nom == "panneau_grand"):
                g = self.gene(corps, .02, sauf, ("batiment", "arbre", "mobilier", "cloture") if nom == "panneau_grand" else ("batiment",) if nom != "parasol" else ("batiment", "arbre", "mobilier"), False)
            bord = False
            if not g and nom not in ACCROCHES:
                bord = self.cote(shapely.union_all(pied), nom)
                g = "boucherait le trottoir" if bord is None else None
            if g:
                self.refus[nom, g] += 1
                return False
            formes.append((nom, pied, corps, bord))
        for (nom, p, cap, k), (_, pied, corps, bord) in zip(objets, formes):
            self.poses.append({"osm": self.osm, "nom": nom, "p": np.asarray(p, "f8"), "cap": float(cap), "large": k.get("large", 1.), "haut": k.get("haut", k.get("large", 1.)), "teinte": float(k.get("teinte", .5)), "z": k.get("z"), "pied": pied, "corps": corps})
            for q in pied if nom in PIEDS else [corps]:
                c = q.centroid
                self.carreaux[int(c.x // 6), int(c.y // 6)].append((q, bord))
        return True

    def nombre(self, *noms):
        return sum(p["nom"] in noms for p in self.poses)


def lire_trottoirs():
    d = T.SORTIE.read_bytes()
    n = struct.unpack_from("<4s6I", d)[2:]
    a = np.frombuffer(d, [(c, "<u4") for c in "pnabg"] + [("l", "<f4"), ("f", "<f4")], n[0], 28)
    pts = np.frombuffer(d, "<f4", n[1] * 5, 28 + a.nbytes).reshape(-1, 5).astype("f8")
    est = np.c_[pts[:, 0] + ORIGINE[0], ORIGINE[1] - pts[:, 1]]
    return [{"p": est[x["p"]:x["p"] + x["n"]], "d": int(x["p"]), "genre": int(x["g"]), "foule": float(x["f"])} for x in a]


def lire_haltes():
    d = T.SORTIE.read_bytes()
    n = struct.unpack_from("<4s6I", d)[2:]
    h = np.frombuffer(d, "<f4", n[4] * 6, len(d) - n[4] * 24).reshape(-1, 6).astype("f8")
    return np.c_[h[:, 0] + ORIGINE[0], ORIGINE[1] - h[:, 1]]


def bords(contour, axes, q):
    """Points tous les mètres au bord des chaussées : position, normale vers le trottoir, sens de la marche des voitures les plus proches, classe, centre-ville."""
    P, N, D, dedans = [], [], [], []
    for piece in shapely.get_parts(contour):
        for k, a in enumerate((piece.exterior, *piece.interiors)):
            if a.length < 12:
                continue
            aire = shapely.Polygon(a).area
            ilot = k > 0 and (aire < 900 or 2 * aire / a.length < 7)          # un pâté de maisons entouré de rues est aussi un trou de la chaussée
            p = V.reechantillonner(shapely.get_coordinates(a), 1.)[0][:-1]
            t = np.roll(p, -2, 0) - np.roll(p, 2, 0)
            t /= np.maximum(np.hypot(*t.T), 1e-6)[:, None]
            n = ndi.gaussian_filter1d(np.c_[-t[:, 1], t[:, 0]], 1.2, axis=0, mode="wrap")
            n /= np.maximum(np.hypot(*n.T), .3)[:, None]
            m = np.arange(0, len(p), max(len(p) // 9, 1))
            if shapely.contains_xy(contour, *(p[m] + n[m] * .3).T).mean() > .5:
                n = -n
            P.append(p); N.append(n)
            # On roule à droite : le trottoir est à droite des voitures, un terre-plein à leur gauche
            D.append(np.c_[-n[:, 1], n[:, 0]] * (-1 if ilot else 1)); dedans.append(np.full(len(p), ilot))
    P, N, D, dedans = map(np.concatenate, (P, N, D, dedans))
    e, k = cKDTree(axes["p"]).query(P)
    centre = shapely.contains_xy(q["centre"], *P.T) | shapely.contains_xy(q["marche"], *P.T)
    ok = ((P > (CARRE_X0 + 8, CARRE_Y0 + 8)) & (P < (CARRE_X0 + CARRE - 8, CARRE_Y0 + CARRE - 8))).all(1)
    return {"p": P[ok], "n": N[ok], "sens": D[ok], "ilot": dedans[ok], "classe": np.where(e < 14, axes["classe"][k], "")[ok], "centre": centre[ok], "industrie": shapely.contains_xy(q["industrie"], *P[ok].T)}


def espacer(rng, candidats, pos, ecart, nombre, poser):
    """Pose au plus `nombre` groupes, à `ecart` m au moins les uns des autres, dans un ordre tiré au hasard."""
    faits, cases = [], defaultdict(list)
    for i in candidats:
        x = pos[i]
        c = (int(x[0] // ecart), int(x[1] // ecart))
        if any(np.hypot(*(x - y)) < ecart for a in (-1, 0, 1) for b in (-1, 0, 1) for y in cases[c[0] + a, c[1] + b]):
            continue
        if poser(i):
            faits.append(x)
            cases[c].append(x)
            if len(faits) >= nombre:
                break
    return faits


def teinte_de(genre, rang, rng):
    """Teinte d'instance qui choisit la case `rang` de la planche, le reste laissé au hasard : la même teinte choisit la couleur du cadre."""
    n = CASES[genre]
    return (rang % n + rng.uniform(.05, .95)) / n


def plein(m, u, demi, haut):
    """Mur sans ouverture derrière l'objet : on ne range ni coffret, ni bac, ni cagettes devant une vitrine."""
    pied = max(m["pied"].max(), m["bas"])
    return not any(g < u + demi and g + l > u - demi and bas < pied + haut for *_, g, l, bas, h in m["trous"])


class Suite:
    """Visuels à tour de rôle, mélangés : deux voisins ne montrent pas la même image."""

    def __init__(self, genre, rng, nombre=None):
        self.genre, self.rng, self.pile, self.nombre = genre, rng, [], nombre or CASES[genre]

    def __call__(self):
        if not self.pile:
            self.pile = list(self.rng.permutation(self.nombre))
        return teinte_de(self.genre, self.pile.pop(), self.rng)


def affichage(L, b, rng, pomare):
    affiche, toile, drapeau = Suite("affiche", rng), Suite("banderole", rng), Suite("oriflamme", rng)
    grande = np.isin(b["classe"], GRANDES)
    passages = cKDTree(np.load(S.SORTIE / "passages.npy")[:, :2])
    pres = passages.query(b["p"])[0]
    note = np.where(pres < 45, 0, 1.) + rng.random(len(pres)) + .8 * (b["classe"] == "TERTIAIRE") + .3 * b["centre"]
    ordre = np.argsort(np.where(grande, note, 9.))[:int(grande.sum())]

    def dans_les_feuilles(p, r=1.):
        q = p + r * np.array([(0, 0), (1, 0), (-1, 0), (0, 1), (0, -1)])
        return L.feuillage[T.case(q)].sum() > 1

    def panneau(nom, ecarts, tourner):
        def poser(i):
            p, n, d = b["p"][i], b["n"][i], b["sens"][i]
            for e in ecarts:
                x = p + n * e
                if dans_les_feuilles(x, 1.2) or dans_les_feuilles(x - d * 5, 1.5):
                    continue
                for a in tourner:                      # face aux voitures qui arrivent, un peu tourné vers la rue
                    vers = -d * np.cos(a) - n * np.sin(a)
                    if L.essayer([(nom, x, np.arctan2(*vers[::-1]) + rng.normal(0, .03), {"teinte": affiche()})], .15):
                        return True
            return False
        return poser
    espacer(rng, ordre, b["p"], 220., 30, panneau("panneau_grand", (3.0, 3.8, 4.8, 6., 7.5), (.35, .6, .9, 1.3)))
    espacer(rng, ordre, b["p"], 95., 150, panneau("panneau_moyen", (1.65, 2.1, 2.8, 3.6, 4.6, 5.8), (.35, .15, .6, 1.0, 1.45)))
    # À plat sur un mur nu qui donne sur une grande rue
    bord = b["p"][grande]
    route = cKDTree(bord)
    signes = cKDTree([(e["est"], e["nord"]) for e in json.loads((PRODUITS / "enseignes_osm.json").read_text(encoding="utf-8"))])
    murs = []
    for m in L.murs:
        if m["L"] < 2.9 or m["genre"] == 0 or m["style"]:          # trop court, une maison, ou une façade à balcons (« style » vient de travees)
            continue
        c = m["a"] + m["t"] * m["L"] / 2
        e, k = route.query(c)
        v = bord[k] - c
        if 2.5 < e < 26 and v @ m["n"] / e > .45:
            murs.append((e - 6 * (m["genre"] == 2) + rng.uniform(0, 12), len(murs), m))
    murs.sort(key=lambda x: x[:2])

    def sur_mur(i):
        m = murs[i][2]
        bas, haut = max(m["pied"].max(), m["bas"]) + 1.7, m["rive"] - .35
        for s in (1., .85, .72, .6, .5):
            l, h = 4.2 * s, 3.05 * s
            for v in (bas + .5, bas) if s > .8 else (bas + .4, bas, bas + 1.2):
                if v + h > haut or l > m["L"] - .5:
                    continue
                for u in np.arange(.25, m["L"] - l - .2, .4):
                    if F.sommet(m, u, u + l) < v + h + .35:
                        continue
                    if any(g < u + l + .25 and g + w > u - .25 and y < v + h + .2 and y + k > v - .2 for *_, g, w, y, k in m["trous"]):
                        continue
                    p = m["a"] + m["t"] * (u + l / 2)
                    if signes.query(p)[0] < 4.5 or L.arbre.query(rectangle(p + m["n"] * .1, np.arctan2(*m["n"][::-1]), 0, 2.2, -l / 2, l / 2), predicate="intersects").size and \
                            any(g in ("arbre", "batiment", "mobilier") for g in L.genre[L.arbre.query(rectangle(p + m["n"] * .1, np.arctan2(*m["n"][::-1]), 0, 1.4, -l / 2, l / 2), predicate="intersects")]):
                        continue
                    return L.essayer([("panneau_mur", p + m["n"] * .012, np.arctan2(*m["n"][::-1]), {"large": s, "z": m["z0"] + v, "teinte": affiche()})], 0, L.compte, False)
        return False
    espacer(rng, range(len(murs)), np.array([x[2]["a"] for x in murs]).reshape(-1, 2), 90., 70, sur_mur)
    # Banderoles sur les clôtures du bord des rues
    nom, p, t = L.clotures
    e, k = cKDTree(b["p"]).query(p)
    bonne = (e < 8) & (t["haut"] >= 1.15) & grande[k]
    arbre = cKDTree(p)
    a = np.radians(-t["lacet"].astype("f8"))

    def sur_cloture(i):
        u = direction(a[i])
        voisins = [arbre.query(p[i] + s * u * 2.)[1] for s in (-1, 1)]
        for j in voisins:
            if j == i or np.hypot(*(p[j] - p[i])) > 2.4 or abs(np.sin(a[j] - a[i])) > .035 or abs((p[j] - p[i]) @ V.a_gauche(u)) > .05 or abs(t["haut"][j] - t["haut"][i]) > .15 or abs(t["z"][j] - t["z"][i]) > 14:
                return False
        n = V.a_gauche(u)
        n = n if (b["p"][k[i]] - p[i]) @ n > 0 else -n
        z = max(t["z"][q] / 100. + t["haut"][q] * 1.02 for q in (i, *voisins)) - 1.19 - rng.uniform(0, .10)
        cap = np.arctan2(*n[::-1])
        if L.gene(rectangle(p[i] + n * .05, cap, .02, .15, -2.4, 2.4), .02, ("cloture", "haie", "marche", "porte")):
            return False
        return L.essayer([("banderole", p[i] + n * .055, cap, {"z": z, "teinte": toile()})], 0, L.compte, False)
    k_ = np.flatnonzero(bonne)
    note = np.where(passages.query(p[k_])[0] < 60, 0, 1) + 1.3 * rng.random(len(k_))
    espacer(rng, k_[np.argsort(note)], p, 75., 120, sur_cloture)
    # Oriflammes : séries de mâts voisins au bord du boulevard Pomare, sur la mer
    nom, p, t = instances("mobilier")
    mats = np.flatnonzero(np.isin(nom, ["lampadaire", "lampadaire_double", "lanterne_double"]) & shapely.contains_xy(pomare, *p.T))
    arbre = cKDTree(b["p"])
    bons = {}
    for i in mats:
        e, j = arbre.query(p[i])
        for cap in (np.arctan2(*b["n"][j][::-1]), np.arctan2(*b["sens"][j][::-1]), np.arctan2(*-b["sens"][j][::-1])) if e < 6 else ():
            if not dans_les_feuilles(p[i] + direction(cap) * .5, .6) and not np.isin(L.genre[L.arbre.query(rectangle(p[i], cap, .2, 1., -.1, .1), predicate="intersects")], ["batiment", "arbre"]).any():
                bons[i] = cap
                break
    for _ in range(3):
        l = np.array(list(bons), int)
        if len(l) < 4:
            break
        tour = [np.sort(np.hypot(*(p[l] - p[i]).T))[:6][-1] + rng.uniform(0, 60) for i in l]
        depart = p[l[int(np.argmin(tour))]]
        for i in l[np.argsort(np.hypot(*(p[l] - depart).T))[:6]]:
            L.essayer([("oriflamme", p[i], bons[i], {"z": t["z"][i] / 100., "teinte": drapeau()})], 0, set(L.compte), False)
        bons = {i: c for i, c in bons.items() if np.hypot(*(p[i] - depart)) > 260}


def signes(L):
    """Les enseignes et leur mur : repère au pied."""
    par = cKDTree([m["a"] + m["t"] * m["L"] / 2 for m in L.murs])
    r = []
    for e in json.loads((PRODUITS / "enseignes_osm.json").read_text(encoding="utf-8")):
        p, c = np.array([e["est"], e["nord"]]), np.radians(e["cap"])
        n = np.array([np.sin(c), np.cos(c)])
        for k in par.query(p, 40)[1]:
            if k < len(L.murs):
                m = L.murs[k]
                u = (p - m["a"]) @ m["t"]
                if m["n"] @ n > .97 and -.5 < u < m["L"] + .5 and abs((p - m["a"]) @ m["n"]) < .8:
                    r.append({"mot": e["mot"], "m": m, "u": float(np.clip(u, 0, m["L"]))})
                    break
    return r


def devantures(L, liste, b, rng, lieux):
    ardoise = Suite("chevalet", rng, 4)               # menus et glaces ; la cinquième, « PROMO », va aux autres boutiques
    L.osm = True
    sol = lambda s, u, w: s["m"]["a"] + s["m"]["t"] * u + s["m"]["n"] * w
    for s in liste:
        mot, m, u0 = s["mot"], s["m"], s["u"]
        nor = np.arctan2(*m["n"][::-1])
        pas = rng.permutation(np.arange(max(u0 - 7, .4), min(u0 + 7, m["L"] - .4) + .01, .45))
        pas = pas[np.argsort(np.abs(pas - u0) + rng.uniform(0, 2.5, len(pas)))] if len(pas) else [u0]
        if mot in MANGER:                              # tables, par rangées depuis le mur
            vise = int(rng.integers(2, 7)) if mot in ("RESTAURANT", "BRASSERIE", "BAR", "CAFÉ") else int(rng.integers(1, 4))
            plastique, dessus, toile = rng.random(), rng.random(), rng.random()
            faites = 0
            for w in (1.15, 3.35, 5.5):
                for du in np.concatenate([[0], *[[k, -k] for k in np.arange(2.2, 9, 2.2)]]):
                    if faites >= vise or not .2 < u0 + du < m["L"] - .2:
                        continue
                    c, a = sol(s, u0 + du + rng.normal(0, .10), w + rng.normal(0, .06)), nor + rng.normal(0, .10)
                    groupe = [("table", c, a, {"teinte": dessus})]
                    for k in rng.permutation(4)[:rng.integers(2, 5)]:
                        q = a + k * np.pi / 2
                        groupe.append(("chaise", c + direction(q) * rng.uniform(.60, .80) + direction(q + np.pi / 2) * rng.normal(0, .04), q + np.pi + rng.normal(0, .16), {"teinte": plastique if rng.random() < .9 else rng.random()}))
                    abri = w > 3 or rng.random() < .35
                    if abri:
                        groupe.append(("parasol", c + direction(a + np.pi / 4) * .86, a, {"teinte": toile, "haut": 1.04}))
                    # Chaises et table se touchent presque : le groupe se vérifie d'un bloc, puis chaque pied
                    bloc = shapely.union_all([rectangle(q, k, *FICHES[n]["emprise_m"]) for n, q, k, _ in groupe if n != "parasol"]).convex_hull
                    g = L.gene(bloc, .05) or ("boucherait le trottoir" if L.cote(bloc, "table") is None else None)
                    if g:
                        L.refus["terrasse", g] += 1
                        continue
                    if abri and (L.gene(rectangle(groupe[-1][1], a, -.29, .29, -.29, .29), .03) or L.gene(rectangle(groupe[-1][1], a, -1.38, 1.38, -1.38, 1.38), .0, seulement=("batiment", "arbre", "mobilier"), chaussee=False)):
                        groupe = groupe[:-1]
                    for o in groupe:                   # le bloc est libre : on ne compare pas une chaise à sa table
                        f = FICHES[o[0]]
                        corps = rectangle(o[1], o[2], *f["emprise_m"])
                        L.poses.append({"osm": True, "nom": o[0], "p": o[1], "cap": float(o[2]), "large": 1., "haut": o[3].get("haut", 1.), "teinte": o[3]["teinte"], "z": None, "corps": corps,
                                        "pied": [rectangle(o[1], o[2], -.29, .29, -.29, .29)] if o[0] == "parasol" else [corps]})
                    if groupe[-1][0] == "parasol":     # son pied dépasse du groupe
                        bloc = bloc.union(L.poses[-1]["pied"][0])
                    c_ = bloc.centroid
                    L.carreaux[int(c_.x // 6), int(c_.y // 6)].append((bloc, bool(L.contour.dwithin(bloc, PASSAGE))))
                    faites += 1
        if mot in HABITS and rng.random() < .75:
            for u in pas:
                if L.essayer([("portant", sol(s, u, rng.uniform(.50, .75)), nor + rng.normal(0, .06), {"teinte": rng.random(), "haut": rng.uniform(.96, 1.03)})], .05):
                    if rng.random() < .45:
                        for v in (u + 1.75, u - 1.75):
                            if .8 < v < m["L"] - .8 and L.essayer([("portant", sol(s, v, rng.uniform(.50, .75)), nor + np.pi + rng.normal(0, .06), {"teinte": rng.random()})], .05):
                                break
                    break
        if mot in VIVRES and rng.random() < (.55 if mot != "PRIMEUR" else 1.):
            for u in pas:
                if L.essayer([("etal", sol(s, u, rng.uniform(.58, .72)), nor + rng.normal(0, .03), {"teinte": rng.random()})], .05):
                    break
        if mot in MANGER | HABITS | VIVRES | {"COIFFURE", "PHOTOCOPIES", "LIBRAIRIE", "FLEURS", "TÉLÉPHONIE", "PRESSE", "LOCATION AUTO", "OPTIQUE"} and rng.random() < .55:
            for u in pas:
                if L.essayer([("chevalet", sol(s, u, rng.uniform(.55, 2.6)), nor + rng.choice([-1, 1]) * np.pi / 2 + rng.normal(0, .25), {"teinte": ardoise() if mot in MANGER else teinte_de("chevalet", 4, rng)})], .05):
                    break
        if mot in PLANTES and rng.random() < .6:
            if rng.random() < .62:                     # deux pots semblables
                c, n = rng.random(), 0
                for u in pas:
                    n += L.essayer([("pot_palme", sol(s, u, rng.uniform(.82, .95)), rng.uniform(0, 6.3), {"teinte": c, "large": rng.uniform(.82, 1.12)})], .05)
                    if n == 2:
                        break
            else:
                c, n = rng.random(), 0
                for u in pas:
                    n += L.essayer([("jardiniere", sol(s, u, rng.uniform(.36, .50)), nor + rng.normal(0, .02), {"teinte": c})], .05)
                    if n == 2:
                        break
    L.osm = False
    # Bacs fleuris le long des façades et des larges trottoirs du centre, étals et cagettes autour du marché
    k = np.flatnonzero(b["centre"])
    espacer(rng, rng.permutation(k), b["p"], 24., 130, lambda i: any(L.essayer([("jardiniere", b["p"][i] + b["n"][i] * e, np.arctan2(*b["n"][i][::-1]), {"teinte": rng.random()})], .05) for e in (.42, 2.6, 3.4, 4.4)))
    halle = lieux["marche"]
    murs = [m for m in L.murs if halle.contains(shapely.Point(m["a"])) and m["L"] > 3]
    essais = [(m, u) for m in murs for u in np.arange(1.2, m["L"] - 1.1, 2.3)]
    n = Counter()
    for i in rng.permutation(len(essais)):
        m, u = essais[i]
        quoi = "etal" if n["etal"] < 20 and rng.random() < .65 else "cagettes"
        if n[quoi] >= 20 or quoi == "cagettes" and not plein(m, u, .7, 1.1):
            continue
        nor = np.arctan2(*m["n"][::-1])
        n[quoi] += L.essayer([(quoi, m["a"] + m["t"] * u + m["n"] * (rng.uniform(.62, .72) if quoi == "etal" else rng.uniform(.50, .56)), nor + rng.normal(0, .04), {"teinte": rng.random()})], .04)
    L.osm = True
    for s in [s for s in liste if s["mot"] in VIVRES]:
        if rng.random() < .5:
            m = s["m"]
            for u in rng.permutation(np.arange(.9, max(m["L"] - .8, 1.), .8))[:14]:
                if plein(m, u, .7, 1.1) and L.essayer([("cagettes", m["a"] + m["t"] * u + m["n"] * .52, np.arctan2(*m["n"][::-1]) + rng.normal(0, .05), {"teinte": rng.random()})], .05):
                    break
    L.osm = False


def deux_roues(L, liste, b, rng):
    """En épis près des commerces, seuls ailleurs, le long du trottoir."""
    def engin(p, cap, c=None):
        n = str(rng.choice(["scooter", "moto", "velo"], p=[.62, .28, .10]))
        return n, p, cap, {"teinte": rng.random() if c is None else c, "large": rng.uniform(.98, 1.03)}
    groupes, L.osm = [], True
    for s in rng.permutation(np.array(liste, object)):
        m = s["m"]
        x0 = m["a"] + m["t"] * s["u"]
        if rng.random() > .75 or any(np.hypot(*(x0 - g)) < 24 for g in groupes):
            continue
        k, incline = int(rng.integers(3, 8)), rng.choice([0, .35, -.35, .6])
        fait = False
        for w in rng.permutation([1.15, 1.6, 2.4, 3.4, 4.8, 6.5, 8.5]):
            for du in rng.permutation(np.arange(-12, 12.1, 1.5)):
                q0 = x0 + m["t"] * du + m["n"] * w
                bloc = rectangle(q0, np.arctan2(*m["n"][::-1]), -1.05, 1.05, -.42 * k - .2, .42 * k + .2)
                if L.gene(bloc, .05):
                    continue
                cap = np.arctan2(*m["n"][::-1]) + incline + (np.pi if rng.random() < .5 else 0)
                n = 0
                for j in range(k):
                    if rng.random() < .12:
                        continue
                    n += L.essayer([engin(q0 + m["t"] * ((j - (k - 1) / 2) * (.84 / np.cos(incline)) + rng.normal(0, .03)) + m["n"] * rng.normal(0, .07), cap + rng.normal(0, .05))], .01)
                fait = n > 1
                break
            if fait:
                break
        if fait:
            groupes.append(x0)
    L.osm = False
    # Contre la bordure, dans le sens de la rue : la bande des 75 premiers centimètres du trottoir
    k = np.flatnonzero((b["centre"] | np.isin(b["classe"], GRANDES)) & ~b["ilot"])

    def seul(i):
        d = b["sens"][i]
        t = np.arctan2(*d[::-1])
        return any(L.essayer([engin(b["p"][i] + b["n"][i] * e, t + rng.normal(0, .05))], .01) for e in (.40, 2.6, 3.3, 4.2))
    espacer(rng, rng.permutation(k), b["p"], 32., 260, seul)
    return len(groupes)


def utile(L, b, rng, axes, tronc, lieux):
    P, N, D = b["p"], b["n"], b["sens"]
    rues = np.isin(b["classe"], (*GRANDES, "RESIDENTIEL"))
    z = L.z[T.case(P)]
    # Bacs roulants contre la clôture ou le mur, par un à trois
    nom, p, t = L.clotures
    arbre = cKDTree(P)
    e, k = arbre.query(p)
    a = np.radians(-t["lacet"].astype("f8"))
    q = np.flatnonzero((e > .9) & (e < 7) & rues[k])

    def bacs(i):
        n = V.a_gauche(direction(a[i]))
        n = n if (P[k[i]] - p[i]) @ n > 0 else -n
        u, cap, m = direction(a[i]), np.arctan2(*n[::-1]), int(rng.choice([1, 2, 3], p=[.45, .38, .17]))
        c = rng.random()
        groupe = [("bac_roulant", p[i] + n * (.54 + rng.uniform(0, .06)) + u * ((j - (m - 1) / 2) * .78 + rng.normal(0, .02)), cap + rng.normal(0, .05), {"teinte": c if rng.random() < .6 else rng.random()}) for j in range(m)]
        return L.essayer(groupe, .02) or (m > 1 and L.essayer(groupe[:1], .02))
    espacer(rng, rng.permutation(q), p, 80., 420, bacs)
    # Au centre, contre un mur
    murs = [m for m in L.murs if m["L"] > 3 and .8 < arbre.query(m["a"] + m["t"] * m["L"] / 2)[0] < 9 and m["n"] @ (P[arbre.query(m["a"] + m["t"] * m["L"] / 2)[1]] - m["a"] - m["t"] * m["L"] / 2) > 0]
    milieu = np.array([m["a"] + m["t"] * m["L"] / 2 for m in murs])
    au_centre = shapely.contains_xy(lieux["centre"], *milieu.T)

    def contre_un_mur(faire, essais=16):
        def poser(i):
            m = murs[i]
            return any(faire(m, u, np.arctan2(*m["n"][::-1])) for u in rng.uniform(.6, m["L"] - .6, essais))
        return poser

    def deux_bacs(m, u, nor):
        c, n = rng.random(), int(rng.integers(1, 4))
        return plein(m, u + .39 * (n - 1), .39 * n, 1.1) and L.essayer([("bac_roulant", m["a"] + m["t"] * (u + .78 * j) + m["n"] * rng.uniform(.50, .58), nor + rng.normal(0, .05), {"teinte": c}) for j in range(n)], .02)
    espacer(rng, rng.permutation(np.flatnonzero(au_centre)), milieu, 60., 110, contre_un_mur(deux_bacs))

    def coffret(m, u, nor):
        large = float(rng.choice([1., 1., .78, .62]))
        return plein(m, u, .5 * large, 1.3) and L.essayer([("coffret", m["a"] + m["t"] * u + m["n"] * (.225 * large + .02), nor, {"teinte": rng.random(), "large": large, "haut": float(rng.uniform(.8, 1.12))})], .02)
    espacer(rng, rng.permutation(len(murs)), milieu, 75., 170, contre_un_mur(coffret))

    def coffret_cloture(i):
        n = V.a_gauche(direction(a[i]))
        n = n if (P[k[i]] - p[i]) @ n > 0 else -n
        large = float(rng.choice([1., .78, .62]))
        return L.essayer([("coffret", p[i] + n * (.225 * large + .07), np.arctan2(*n[::-1]), {"teinte": rng.random(), "large": large, "haut": float(rng.uniform(.8, 1.1))})], .01, ("cloture",))
    espacer(rng, rng.permutation(q[e[q] > 1.3]), p, 130., 170, coffret_cloture)
    # Bornes d'incendie au bord du trottoir
    i = np.flatnonzero(rues & ~b["ilot"] & (z < 60))
    espacer(rng, rng.permutation(i), P, 180., 150, lambda i: any(L.essayer([("borne_incendie", P[i] + N[i] * e_, np.arctan2(*-N[i][::-1]), {"teinte": .5})], .04) for e_ in (.45, 2.5, 3.2)))
    # Rangées de potelets, à 32 cm de la bordure
    contour = np.r_[True, np.hypot(*np.diff(P, axis=0).T) > 1.6]
    ring = np.cumsum(contour)
    i = np.flatnonzero((b["centre"] | (b["classe"] == "SECONDAIRE") | (b["classe"] == "PRIMAIRE")) & ~b["ilot"])
    rangees = []

    def potelets(i):
        n, pas, c = int(rng.integers(5, 13)), float(rng.choice([1.5, 1.8, 2.])), rng.random()
        s = i + np.arange(n) * pas
        if s[-1] + 2 >= len(P) or ring[int(s[-1]) + 1] != ring[i] or N[i] @ N[int(s[-1])] < .9:
            return False
        x = np.stack([np.interp(s, np.arange(len(P)), v) for v in (*P.T, *N.T)], 1)
        libres = [q for q in x[:, :2] + x[:, 2:] * .33 if not L.gene(shapely.Point(q).buffer(.085), .03)]
        if len(libres) < max(4, .7 * n):
            L.refus["potelets", "rangée coupée"] += 1
            return False
        rangees.append(len([L.essayer([("potelet", q, rng.uniform(0, 6.3), {"teinte": c})], .02) for q in libres]))
        return True
    espacer(rng, rng.permutation(i), P, 75., 90, potelets)
    # Panneaux
    disque = lambda k: teinte_de("rond", k, rng)
    carre = lambda k: teinte_de("carre", k, rng)

    def au_bord(nom, teinte, ecarts=(.40, .55, .8, 1.1)):
        def poser(i):
            return any(L.essayer([(nom, P[i] + N[i] * e_, np.arctan2(*-D[i][::-1]) + rng.normal(0, .07), {"teinte": teinte() if callable(teinte) else teinte, "haut": rng.uniform(.96, 1.04)})], .06) for e_ in ecarts)
        return poser
    droite = np.flatnonzero(rues & ~b["ilot"])
    c = droite[b["centre"][droite]]
    espacer(rng, rng.permutation(c), P, 170., 34, au_bord("signal_rond", lambda: disque(0)))
    espacer(rng, rng.permutation(c), P, 85., 90, au_bord("signal_rond", lambda: disque(1)))
    g = droite[np.isin(b["classe"][droite], ("TERTIAIRE", "RESIDENTIEL")) & ~b["centre"][droite] & (z[droite] < 60)]
    espacer(rng, rng.permutation(g), P, 260., 90, au_bord("signal_rond", lambda: disque(0)))
    # Ronds-points de la BD carto : cédez et sens giratoire sur chaque voie qui y entre
    v = S.couche("routes")
    entrees = 0
    for anneau in v.geometry[v.nature == "ROND_PT"]:
        for classe, x, n, large_g, large_d, *_ in tronc:
            e_ = shapely.distance(anneau, shapely.points(x[[0, len(x) // 2, -1]]))
            if e_[1] < 4 or min(e_[0], e_[2]) > 6 or len(x) < 30:
                continue
            fin = e_[2] < e_[0]
            for recul in (16, 20, 26, 12):             # demi-mètres avant l'anneau
                i = len(x) - 1 - recul - int(large_d[-1] * 1) if fin else recul + int(large_g[0])
                if not 2 < i < len(x) - 3:
                    continue
                t_ = (x[i + 2] - x[i - 2]) / np.hypot(*(x[i + 2] - x[i - 2])) * (1 if fin else -1)
                d_ = np.array([t_[1], -t_[0]])
                bord = (large_d if fin else large_g)[i]
                cap = np.arctan2(*-t_[::-1])
                if any(L.essayer([("signal_cedez", x[i] + d_ * (bord + o), cap + rng.normal(0, .05), {"teinte": .5})], .05) for o in (.45, .7, 1., 1.5)):
                    entrees += 1
                    break
    # Contournement par la droite, au nez des petits îlots qui bordent un rond-point ou une grande rue
    ronds = shapely.union_all(v.geometry[v.nature == "ROND_PT"].values)
    for trou in [shapely.Polygon(i) for q in shapely.get_parts(L.contour) for i in q.interiors]:
        if not 9 < trou.area < 420 or trou.distance(ronds) > 45:
            continue
        c_, centre_ = shapely.get_coordinates(trou.exterior), shapely.get_coordinates(ronds.centroid if trou.distance(ronds) > 45 else shapely.get_parts(ronds)[np.argmin([trou.distance(r_) for r_ in shapely.get_parts(ronds)])].centroid)[0]
        nez = c_[np.hypot(*(c_ - centre_).T).argmax()]
        vers = (nez - centre_) / np.hypot(*(nez - centre_))
        any(L.essayer([("signal_rond", nez - vers * m, np.arctan2(*vers[::-1]) + rng.normal(0, .06), {"teinte": disque(2), "large": .8})], .02) for m in (.6, .9, 1.4, 2.))
    # Arrêt d'autocar près des abribus, sens unique à l'entrée des rues qui le sont, impasse, parcs de stationnement
    nom, p, t = instances("mobilier")
    for x in p[nom == "abribus"]:
        for i in np.argsort(np.hypot(*(P - x).T))[:60:3]:
            if np.hypot(*(P[i] - x)) > 2.6 and au_bord("signal_carre", carre(2))(i):
                break
    for x in v[v.sens.isin(["UNIQUE_NUM", "UNIQUE_INVNUM"])].itertuples():
        q = shapely.get_coordinates(shapely.line_merge(x.geometry))
        q = q if x.sens == "UNIQUE_NUM" else q[::-1]
        l = shapely.LineString(q)
        if l.length < 40 or x.classement in ("PRIMAIRE", "EXPRESS"):
            continue
        o, o2 = (shapely.get_coordinates(l.interpolate(m))[0] for m in (9, 12))
        t_ = (o2 - o) / np.hypot(*(o2 - o))
        i = arbre.query(o + np.array([t_[1], -t_[0]]) * 3)[1]
        if N[i] @ np.array([t_[1], -t_[0]]) > .6:
            for m in (.4, .6, .9):
                if L.essayer([("signal_carre", P[i] + N[i] * m, np.arctan2(*-t_[::-1]), {"teinte": carre(3)})], .05):
                    break
    lignes = shapely.STRtree([shapely.LineString(x) for _, x, *_ in tronc])
    n = 0
    for i in rng.permutation(len(tronc)):
        classe, x, _, lg, ld, *_ = tronc[i]
        if classe != "RESIDENTIEL" or not 70 < len(x) * R.PAS < 260 or n >= 45:
            continue
        for fin in (False, True):
            a_, b_ = (x[0], x[-1]) if fin else (x[-1], x[0])            # a_ : le bout sans issue
            if len(lignes.query(shapely.Point(a_), predicate="dwithin", distance=9.)) > 1 or len(lignes.query(shapely.Point(b_), predicate="dwithin", distance=3.)) < 2:
                continue
            j = len(x) - 24 if fin else 24
            t_ = (x[j + 2] - x[j - 2]) / np.hypot(*(x[j + 2] - x[j - 2])) * (-1 if fin else 1)
            d_, bord = np.array([t_[1], -t_[0]]), (lg if fin else ld)[j]
            if any(L.essayer([("signal_carre", x[j] + d_ * (bord + o), np.arctan2(*-t_[::-1]) + rng.normal(0, .06), {"teinte": carre(1)})], .05) for o in (.4, .7, 1.1)):
                n += 1
                break
    autos = cKDTree(p[np.isin(nom, list(V.VEHICULES))])
    parc = droite[(autos.query_ball_point(P[droite] + N[droite] * 16, 13., return_length=True) >= 9)]
    espacer(rng, rng.permutation(parc), P, 120., 45, au_bord("signal_carre", lambda: carre(0)))
    # Transformateurs sur les poteaux de béton du bord des rues
    i = np.flatnonzero(nom == "poteau_beton")
    bon = i[(arbre.query(p[i])[0] < 9) & (L.loin[T.case(p[i])] < 9)]

    def transfo(i):
        for s in rng.permutation([0, np.pi]):
            cap = np.radians(-t["lacet"][i]) + s
            if L.gene(rectangle(p[i], cap, .16, 1.4, -.7, .7), .0, seulement=("batiment", "arbre"), chaussee=False) or L.feuillage[T.case(p[i] + direction(cap) * .5)]:
                continue
            if not L.contour.intersects(rectangle(p[i], cap, .13, .32, -.2, .2)):
                return L.essayer([("transformateur", p[i], cap, {"z": t["z"][i] / 100., "teinte": rng.random()})], 0, L.compte, False)
        return False
    espacer(rng, rng.permutation(bon), p, 420., 48, transfo)
    return {"entrees_de_rond_point": entrees, "rangees_de_potelets": len(rangees)}


def altitudes(L):
    """Altitude et pente de chaque objet, lues sur le sol affiché. Un poteau reste d'aplomb, son pied au plus bas de son emprise ; une table suit la pente."""
    sol = Sol()
    coins = np.array([[shapely.get_coordinates(q)[:4] for q in o["pied"]][0] if len(o["pied"]) == 1 else np.concatenate([shapely.get_coordinates(q)[[0, 2]] for q in o["pied"]]) for o in L.poses])
    z = sol(coins.reshape(-1, 2)).reshape(-1, 4)
    c = sol(np.array([o["p"] for o in L.poses]))
    garde = []
    for o, q, h, m in zip(L.poses, coins, z, c):
        o["pente"], o["vide"] = (0., 0.), 0.
        if o["z"] is not None:
            garde.append(o)
            continue
        if not np.isfinite(h).all() or not np.isfinite(m) or h.min() < .35:
            L.refus[o["nom"], "sans sol ou au bord de l'eau"] += 1
            continue
        A = np.c_[q - q.mean(0), np.ones(4)]
        g, *_ = np.linalg.lstsq(A, h, rcond=None)
        reste = h - A @ g
        if np.hypot(*g[:2]) > .14 or np.ptp(reste) > .10 or abs(m - (g[2] + (o["p"] - q.mean(0)) @ g[:2])) > .08:
            L.refus[o["nom"], "sol en pente ou marche"] += 1
            continue
        if o["nom"] in DEBOUT:
            o["z"] = float(min(h.min(), m)) - .004
            o["vide"] = float(max(h.max(), m) - o["z"])            # enfoncé d'autant du côté haut
        else:
            o["pente"] = tuple(g[:2])
            o["z"] = float(g[2] + (o["p"] - q.mean(0)) @ g[:2] - max(np.abs(reste).max() * .5, .002))
            o["vide"] = float(np.abs(reste).max() + .002)
        garde.append(o)
    garder(L, garde)


def garder(L, garde):
    """Ne garde que ces objets. Une table retirée emporte ses chaises, et l'inverse."""
    seules = {id(o) for o in garde}
    perdues = [o["p"] for o in L.poses if id(o) not in seules and o["nom"] in ("table", "chaise")]
    if perdues:
        arbre = cKDTree(perdues)
        garde = [o for o in garde if o["nom"] not in ("table", "chaise", "parasol") or arbre.query(o["p"])[0] > 1.7]
    L.poses = garde


def feuilles_dedans(noms, p, cap, large, haut, z, jeu=0.):
    """Nombre de triangles d'arbre, de haie ou de fourré à l'intérieur de la boîte de chaque objet, d'après les modèles des arbres posés autour."""
    na, pa, ta = instances("arbres")
    r = np.zeros(len(p), int)
    objets = cKDTree(p)
    pres = np.flatnonzero(objets.query(pa, distance_upper_bound=12.)[0] < 12.)
    for nom in sorted(set(na[pres])):
        v = np.concatenate([x["POSITION"][x["I"]].mean(1) for x in F.lire(PRODUITS / "modeles" / "tahiti" / f"{nom}.glb").values()])
        v = v[v[:, 2] < 12.]                                       # au-dessus, trop haut pour nos objets
        rayon = np.hypot(v[:, 0], v[:, 1]).max()
        for i in pres[na[pres] == nom]:
            l = objets.query_ball_point(pa[i], rayon * ta["large"][i] + 1.5)
            if not l:
                continue
            a = np.radians(-float(ta["lacet"][i]))
            c, s = np.cos(a), np.sin(a)
            bas, k = ta["z"][i] / 100. + v[:, 2] * ta["haut"][i], float(ta["large"][i])
            q = np.c_[c * v[:, 0] - s * v[:, 1], s * v[:, 0] + c * v[:, 1]] * k + pa[i]
            for j in l:
                x0, x1, z0, z1 = np.array(FICHES[noms[j]]["emprise_m"]) * large[j] + np.array([-jeu, jeu, -jeu, jeu])
                d = q - p[j]
                u, w = d @ direction(cap[j]), d @ direction(cap[j] - np.pi / 2)
                r[j] += int(((u > x0) & (u < x1) & (w > z0) & (w < z1) & (bas > z[j] + BAS[noms[j]][0] * haut[j]) & (bas < z[j] + BAS[noms[j]][1] * haut[j])).sum())
    return r


def murs_de_cloture():
    """Murs et clôtures dessinés par 78b_limites.py, et leurs ouvertures : le vide de 1 à 6 m entre deux bouts, par où l'on entre."""
    l = list(LIMITES.lire_traces(("MUR", "CLOTURE", "MUR_SOUTENEMENT")))
    bouts = np.concatenate([shapely.get_coordinates(x)[[0, -1], :2] for x in l])
    paires = cKDTree(bouts).query_pairs(6., output_type="ndarray")
    vide = shapely.linestrings(np.stack([bouts[paires[:, 0]], bouts[paires[:, 1]]], 1))
    milieu = shapely.STRtree(l).query(shapely.line_interpolate_point(vide, .5, normalized=True), predicate="dwithin", distance=.4)[0]
    libre = shapely.length(vide) >= 1.
    libre[milieu] = False                                           # les deux bouts d'un même mur court : pas une ouverture
    return np.array(l, object), vide[libre]


def mal_places(noms, p, cap, large, haut, z, jeu=0.):
    """Pour chaque objet : dans un mur de clôture, dans l'ouverture d'une clôture, traversé par un feuillage."""
    corps = np.array([rectangle(x, c, *(np.array(FICHES[n]["emprise_m"]) * l)) for n, x, c, l in zip(noms, p, cap, large)], object)
    murs, ouvertures = murs_de_cloture()
    au_sol = ~np.isin(noms, list(ACCROCHES))
    dans = np.zeros((3, len(p)), bool)
    for k, (l, marge) in enumerate(((murs, .05 + jeu / 2), (ouvertures, 1.5 + jeu))):          # un mur fait 16 cm : à plus de 5 cm de son axe, on y est adossé
        dans[k, shapely.STRtree(l).query(corps, predicate="dwithin", distance=marge)[0]] = True
    dans[:2] &= au_sol
    dans[2] = feuilles_dedans(noms, p, cap, large, haut, z, jeu) > 0
    return dict(zip(("dans_un_mur_de_cloture", "a_moins_de_1_5_m_d_une_ouverture_de_cloture", "traverse_par_un_feuillage"), dans))


def recueillement(p, distance=25.):
    """Points à moins de 25 m d'un lieu de culte ou d'un monument : ni affiche ni banderole. On n'y vend rien."""
    lus = json.loads((PRODUITS / "unreal" / "usages.json").read_text(encoding="utf-8"))
    ids = set(importlib.import_module("80_monuments").SANS_AJOUT)
    ids |= {x["id"] for x in lus if any(re.match(r"[ÉE]glise|Temple|Chapelle|Paroisse|Synagogue|Cath[ée]drale", str(n)) for n in (x["usage"], *x["noms"]))}
    g = gpd.read_file(PRODUITS / "batiments.gpkg", columns=["id_bati"])
    pres = shapely.STRtree(shapely.force_2d(g.geometry.values[g.id_bati.isin(ids)])).query(shapely.points(p), predicate="dwithin", distance=distance)
    return np.isin(np.arange(len(p)), pres[0])


def retirer(L):
    """Retire, sans rien déplacer ni remplacer, ce que mal_places() trouve, et la réclame près des lieux de culte."""
    c = lambda k: np.array([o[k] for o in L.poses])
    mal = mal_places(c("nom"), c("p"), c("cap"), c("large"), c("haut"), c("z"), .02)
    mal["lieu_de_culte"] = np.isin(c("nom"), RECLAME) & recueillement(c("p"))
    for motif, k in mal.items():
        for i in np.flatnonzero(k):
            L.refus[L.poses[i]["nom"], motif.replace("_", " ")] += 1
    hors = np.any(list(mal.values()), 0)
    garder(L, [o for o, k in zip(L.poses, hors) if not k])


def ecrire(L):
    for fichier, osm in (("rue", False), ("rue_osm", True)):
        l = [o for o in L.poses if o["osm"] == osm]
        noms = [n for n in FICHES if any(o["nom"] == n for o in l)]
        t = np.zeros(len(l), P76.T_INSTANCE)
        p = np.array([o["p"] for o in l])
        t["modele"] = [noms.index(o["nom"]) for o in l]
        t["x"], t["y"], t["z"] = 100 * (p[:, 0] - ORIGINE[0]), 100 * (ORIGINE[1] - p[:, 1]), [100 * o["z"] for o in l]
        t["lacet"] = [-np.degrees(o["cap"]) for o in l]
        for c in ("large", "haut", "teinte"):
            t[c] = [o[c] for o in l]
        P76.ecrire_instances(fichier, [(f"Rue/SM_{n}", FICHES[n]["distance_m"]) for n in noms], t, np.array([(o["pente"][0], -o["pente"][1]) for o in l]))


def posees():
    """Les deux fichiers relus, sans leur numéro de modèle, qui n'a de sens que dans chacun."""
    return (np.concatenate(x) for x in zip(*(instances(f) for f in ("rue", "rue_osm"))))


def resserrer(L):
    """À côté d'un nouvel objet, un passant s'écarte moins de sa ligne : seules les deux marges de vie_trottoirs.bin changent, à partir de celles de 91_trottoirs.py."""
    formes = np.array([q for o in L.poses if o["nom"] not in ACCROCHES for q in o["pied"]], object)
    arbre = shapely.STRtree(formes)
    d = bytearray(T.SORTIE.read_bytes())
    n = struct.unpack_from("<4s6I", d)[2:]
    m = np.frombuffer(d, "<f4", n[1] * 5, 28 + n[0] * 28).reshape(-1, 5)
    m[:, 3:] = np.load(T.MARGES)
    touches = 0
    for a in lire_trottoirs():
        p = a["p"]
        if len(p) < 2:
            continue
        g = V.a_gauche(V.tangentes(p))
        for s, col in ((1, 3), (-1, 4)):
            bandes = shapely.polygons(np.stack([p[:-1], p[1:], p[1:] + s * g[1:] * 1.3, p[:-1] + s * g[:-1] * 1.3], 1))
            i, j = arbre.query(bandes, predicate="intersects")
            for x, y in zip(i, j):
                for k in (x, x + 1):
                    e = max(float(formes[y].distance(shapely.LineString(p[x:x + 2]))) - T.EPAULE, 0)
                    if m[a["d"] + k, col] > e:
                        m[a["d"] + k, col] = e
                        touches += 1
    T.SORTIE.write_bytes(d)
    return touches


def controler(murs=None):
    """Relit les deux fichiers et refait toutes les distances, sans rien reprendre de la pose."""
    contour = shapely.from_wkb((S.SORTIE / "chaussee.wkb").read_bytes())
    shapely.prepare(contour)
    noms, p, t = posees()
    cap = np.radians(-t["lacet"].astype("f8"))
    au_sol = ~np.isin(noms, list(ACCROCHES))
    formes, corps = [], []
    for n, x, c, l in zip(noms, p, cap, t["large"].astype("f8")):
        k = rectangle(x, c, *(np.array(FICHES[n]["emprise_m"]) * l))
        corps.append(k)
        a = PIEDS.get(n)
        formes.append(rectangle(x, c, -a[0] * l, a[0] * l, -a[1] * l, a[1] * l) if a else shapely.union_all([rectangle(x + direction(c - np.pi / 2) * s * 1.22, c, -.40, .38, -.32, .32) for s in (-1, 1)]) if n == "panneau_grand" else k)
    formes, corps = np.array(formes, object), np.array(corps, object)
    f = formes[au_sol]
    lignes = [shapely.LineString(a["p"]) for a in lire_trottoirs() if len(a["p"]) > 1]
    bati = gpd.read_file(PRODUITS / "batiments.gpkg").geometry.values
    r = {}

    def plus_pres(l, q=f, loin=6.):
        arbre = shapely.STRtree(l)
        i, d = arbre.query_nearest(q, max_distance=loin, return_distance=True, all_matches=False)
        return i[0], d
    i, d = plus_pres(lignes)
    r["poses"] = len(noms)
    r["par_modele"] = dict(sorted(Counter(noms.tolist()).items(), key=lambda x: -x[1]))
    r["touche_la_chaussee"] = int(shapely.intersects(contour, f).sum())
    r["touche_le_passage_des_voitures"] = int(len(np.unique(shapely.STRtree(T.passage_des_voitures()).query(f, predicate="intersects")[0])))
    r["ligne_de_marche_plus_proche_cm"] = round(100 * float(d.min()), 1)
    r["a_moins_de_60_cm_d_une_ligne"] = int((d < .60).sum())
    dans = shapely.STRtree(bati).query(corps[~np.isin(noms, ["panneau_mur"])], predicate="intersects")
    aire = shapely.area(shapely.intersection(corps[~np.isin(noms, ["panneau_mur"])][dans[0]], bati[dans[1]])) if len(dans[0]) else np.zeros(0)
    r["dans_un_batiment_plus_de_1_dm2"] = int((aire > .01).sum())
    i, j = shapely.STRtree(f).query(f, predicate="intersects")
    k = i < j
    aire = shapely.area(shapely.intersection(f[i[k]], f[j[k]]))
    groupe = np.isin(noms[au_sol][i[k]], ["table", "chaise", "parasol"]) & np.isin(noms[au_sol][j[k]], ["table", "chaise", "parasol"])
    r["se_chevauchent_hors_terrasse"] = int(((aire > .002) & ~groupe).sum())
    doubles = [(str(noms[au_sol][a]), str(noms[au_sol][b]), *p[au_sol][a].round(1).tolist()) for a, b in zip(i[k][(aire > .002) & ~groupe], j[k][(aire > .002) & ~groupe])]
    fautes = doubles
    gros = f[~np.isin(noms[au_sol], ["potelet"])]
    larges = np.where(np.isin(noms[au_sol], list(FINS)), PASSAGE_FIN, PASSAGE)[~np.isin(noms[au_sol], ["potelet"])]
    i, d = shapely.STRtree(bati).query_nearest(gros, max_distance=3., return_distance=True, all_matches=False)
    r["entre_mur_et_chaussee_sans_passage"] = int(((d < larges[i[0]] - .01) & (shapely.distance(contour, gros[i[0]]) < larges[i[0]] - .01)).sum())

    def touche(l):
        k = np.unique(shapely.STRtree(l).query(f, predicate="intersects")[0])
        fautes.extend((str(noms[au_sol][i]), *p[au_sol][i].round(1).tolist()) for i in k)
        return int(len(k))
    r["devant_une_porte_ou_un_garage"] = touche(devant_les_portes(murs or facades(contour), 0))
    z = np.load(S.SORTIE / "passages.npy")
    r["sur_un_passage_pieton_ou_a_moins_de_1_5_m"] = touche(shapely.buffer(shapely.linestrings(np.stack([z[:, :2] + s * np.c_[-z[:, 3], z[:, 2]] * z[:, k, None] for s, k in ((1, 4), (-1, 5))], 1)), 1.5))
    nm, pm, tm = instances("mobilier")
    auto = np.isin(nm, list(V.VEHICULES))
    r["dans_une_voiture_garee"] = touche(shapely.transform(V.boites(tm[auto], nm[auto])[2], lambda c: c + V.COIN))
    r["contre_un_poteau_ou_un_banc_a_moins_de_15_cm"] = touche(shapely.buffer(shapely.points(np.concatenate([pm[~auto], instances("osm")[1]])), .15))
    r["sur_la_dalle_d_un_avaloir"] = touche(shapely.buffer(shapely.points(np.load(S.SORTIE / "avaloirs.npy")), .55))
    na, pa, _ = instances("arbres")
    r["contre_un_tronc_a_moins_de_20_cm"] = touche(shapely.buffer(shapely.points(pa[~np.char.startswith(na, "fourre")]), .2))
    nc, pc, tc = instances("limites")
    k = np.isin(nc, list(LIMITES.CLOTURES))
    u = direction(np.radians(-tc["lacet"][k].astype("f8"))) * tc["large"][k, None]
    r["dans_une_cloture"] = touche(shapely.linestrings(np.stack([pc[k] - u, pc[k] + u], 1)))
    sol = Sol()
    q = np.array([shapely.get_coordinates(x.minimum_rotated_rectangle if x.geom_type != "Polygon" else x)[:4] for x in f])
    h = sol(q.reshape(-1, 2)).reshape(-1, 4)
    ts = t[au_sol]
    plan = ts["z"][:, None] / 100. + (q[..., 0] - p[au_sol][:, :1]) * ts["vers_est"][:, None] - (q[..., 1] - p[au_sol][:, 1:]) * ts["vers_sud"][:, None]
    e = 100 * (plan - h)                               # au-dessus du sol : positif
    for motif, k in mal_places(noms, p, cap, t["large"].astype("f8"), t["haut"].astype("f8"), t["z"] / 100.).items():
        r[motif] = int(k.sum())
        fautes += [(str(noms[i]), *p[i].round(1).tolist()) for i in np.flatnonzero(k)]
    r["jour_sous_un_coin_cm"] = {"p99": round(float(np.percentile(e, 99)), 1), "max": round(float(e.max()), 1), "plus_de_3_cm": int((e.max(1) > 3).sum())}
    fautes += [(str(noms[au_sol][i]), *p[au_sol][i].round(1).tolist()) for i in np.flatnonzero(shapely.intersects(contour, f))]
    r["fautes"] = fautes
    r["enfonce_cm"] = {"p99": round(float(-np.percentile(e, 1)), 1), "max": round(float(-e.min()), 1)}
    return r


def main():
    t0 = time.time()
    rng = np.random.default_rng(92)
    contour = shapely.from_wkb((S.SORTIE / "chaussee.wkb").read_bytes())
    L = Place(contour)
    L.z = np.asarray(S.relief())
    print(f"obstacles : {L.compte}, {time.time() - t0:.0f} s", flush=True)
    tronc = [x[:5] for x in R.troncons()]
    axes = {"p": np.concatenate([x[1] for x in tronc]), "classe": np.concatenate([np.full(len(x[1]), x[0]) for x in tronc])}
    lieux = T.lieux()
    for f in lieux.values():
        shapely.prepare(f)
    b = bords(contour, axes, lieux)
    liste = signes(L)
    print(f"{len(b['p'])} m de bords, {len(liste)} enseignes ramenées à leur mur, {time.time() - t0:.0f} s", flush=True)
    affichage(L, b, rng, R.pomare())
    print(f"affichage {time.time() - t0:.0f} s", flush=True)
    devantures(L, liste, b, rng, lieux)
    print(f"devantures {time.time() - t0:.0f} s", flush=True)
    groupes = deux_roues(L, liste, b, rng)
    plus = utile(L, b, rng, axes, tronc, lieux)
    print(f"utile {time.time() - t0:.0f} s", flush=True)
    altitudes(L)
    retirer(L)
    ecrire(L)
    marges = resserrer(L)
    r = {"vu_sur_3_1_km_en_2019": COMPTE, "groupes_de_deux_roues": groupes, **plus, "marges_de_marche_resserrees": marges, "controle": controler(L.murs),
         "refus": {n: dict(sorted(((g, k) for (m, g), k in L.refus.items() if m == n), key=lambda x: -x[1])) for n in sorted({m for m, _ in L.refus})}}
    (RAPPORTS / "rue.json").write_text(json.dumps(r, indent=1, ensure_ascii=False), encoding="utf-8")
    print(json.dumps({k: v for k, v in r.items() if k not in ("refus", "vu_sur_3_1_km_en_2019")}, ensure_ascii=False, indent=1))
    print(f"{time.time() - t0:.0f} s")


if __name__ == "__main__":
    print(json.dumps(controler(), ensure_ascii=False, indent=1)) if "controler" in sys.argv[1:] else main()
