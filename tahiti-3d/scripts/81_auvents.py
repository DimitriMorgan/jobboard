"""Auvents et bandeaux d'enseigne au-dessus des trottoirs du centre-ville, comme sur les photos libres des rues de Papeete.

Déduit : quels immeubles en portent, leur forme et leur couleur. La façade qui borde un trottoir, sa longueur et la place disponible
jusqu'à la chaussée viennent des contours et des bords de rue de la BD carto. Aucun texte ni marque.
Sorties : produits/gltf/habillage/SM_auvents_*.glb, produits/gltf/habillage_auvents.json, docs/rapports/auvents.json
Usage : python scripts/81_auvents.py            après 78_rues.py ; quelques secondes
"""
import importlib
import json

import geopandas as gpd
import numpy as np
import shapely

from commun import PRODUITS, RAPPORTS
from maillage import Sol

R = importlib.import_module("78_rues")
B = importlib.import_module("33_batiments")
LONG_MIN, PROFOND = 4.5, 2.4                    # m
BETON = (150, 147, 138)
BANDEAUX = [((168, 166, 158), 7), ((150, 147, 138), 5), ((9, 38, 92), 2), ((10, 60, 34), 1.5), ((110, 14, 10), 1.5), ((150, 96, 8), 1), ((22, 22, 24), 1), ((14, 84, 104), 1)]
TOILES = [(8, 42, 104), (8, 62, 40), (104, 16, 12), (150, 140, 118), (160, 100, 14)]


def dalle(tas, a, b, n, bas, haut, large, avant, couleur, dessous):
    """Boîte accrochée au mur a-b, tournée vers n. bas et haut : altitudes au mur ; avant : baisse du bord extérieur (toile inclinée)."""
    t = (b - a) / np.hypot(*(b - a))
    A, B_ = a + n * large, b + n * large
    p = {k: np.r_[xy, z] for k, xy, z in (("a0", a, bas), ("b0", b, bas), ("a1", a, haut), ("b1", b, haut),
                                          ("A0", A, bas - avant), ("B0", B_, bas - avant), ("A1", A, haut - avant), ("B1", B_, haut - avant))}
    for cles, sens, c in ((("a1", "A1", "B1", "b1"), (0, 0, 1), couleur), (("a0", "b0", "B0", "A0"), (0, 0, -1), dessous), (("A0", "B0", "B1", "A1"), (*n, 0), couleur),
                          (("a0", "A0", "A1", "a1"), (*-t, 0), couleur), (("b0", "b1", "B1", "B0"), (*t, 0), couleur)):
        q = np.array([p[k] for k in cles])
        m = np.cross(q[1] - q[0], q[2] - q[0])
        m /= max(np.linalg.norm(m), 1e-9)
        tri = np.array([[0, 1, 2], [0, 2, 3]])
        if m @ np.array(sens) < 0:
            m, tri = -m, tri[:, ::-1]
        u = q[:, :2] @ t
        tas.ajouter("Muret", q, tri, np.tile(m, (4, 1)), np.c_[u - u.min(), 1. + q[:, 2] - q[:, 2].min()], (*c, 255))


def main():
    rng = np.random.default_rng(81)
    g = gpd.read_file(PRODUITS / "batiments.gpkg")
    g["zone"] = B.zoner(g).fillna("")
    rue = shapely.from_wkb((R.S.SORTIE / "chaussee.wkb").read_bytes())
    shapely.prepare(rue)
    arbre = shapely.STRtree(g.geometry.values)
    sol, tas, bilan = Sol(), R.Tas("auvents"), {"immeubles": 0, "auvents": 0, "toiles": 0, "metres": 0.}
    poids = np.array([p for _, p in BANDEAUX], "f8")
    for x in g[g.zone.str.startswith("UA") & (g.facade == "immeuble") & (g.surface_m2 > 80)].itertuples():
        if rng.uniform() > .72:
            continue
        toile, porte = rng.uniform() < .22, False
        rvb = TOILES[rng.integers(len(TOILES))] if toile else BANDEAUX[rng.choice(len(BANDEAUX), p=poids / poids.sum())][0]
        etage = ((x.z_rive if np.isfinite(x.z_rive or np.nan) else x.z_sol + x.hauteur) - x.z_sol) / x.etages_deduits
        z = x.z_sol + (min(etage, 3.7) if x.etages_deduits > 1 else min(etage - .45, 3.4))
        if z - x.z_sol < 2.5:
            continue
        c = shapely.get_coordinates(shapely.simplify(shapely.geometry.polygon.orient(x.geometry), .15).exterior)
        for a, b in zip(c[:-1], c[1:]):
            L = np.hypot(*(b - a))
            if L < LONG_MIN:
                continue
            n = np.array([b[1] - a[1], a[0] - b[0]]) / L
            m = (a + b) / 2
            d = shapely.distance(rue, shapely.points(m))
            if not 1.3 < d < 7 or shapely.distance(rue, shapely.points(m + n * 1.)) > d - .6:       # la rue doit être en face
                continue
            pied = sol(np.array([m + n * .6]))[0]
            if not abs(pied - x.z_sol) < .7:
                continue
            large = float(np.clip(d - .5, .8, PROFOND)) * (.75 if toile else 1)
            emprise = shapely.Polygon([a + n * .05, b + n * .05, b + n * large, a + n * large])
            if any(shapely.area(shapely.intersection(g.geometry.values[k], emprise)) > .3 for k in arbre.query(emprise, predicate="intersects")):
                continue
            if toile:
                dalle(tas, a, b, n, z - .05, z, large, .55, rvb, tuple(int(v * .6) for v in rvb))
            else:
                dalle(tas, a, b, n, z - .20, z, large, 0, BETON, BETON)
                dalle(tas, a + n * large, b + n * large, n, z - .30, z + .28, .07, 0, rvb, rvb)       # bandeau d'enseigne, sans texte
            bilan["toiles" if toile else "auvents"] += 1
            bilan["metres"] += L
            porte = True
        bilan["immeubles"] += porte
    bilan["metres"] = round(bilan["metres"])
    bilan["triangles"] = tas.ecrire()
    (RAPPORTS / "auvents.json").write_text(json.dumps(bilan, indent=1, ensure_ascii=False), encoding="utf-8")
    print(json.dumps(bilan, ensure_ascii=False))


if __name__ == "__main__":
    main()
