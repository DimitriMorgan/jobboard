"""Lampadaires, bancs et bornes à la place que leur donne OpenStreetMap (© contributeurs OpenStreetMap, ODbL, via Overture Maps).

Rangés dans leur propre fichier : rien d'OpenStreetMap n'entre dans les tables tirées de la BD carto. Un objet déjà posé tout près par 79_mobilier.py
n'est pas doublé. Place : OpenStreetMap. Modèle : le même que pour le mobilier déduit. Sens : déduit (le banc regarde la mer). Les feux tricolores : 96_feux.py.
Sorties : Donnees/instances_osm.bin, docs/rapports/mobilier_osm.json. À lancer après 79_mobilier.py.
Usage : python scripts/83_mobilier_osm.py
"""
import importlib
import json

import geopandas as gpd
import numpy as np
import shapely
from scipy.spatial import cKDTree

from commun import CARRE, CARRE_X0, CARRE_Y0, CRS_TRAVAIL, ORIGINE, RAPPORTS, TRAVAIL
from maillage import Sol

S, P, R = (importlib.import_module(x) for x in ("36_sol", "76_planter", "78_rues"))
CLASSES = {"traffic_signals": "feu_tricolore", "street_lamp": "lampadaire", "bench": "banc", "bollard": "borne"}
ECART = {"feu_tricolore": 3., "lampadaire": 9., "banc": 2.5, "borne": .8}      # m : en dessous, c'est le même objet
MODELES = ["lampadaire", "lanterne_double", "banc", "borne"]


def releves():
    """Points d'OpenStreetMap dans le carré, sans doublons : {modèle: n x 2}."""
    g = gpd.read_file(TRAVAIL / "overture.gpkg", layer="equipements").to_crs(CRS_TRAVAIL)
    g = g[g.intersects(S.CARRE_BOITE.buffer(-10))]
    r = {}
    for classe, nom in CLASSES.items():
        garde = []
        for p in shapely.get_coordinates(shapely.centroid(g[g["class"] == classe].geometry.values)):
            if all(np.hypot(*(p - q)) > ECART[nom] * .5 for q in garde):
                garde.append(p)
        r[nom] = np.array(garde).reshape(-1, 2)
    return r


def lampes(deja):
    """Lampadaires d'OpenStreetMap, loin de ceux que 79_mobilier.py a posés, et la direction de la rue la plus proche."""
    p = releves()["lampadaire"]
    p = p[cKDTree(deja).query(p)[0] > ECART["lampadaire"]]
    axe = np.concatenate([q for _, q, *_ in R.troncons()])
    v = axe[cKDTree(axe).query(p)[1]] - p
    return p, v / np.maximum(np.hypot(*v.T), 1e-6)[:, None]


def main():
    sol, table, bilan = Sol(), [], {}
    bati = np.array(S.lire("bati")) > 0

    ranger = R.HorsRue()

    def poser(nom, p, cap):
        p = ranger(p, .45)
        if p is None:
            return
        i, j = int((CARRE_Y0 + CARRE - p[1]) * 2), int((p[0] - CARRE_X0) * 2)
        if bati[i, j]:                                                             # un point posé à la main peut tomber dans un mur
            return
        table.append((MODELES.index(nom), 100 * (p[0] - ORIGINE[0]), 100 * (ORIGINE[1] - p[1]), 100 * sol(np.array([p]))[0], -np.degrees(cap), 1., 1., .5))
        bilan[nom] = bilan.get(nom, 0) + 1

    o = releves()
    pomare = R.pomare()
    for x, v in zip(*lampes(np.load(S.SORTIE / "mobilier.npz")["lampes"])):
        poser("lanterne_double" if pomare.contains(shapely.Point(x)) else "lampadaire", x, np.arctan2(v[1], v[0]))
    mer = shapely.union_all(shapely.force_2d(S.couche("rivage").geometry.values))
    for x in o["banc"]:
        v = np.diff(shapely.get_coordinates(shapely.shortest_line(shapely.Point(x), mer)), axis=0)[0]
        poser("banc", x, np.arctan2(v[1], v[0]) + np.pi / 2)
    for x in o["borne"]:
        poser("borne", x, 0.)
    t = np.zeros(len(table), P.T_INSTANCE)
    for i, c in enumerate(P.T_INSTANCE.names):
        t[c] = np.array(table)[:, i]
    assert all(np.isfinite(t[c]).all() for c in ("x", "y", "z")), "objet hors du relief"
    P.ecrire_instances("osm", [(f"Objets/SM_{n}", 2500.) for n in MODELES], t)
    bilan["dans_la_chaussee"] = dict(ranger.compte)
    bilan["source"] = "© contributeurs OpenStreetMap, ODbL, via Overture Maps"
    (RAPPORTS / "mobilier_osm.json").write_text(json.dumps(bilan, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
    print(json.dumps(bilan, ensure_ascii=False))


if __name__ == "__main__":
    main()
