"""Version allégée de la maquette, pour la regarder dans un navigateur (apercu/index.html).

Mêmes sources et mêmes calculs que les tuiles d'Unreal, avec une erreur admise plus grande : 80 cm sur le
terrain du pilote au lieu de 10. Les bâtiments sont complets. La couleur du sol vient de Sentinel-2 (10 m).
Sorties, dans data/produits/apercu : terrain.bin, horizon.bin, batiments.bin, batiments_osm.bin (compressés
en gzip), sol_pilote.jpg, sol_horizon.jpg, attributs.json, attributs_osm.json, index.html
"""
import gzip
import importlib
import json
import shutil

import numpy as np
import rasterio
from PIL import Image
from rasterio.transform import from_origin
from rasterio.warp import Resampling, reproject

import maillage as m
from commun import (BRUT, CARRE, CARRE_X0, CARRE_Y0, CRS_TRAVAIL, HORIZON_NX, HORIZON_NY, HORIZON_X0, HORIZON_Y0,
                    ORIGINE, PAS_H, PRODUITS, RACINE)

SORTIE = PRODUITS / "apercu"
ERREUR = 0.8                    # m, terrain du pilote
ERREUR_LOIN = (15.0, 25.0)       # m, relief de l'horizon
FOND = -60                      # m : l'horizon s'arrête à cette profondeur, la mer cache la suite
PAS_XY, PAS_Z = 1 / 15, 0.05    # m : arrondi des sommets du pilote et des bâtiments
PAS_XY_H, PAS_Z_H = 2.0, 0.1


def ecrire(nom, p, t, couleur=None):
    """Entête (nombre de sommets, de triangles, octets par sommet en plus), x, y en u2, z en i2, indices en u4.
    Chaque axe est rangé à part et par différences : gzip compresse bien mieux."""
    ordre = np.full(len(p), -1)
    u, i = np.unique(t, return_index=True)
    ordre[u[np.argsort(i)]] = np.arange(len(u))
    q = np.empty((len(u), 3), "i4")
    q[ordre[u]] = p[u]
    t = ordre[t].astype("i4")
    d = np.diff(q, axis=0, prepend=np.zeros((1, 3), "i4")).astype("<i2")
    blocs = [np.array([len(q), len(t), 0 if couleur is None else 1], "<u4"), d.T.copy(), np.diff(t.ravel(), prepend=0).astype("<i4")]
    if couleur is not None:
        c = np.empty(len(u), "u1")
        c[ordre[u]] = couleur[u]
        blocs.append(c)
    b = gzip.compress(b"".join(x.tobytes() for x in blocs), 9)
    (SORTIE / nom).write_bytes(b)
    print(nom, f"{len(q)} sommets, {len(t)} triangles, {len(b) / 1e6:.1f} Mo", flush=True)


def reunir(morceaux, x0, y0, pas_xy, pas_z):
    """Sommets arrondis et fusionnés entre tuiles."""
    base = np.cumsum([0] + [len(p) for p, _, _ in morceaux])
    p = np.concatenate([p for p, _, _ in morceaux])
    q = np.rint(np.c_[(p[:, 0] - x0) / pas_xy, (p[:, 1] - y0) / pas_xy, p[:, 2] / pas_z]).astype("i4")
    q[:, :2] = np.clip(q[:, :2], 0, 65535)
    c = np.concatenate([c for _, _, c in morceaux])
    u, i = np.unique(np.c_[q, c], axis=0, return_inverse=True)
    t = i.ravel()[np.concatenate([t + b for (_, t, _), b in zip(morceaux, base)])]
    t = t[(t[:, 0] != t[:, 1]) & (t[:, 1] != t[:, 2]) & (t[:, 0] != t[:, 2])]
    return u[:, :3], t, u[:, 3]


def terrain():
    T = importlib.import_module("32_terrain_gltf")
    recus = []
    T.ERREUR_PILOTE, T.ERREUR_HORIZON_TERRE, T.ERREUR_HORIZON_MER = ERREUR, ERREUR_LOIN, 0.3
    T.ecrire = lambda d, nom, c, p, t, s, n, uv=None: recus.append((p, t, np.asarray(s).astype(int)))
    z = T.lire("relief_pilote.tif")
    T.pilote(z, T.lire("relief_pilote_source.tif"))
    ecrire("terrain.bin", *reunir(recus, CARRE_X0, CARRE_Y0, PAS_XY, PAS_Z))
    recus.clear()
    T.horizon(z)
    haut = [(p, t[(p[t, 2] > FOND).any(1)], s) for p, t, s in recus]
    haut = [(np.c_[p[:, :2], np.maximum(p[:, 2], FOND - 40)], t, s) for p, t, s in haut if len(t)]
    ecrire("horizon.bin", *reunir(haut, HORIZON_X0, HORIZON_Y0, PAS_XY_H, PAS_Z_H))


def batiments(prefixe, sortie, attributs):
    P = importlib.import_module("34_precision")
    morceaux = []
    for t in json.loads((PRODUITS / "gltf" / "batiments.json").read_text(encoding="utf-8"))["tuiles"]:
        if t["fichier"].startswith(prefixe + "/"):
            for p, tri, code in P.lire_glb(PRODUITS / "gltf" / t["fichier"]):
                morceaux.append((p + [t["est"], t["nord"], 0], tri.astype("i8"), code // 60))
    ecrire(sortie, *reunir(morceaux, CARRE_X0, CARRE_Y0, PAS_XY, PAS_Z))
    shutil.copy(PRODUITS / "unreal" / f"{prefixe}.json", SORTIE / attributs)


PHOTO_PILOTE = (CARRE_X0, CARRE_Y0 + CARRE, 1024, 1024, CARRE / 1024)
PHOTO_HORIZON = (HORIZON_X0, HORIZON_Y0 + HORIZON_NY * PAS_H, 4096, 2048, HORIZON_NX * PAS_H / 4096)


def photo(x0, y1, largeur, hauteur, pas):
    """Rouge, vert, bleu de Sentinel-2 (20/07/2025), en dix-millièmes de lumière réfléchie par le sol."""
    r = []
    for b in ("B04", "B03", "B02"):
        with rasterio.open(BRUT / "sentinel2_20250720" / f"{b}.tif") as s:
            a = np.zeros((hauteur, largeur), "f4")
            reproject(rasterio.band(s, 1), a, dst_transform=from_origin(x0, y1, pas, pas), dst_crs=CRS_TRAVAIL,
                      resampling=Resampling.cubic if pas <= 10 else Resampling.average)
        r.append(a)
    return np.stack(r, -1)


def sol(nom, cadre):
    """Couleurs naturelles éclaircies pour l'écran."""
    r = np.sqrt(np.clip((photo(*cadre) - (0, 30, 120)) / 2300, 0, 1))
    Image.fromarray((r * 255).astype("u1")).save(SORTIE / nom, quality=86)


if __name__ == "__main__":
    SORTIE.mkdir(parents=True, exist_ok=True)
    batiments("batiments", "batiments.bin", "attributs.json")
    batiments("batiments_osm", "batiments_osm.bin", "attributs_osm.json")
    terrain()
    sol("sol_pilote.jpg", PHOTO_PILOTE)
    sol("sol_horizon.jpg", PHOTO_HORIZON)
    (SORTIE / "scene.json").write_text(json.dumps({"origine": ORIGINE, "carre": [CARRE_X0, CARRE_Y0, CARRE], "pas": [PAS_XY, PAS_Z],
        "horizon": [HORIZON_X0, HORIZON_Y0, HORIZON_NX * PAS_H, HORIZON_NY * PAS_H], "pas_horizon": [PAS_XY_H, PAS_Z_H]}), encoding="utf-8")
    octets = sum(f.stat().st_size for f in SORTIE.iterdir() if f.name != "index.html")
    page = (RACINE / "apercu" / "index.html").read_text(encoding="utf-8").replace("/*OCTETS*/1", str(octets))
    (SORTIE / "index.html").write_text(page, encoding="utf-8")
    print(octets / 1e6, "Mo")
