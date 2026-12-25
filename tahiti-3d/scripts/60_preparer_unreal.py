"""Range dans unreal/Content/Donnees ce que l'application lit au clic, et prépare la surface de la mer.

- usages.json, usages_osm.json : nom, usage et contour des bâtiments (script 35)
- data/produits/unreal/SM_Mer.glb, importé par 61_importer_unreal.py
Usage : python scripts/60_preparer_unreal.py
"""
import importlib
import shutil

import numpy as np
import shapely

import maillage as m
from commun import ORIGINE, PRODUITS, PROJET_UE

DONNEES_UE = PROJET_UE / "Content" / "Donnees"
TRAVAIL_UE = PRODUITS / "unreal"
MER_DEMI = 200_000          # m : la mer dépasse l'horizon visible à 3 000 m d'altitude (196 km)
MER_MAILLES = 90


def fosses():
    """Terre ferme sous le niveau de la mer : les deux rampes de la trémie du boulevard Pomare, à -1,9 m d'après le laser. Ni eau, ni bateau, ni fond marin."""
    axes = importlib.import_module("80_monuments").TREMIE
    return shapely.union_all([shapely.LineString(a).buffer(11, cap_style="flat") for a in axes])


def mer():
    """Plan au zéro NGPF, percé là où la terre passe dessous. Mailles fines près de la ville : un seul grand triangle fausserait la profondeur."""
    n = MER_MAILLES
    t = np.linspace(-1, 1, n + 1) ** 3 * MER_DEMI
    e, no = np.meshgrid(t, t)
    p = np.c_[e.ravel(), no.ravel(), np.zeros(e.size)]
    i, j = (a.ravel() for a in np.mgrid[:n, :n])
    a, b, c, d = i * (n + 1) + j, i * (n + 1) + j + 1, (i + 1) * (n + 1) + j + 1, (i + 1) * (n + 1) + j
    creux = shapely.affinity.translate(fosses(), -ORIGINE[0], -ORIGINE[1])
    carreaux = shapely.box(p[a, 0], p[a, 1], p[c, 0], p[c, 1])
    perce = shapely.intersects(carreaux, creux)
    morceaux = shapely.get_parts(shapely.constrained_delaunay_triangles(shapely.difference(carreaux[perce], creux)))
    q = shapely.get_coordinates(shapely.orient_polygons(shapely.get_parts(morceaux)))
    q = q.reshape(-1, 4, 2)[:, :3].reshape(-1, 2)
    a, b, c, d = a[~perce], b[~perce], c[~perce], d[~perce]
    tri = np.r_[np.c_[a, b, c], np.c_[a, c, d], len(p) + np.arange(len(q)).reshape(-1, 3)]
    p = np.r_[p, np.c_[q, np.zeros(len(q))]]
    m.ecrire_glb(TRAVAIL_UE / "SM_Mer.glb", [{
        "nom": "Mer", "sommets": m.vers_gltf(p), "triangles": tri, "normales": m.vers_gltf(np.tile([0., 0, 1], (len(p), 1))),
        "uv": p[:, :2] / 1000}])


def main():
    DONNEES_UE.mkdir(parents=True, exist_ok=True)
    for f in ("usages.json", "usages_osm.json"):
        shutil.copy(TRAVAIL_UE / f, DONNEES_UE / f)
    mer()
    print(f"{sum(f.stat().st_size for f in DONNEES_UE.iterdir()) / 1e6:.1f} Mo dans {DONNEES_UE}")


if __name__ == "__main__":
    main()
