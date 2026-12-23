"""Range dans unreal/Content/Donnees ce que l'application lit au clic, et prépare les textures et la mer.

- usages.json, usages_osm.json : nom, usage et contour des bâtiments (script 35)
- data/produits/unreal/ : sol_pilote.png, sol_horizon.png (Sentinel-2) et SM_Mer.glb, importés par 61_importer_unreal.py
Usage : python scripts/60_preparer_unreal.py
"""
import shutil
from importlib import import_module

import numpy as np
from PIL import Image

import maillage as m
from commun import PRODUITS, RACINE

DONNEES_UE = RACINE / "unreal" / "Content" / "Donnees"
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


def photo_du_sol(nom, cadre):
    """Lumière réellement réfléchie par le sol, sans retouche : c'est Unreal qui éclaire."""
    r = np.clip(import_module("50_apercu_web").photo(*cadre) / 10000, 0, 1)
    s = np.where(r <= .0031308, r * 12.92, 1.055 * r ** (1 / 2.4) - .055)       # codage sRGB du PNG
    Image.fromarray((s * 255).round().astype("u1")).save(TRAVAIL_UE / nom)


def main():
    shutil.rmtree(DONNEES_UE, ignore_errors=True)
    DONNEES_UE.mkdir(parents=True)
    for f in ("usages.json", "usages_osm.json"):
        shutil.copy(TRAVAIL_UE / f, DONNEES_UE / f)
    apercu = import_module("50_apercu_web")
    photo_du_sol("sol_pilote.png", apercu.PHOTO_PILOTE)
    photo_du_sol("sol_horizon.png", apercu.PHOTO_HORIZON)
    mer()
    print(f"{sum(f.stat().st_size for f in DONNEES_UE.iterdir()) / 1e6:.1f} Mo dans {DONNEES_UE}")


if __name__ == "__main__":
    main()
