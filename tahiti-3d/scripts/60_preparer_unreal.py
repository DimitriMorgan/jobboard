"""Range dans unreal/Content/Donnees ce que l'application lit au clic, et prépare la surface de la mer.

- usages.json, usages_osm.json : nom, usage et contour des bâtiments (script 35)
- data/produits/unreal/SM_Mer.glb, importé par 61_importer_unreal.py
Usage : python scripts/60_preparer_unreal.py
"""
import shutil

import numpy as np

import maillage as m
from commun import PRODUITS, PROJET_UE

DONNEES_UE = PROJET_UE / "Content" / "Donnees"
TRAVAIL_UE = PRODUITS / "unreal"
MER_DEMI = 200_000          # m : la mer dépasse l'horizon visible à 3 000 m d'altitude (196 km)
MER_MAILLES = 90


def mer():
    """Plan au zéro NGPF. Mailles fines près de la ville : un seul grand triangle fausserait la profondeur."""
    n = MER_MAILLES
    t = np.linspace(-1, 1, n + 1) ** 3 * MER_DEMI
    e, no = np.meshgrid(t, t)
    p = np.c_[e.ravel(), no.ravel(), np.zeros(e.size)]
    i, j = (a.ravel() for a in np.mgrid[:n, :n])
    a, b, c, d = i * (n + 1) + j, i * (n + 1) + j + 1, (i + 1) * (n + 1) + j + 1, (i + 1) * (n + 1) + j
    tri = np.r_[np.c_[a, b, c], np.c_[a, c, d]]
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
