"""Ceux qui ne marchent pas : assis sur les bancs, sous les abribus et aux terrasses, debout devant les étals. Tout est déduit : aucun n'est un relevé.

Chacun prend une place d'un meuble déjà posé (79, 83, 92b, 94b) : l'assise, la table et l'étal ne bougent pas. Une place est refusée si son corps toucherait un mur, la chaussée,
un autre meuble, une ligne de marche ou un voisin, ou si le sol n'est pas à 3 cm près sous ses pieds.
Ajoute ces places à la table des arrêtés de Donnees/vie_trottoirs.bin ; celles d'un meuble placé par OpenStreetMap (ODbL) vont à part, dans vie_gens_osm.bin. Ceux qui parlent, attendent ou téléphonent debout viennent de 91_trottoirs.py. Rapport : docs/rapports/gens.json
Usage : python scripts/97_gens.py          après 91, 92b et 94b ; se relance sans rien doubler
"""
import importlib
import json
import struct
from collections import Counter

import geopandas as gpd
import numpy as np
import shapely

from commun import CARRE, CARRE_X0, CARRE_Y0, ORIGINE, PRODUITS, RAPPORTS
from gestes import GESTES
from maillage import Sol

T = importlib.import_module("91_trottoirs")
SORTIE_OSM = T.SORTIE.with_name("vie_gens_osm.bin")
RANG = {n: i for i, n in enumerate(GESTES)}
H = np.dtype([(c, "<f4") for c in "xyzc"] + [("g", "<u4"), ("s", "<f4")])
PIEDS = .03                                  # m : le sol sous les semelles
PASSAGE = .45                                # m entre les genoux et une ligne de marche
# Emprises d'une personne (m) : arrière, avant, demi-largeur
ASSIS_, DEBOUT = (-.20, .62, .27), (-.18, .30, .27)
# Places d'un meuble dans son repère : devant x, à droite z du modèle (y vers le haut), et le côté qu'il regarde, en degrés ajoutés à son lacet
BANC = [(-.55, 0.), (0., 0.), (.55, 0.)]
ABRIBUS, DALLE = [(-.95, -.36), (-.35, -.36), (.25, -.36)], .06
BUISSONS = {"fourre_a": 2.1, "fourre_b": 1.93, "fourre_c": 2.3, "fourre_d": 2.5, "fourre_e": 2.8, "fourre_f": 3.1, "haie_rose": .7, "haie_rouge": .7, "haie_verte": .7}          # rayon du feuillage qui descend au sol (75_arbres_tahiti.py)
OCCUPES = {"banc": .55, "abribus": .8, "table": .62, "etal": .75}


def lire():
    d = T.SORTIE.read_bytes()
    n = struct.unpack_from("<4s6I", d)[2:]
    a = np.frombuffer(d, [(c, "<u4") for c in "pnabg"] + [("l", "<f4"), ("f", "<f4")], n[0], 28)
    p = np.frombuffer(d, "<f4", n[1] * 5, 28 + a.nbytes).reshape(-1, 5).astype("f8")
    est = np.c_[p[:, 0] + ORIGINE[0], ORIGINE[1] - p[:, 1]]
    lignes = [shapely.LineString(est[x["p"]:x["p"] + x["n"]]) for x in a if x["g"] == T.TROTTOIR and x["n"] > 1]
    return d, lignes, np.frombuffer(d, H, n[4], len(d) - n[4] * H.itemsize)


def ecrire(d, h):
    t = list(struct.unpack_from("<4s6I", d))
    corps = d[28:len(d) - t[6] * H.itemsize]
    t[6] = len(h)
    T.SORTIE.write_bytes(struct.pack("<4s6I", *t) + corps + h.tobytes())


def meubles():
    """Bancs, abribus, tables, chaises et étals posés, et tout ce qui encombre : nom, place, altitude, lacet, source."""
    r = []
    for f in ("mobilier", "osm", "rue", "rue_osm", "jardin", "jardin_osm", "arbres", "limites"):
        if not (T.SORTIE.parent / f"instances_{f}.bin").exists():
            continue
        n, p, t = T.instances(f)
        k = ((p > (CARRE_X0 + 2, CARRE_Y0 + 2)) & (p < (CARRE_X0 + CARRE - 2, CARRE_Y0 + CARRE - 2))).all(1)
        r.append((n[k], p[k], t["z"][k].astype("f8") / 100, np.radians(t["lacet"][k].astype("f8")), np.full(k.sum(), f)))
    return [np.concatenate(x) for x in zip(*r)]


def vers(lacet, x, z):
    """Un point du modèle (x devant, z à droite) posé avec ce lacet, en est et nord : dans Unreal, on tourne de x vers y, le sud."""
    c, s = np.cos(lacet), np.sin(lacet)
    return np.array([x * c - z * s, -(x * s + z * c)])


def emprise(p, cap, forme):
    a, b, l = forme
    return shapely.Polygon([p + vers(cap, x, z) for x, z in ((a, -l), (b, -l), (b, l), (a, l))])


class Salle:
    """Ce qu'une personne ne doit pas toucher."""

    def __init__(self, lignes, M):
        nom, p, *_ = M
        contour = shapely.from_wkb((T.S.SORTIE / "chaussee.wkb").read_bytes())
        self.murs = shapely.STRtree(gpd.read_file(PRODUITS / "batiments.gpkg").geometry.values)
        g = T.S.couche("constructions_lineaires")
        self.clotures = shapely.STRtree(g.geometry[g.sous_categorie.isin(["MUR", "CLOTURE", "HAIE", "MUR_SOUTENEMENT"])].values)
        self.chaussee, self.voitures, self.lignes = contour, shapely.STRtree(T.passage_des_voitures()), shapely.STRtree(lignes)
        shapely.prepare(contour)
        haut = ~np.isin(nom, ["panneau_mur", "banderole", "oriflamme", "transformateur", "cable", "parasol"])
        gros = np.where(np.char.startswith(nom, "conteneur"), 3., np.where(nom == "table", .30, np.where(nom == "chaise", .20, np.where(np.isin(nom, ["scooter", "moto", "velo"]), .5, .18))))
        self.noms, self.objets = nom[haut], shapely.STRtree(shapely.buffer(shapely.points(p[haut]), gros[haut]))
        self.rang = np.flatnonzero(haut)
        n_, q, t = T.instances("arbres")
        k = np.isin(n_, list(BUISSONS))
        self.buissons = shapely.STRtree(shapely.buffer(shapely.points(q[k]), np.array([BUISSONS[x] for x in n_[k]]) * t["large"][k] * 1.05))
        self.sol, self.pris, self.refus = Sol(), [], Counter()

    def refuse(self, f, pieds, z, sauf, marge):
        """Pourquoi cette place ne va pas, ou None. sauf : rangs des meubles qu'elle utilise. marge : distance à une ligne de marche."""
        if self.chaussee.intersects(f) or len(self.voitures.query(f, "intersects")):
            return "chaussee"
        if len(self.murs.query(f, "intersects")) or len(self.clotures.query(f, "dwithin", .05)):
            return "mur"
        if any(self.rang[k] not in sauf for k in self.objets.query(f, "intersects")):
            return "meuble"
        if len(self.buissons.query(f, "intersects")):
            return "buisson"
        if len(self.lignes.query(f, "dwithin", marge)):
            return "passage"
        if any(f.intersects(q) for q in self.pris):
            return "voisin"
        h = self.sol(np.array(pieds))
        if not np.isfinite(h).all() or not np.abs(h - z).max() <= PIEDS:
            return "sol"
        return None

    def prendre(self, quoi, p, cap, z, geste, seuil, sauf, forme, marge=PASSAGE, dalle=0.):
        """cap : dans Unreal, de l'est vers le sud. z : l'altitude des semelles. Rend vrai si la place est prise."""
        f = emprise(p, cap, forme)
        avant = .42 if geste >= RANG["assis"] else 0.
        if not avant:                                        # debout : à la hauteur du sol, tant que l'étal est à peu près au même niveau
            h = float(self.sol(p[None])[0])
            z = h if abs(h - z) < .10 else np.nan
        g = self.refuse(f, [p + vers(cap, avant, s) for s in (-.12, .12)], z - dalle, sauf, marge)
        if g:
            self.refus[quoi, g] += 1
            return None
        self.pris.append(f)
        return p[0], p[1], z, cap, geste, seuil


def placer(S, M, debout, rng):
    """Une liste de places : est, nord, altitude, cap, geste, part de foule, meuble d'OpenStreetMap ou non ; et ce qu'elles occupent."""
    nom, P, Z, L, source = M
    S.pris += [shapely.Point(x).buffer(.27) for x in debout]
    r, compte = [], Counter()

    def garder(quoi, x):                                     # i : le meuble en cours
        if x:
            r.append((*x, source[i].endswith("osm")))
            compte[quoi] += 1
        return bool(x)
    # Bancs et abribus : une à trois personnes, qui parlent entre elles, regardent la rue ou leur téléphone
    for quoi, places, dalle in (("banc", BANC, 0.), ("abribus", ABRIBUS, DALLE)):
        for i in np.flatnonzero(nom == quoi):
            if rng.random() > OCCUPES[quoi]:
                continue
            k, seuil = int(rng.choice([1, 2, 3], p=[.45, .42, .13])), rng.uniform(.05, .9)
            choix = rng.permutation(3)[:k] if k != 2 else np.array([0, 2] if quoi == "abribus" else rng.permutation([0, 1, 2])[:2])
            parle = k > 1 and rng.random() < .6
            for n, c in enumerate(choix):
                x, z = places[c]
                geste = RANG["assis_parle" if parle and (n == 0 or rng.random() < .4) else "assis_ecran" if rng.random() < (.4 if quoi == "abribus" else .28) else "assis"]
                tourne = (np.sign(places[choix[1 - min(n, 1)]][0] - x) * -np.radians(12) if parle else 0) + rng.normal(0, .04)
                garder(quoi, S.prendre(quoi, P[i] + vers(L[i], x + rng.normal(0, .03), z), L[i] + np.pi / 2 + tourne, Z[i] + dalle, geste, seuil, {i}, ASSIS_, .30, dalle))
    # Terrasses : les chaises autour d'une même table
    tables, chaises = np.flatnonzero(nom == "table"), np.flatnonzero(nom == "chaise")
    rue = np.char.startswith(source[chaises], "rue") if len(chaises) else np.zeros(0, bool)
    chaises = chaises[rue]
    for i in tables:
        autour = chaises[np.hypot(*(P[chaises] - P[i]).T) < 1.05]
        if not len(autour) or rng.random() > OCCUPES["table"]:
            continue
        seuil, k = rng.uniform(.05, .95), int(min(len(autour), rng.choice([1, 2, 3, 4], p=[.25, .45, .18, .12])))
        for n, j in enumerate(rng.permutation(autour)[:k]):
            geste = RANG["assis_parle" if k > 1 and n == 0 else rng.choice(["attable", "assis_ecran", "assis_parle"], p=[.62, .16, .22] if k > 1 else [.55, .45, 0.])]
            garder("terrasse", S.prendre("terrasse", P[j] + vers(L[j], -.03, 0.), L[j], Z[j], geste, seuil, {i, j}, (-.15, .55, .24), .30))
    # Étals : un ou deux clients devant, qui touchent aux fruits ou attendent
    for i in np.flatnonzero(nom == "etal"):
        if rng.random() > OCCUPES["etal"]:
            continue
        seuil, k = rng.uniform(.05, .95), int(rng.choice([1, 2], p=[.55, .45]))
        for n, z in enumerate(rng.permutation([-.55, .05, .60])[:k]):
            for loin in (.80, .86):
                if garder("etal", S.prendre("etal", P[i] + vers(L[i], loin, z + rng.normal(0, .05)), L[i] + np.pi + rng.normal(0, .08), Z[i], RANG["etal"] if n == 0 or rng.random() < .6 else RANG["hanche"], seuil, {i}, DEBOUT, .42)):
                    break
    return r, compte


def controler(S, h, M):
    """Relit les places écrites, avec d'autres outils que la pose : grille des bâtiments, chaussée, distance au meuble, sol sous les semelles."""
    p = np.c_[h["x"].astype("f8") + ORIGINE[0], ORIGINE[1] - h["y"].astype("f8")]
    bati = np.asarray(T.S.lire("bati")) > 0
    assis = np.isin(h["g"], [RANG[n] for n in ("assis", "assis_parle", "assis_ecran", "attable")])
    siege = np.isin(M[0], ["banc", "abribus", "chaise"])
    d = np.sqrt(((p[assis][:, None] - M[1][siege][None]) ** 2).sum(-1)).min(1) if assis.any() else np.zeros(1)
    devant = np.c_[np.cos(h["c"]), -np.sin(h["c"])]
    genoux = p + np.where(assis, .55, 0.)[:, None] * devant
    abri = M[1][M[0] == "abribus"]
    dalle = np.where(assis & (np.sqrt(((p[:, None] - abri[None]) ** 2).sum(-1)).min(1) < 1.3), DALLE, 0.) if len(abri) else 0.
    ecart = np.abs(S.sol(p + np.where(assis, .42, 0.)[:, None] * devant) + dalle - h["z"])
    voisin = shapely.STRtree(shapely.points(p)).query(shapely.points(p), "dwithin", .40)
    return {"assis_loin_d_un_siege": int((d > 1.15).sum()), "dans_un_batiment": int((bati[T.case(p)] | bati[T.case(genoux)]).sum()), "sur_la_chaussee": int((shapely.contains_xy(S.chaussee, *p.T) | shapely.contains_xy(S.chaussee, *genoux.T)).sum()),
            "semelles_au_sol_max_cm": round(100 * float(np.nanmax(ecart)), 1), "semelles_au_sol_p99_cm": round(100 * float(np.nanpercentile(ecart, 99)), 1), "deux_a_moins_de_40_cm": int((voisin[0] < voisin[1]).sum())}


def main():
    rng = np.random.default_rng(97)
    d, lignes, h = lire()
    h = h[h["g"] < RANG["etal"]]
    M = meubles()
    S = Salle(lignes, M)
    debout = np.c_[h["x"].astype("f8") + ORIGINE[0], ORIGINE[1] - h["y"].astype("f8")]
    cache = np.isin(np.arange(len(h)), S.buissons.query(shapely.points(debout), "intersects")[0])          # personne n'attend dans un buisson
    h, debout = h[~cache], debout[~cache]
    r, compte = placer(S, M, debout, rng)
    neuf, osm = np.array([(x - ORIGINE[0], ORIGINE[1] - y, z, c, g, s) for x, y, z, c, g, s, _ in r], H), np.array([x[-1] for x in r], bool)
    ecrire(d, np.concatenate([h, neuf[~osm]]))
    SORTIE_OSM.write_bytes(struct.pack("<4sII", b"TGEN", 1, osm.sum()) + neuf[osm].tobytes())
    h = np.concatenate([h, neuf])
    gestes = Counter(GESTES[g] for g in h["g"])
    rapport = {"arretes": len(h), "retires_des_buissons": int(cache.sum()), "sur_un_meuble_d_openstreetmap": int(osm.sum()), "places": dict(compte), "gestes": dict(gestes), "refus": {f"{a} : {b}": n for (a, b), n in sorted(S.refus.items())}, "controle": controler(S, h, M)}
    (RAPPORTS / "gens.json").write_text(json.dumps(rapport, indent=1, ensure_ascii=False), encoding="utf-8")
    print(json.dumps(rapport, ensure_ascii=False, indent=1))


if __name__ == "__main__":
    main()
