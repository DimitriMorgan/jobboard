"""Convertit les semis LiDAR du SHOM (.7z de texte) en .laz, 10 fois plus légers et bien plus rapides.

Produit data/travail/lidar/{sol,sursol}/XXXX_YYYY.laz, une dalle de 1 km par fichier, nommée par
son coin nord-ouest en km. Classes SHOM conservées : 101 sol, 103 petits fonds, 104 grands fonds,
22 sursol. Seul le texte extrait est effacé, les archives restent.
"""
import re
import shutil
from concurrent.futures import ProcessPoolExecutor

import laspy
import numpy as np
import pandas as pd
import py7zr
from pyproj import CRS

from commun import BRUT, CRS_TRAVAIL, LIDAR, TRAVAIL

NOM = re.compile(r"_(\d{4}_\d{4})_PTS(-SurSol)?_")


def convertir(xyz, laz):
    d = pd.read_csv(xyz, sep=r"\s+", header=None, names=["x", "y", "z", "classe", "temps", "intensite"],
                    dtype={"classe": "uint8"}, engine="c")
    if d[["x", "y", "z"]].isna().any().any():
        raise ValueError(f"{xyz.name} : lignes illisibles")
    h = laspy.LasHeader(point_format=6, version="1.4")
    h.offsets, h.scales = np.floor(d[["x", "y", "z"]].min().to_numpy()), [0.01] * 3
    h.add_crs(CRS.from_user_input(CRS_TRAVAIL))
    las = laspy.LasData(h)
    las.x, las.y, las.z = d.x, d.y, d.z
    las.classification = d.classe
    las.intensity = d.intensite.clip(0, 65535).astype("uint16")
    # Readme SHOM : temps GPS = valeur + 11e8. Le LAS stocke le temps GPS - 1e9. 99999999 = inconnu.
    las.gps_time = np.where(d.temps == 99999999, 0.0, d.temps + 1e8)
    laz.parent.mkdir(parents=True, exist_ok=True)
    part = laz.with_suffix(".part.laz")
    las.write(part)
    part.rename(laz)
    return f"{laz.parent.name}/{laz.name} : {len(d)} points"


def main():
    tmp = TRAVAIL / "tmp_shom"
    for archive in sorted((BRUT / "shom").glob("*.7z")):
        with py7zr.SevenZipFile(archive) as z:
            voulus = {}
            for n in z.getnames():
                m = NOM.search(n)
                if m and n.endswith(".xyz"):
                    laz = LIDAR / ("sursol" if m[2] else "sol") / f"{m[1]}.laz"
                    if not laz.exists():
                        voulus[n] = laz
            if not voulus:
                print(archive.name, ": déjà converti")
                continue
            print(archive.name, ":", len(voulus), "semis", flush=True)
            z.extract(tmp, targets=list(voulus))
        with ProcessPoolExecutor(3) as ex:
            for r in ex.map(convertir, [tmp / n for n in voulus], voulus.values()):
                print("  ", r, flush=True)
        shutil.rmtree(tmp)


if __name__ == "__main__":
    main()
