"""Textures du sol et des toits pour Unreal, à 50 cm, d'après 36_sol.py et 37_couleurs.py.

Dans data/produits/unreal/sol :
- T_Sol_Couleur.png  lumière réfléchie par le sol, sans arbres, sans toits, sans voitures.
- T_Sol_Masques.png  rouge : distance au bord de chaussée (0,5 = le bord, 16 m d'amplitude, clair = dans la rue) ;
                     vert : herbe ; bleu : marquage au sol vu par le laser.
- T_Toits.png        couleur de chaque toit, avec le détail laser (lanterneaux, panneaux, joints).
- T_Canopee_D/N.png  grain et relief d'un vrai morceau de forêt au LiDAR, raccordable, pour les versants lointains.
"""
import importlib
import json

import numpy as np
from PIL import Image
from scipy import ndimage as ndi

from commun import PRODUITS

S, C = importlib.import_module("36_sol"), importlib.import_module("37_couleurs")
N = S.N
SORTIE = PRODUITS / "unreal" / "sol"
AMPLITUDE = 16.0                    # m
MARGE_TOIT = 4                      # mailles : la couleur déborde un peu, sinon le bord du toit prend celle du voisin
COTE_FORET = 512                    # mailles de 50 cm, soit 256 m


def srgb(c):
    c = np.clip(c, 0, 1)
    return (np.where(c <= .0031308, c * 12.92, 1.055 * c ** (1 / 2.4) - .055) * 255).round().astype("u1")


def ecrire(nom, a):
    SORTIE.mkdir(parents=True, exist_ok=True)
    Image.fromarray(a).save(SORTIE / f"{nom}.png", compress_level=1)
    print(nom, a.shape, flush=True)


def masques():
    r, b, h = np.array(S.lire("routes")), np.array(S.lire("brillance_sol")), np.nan_to_num(np.array(S.lire("hauteur")))
    rue = r >= 2
    d = (ndi.distance_transform_edt(rue) - ndi.distance_transform_edt(~rue)).astype("f4") * S.PAS
    d = ndi.gaussian_filter(d, 1.6)             # efface les marches d'escalier de la trame
    plein = C.boucher(b, rue & np.isfinite(b) & (h < .4), (1, 3))
    alentour = C.flouter(np.where(rue, plein, 0).astype("f4"), 12) / np.maximum(C.flouter(rue.astype("f4"), 12), 1e-3)
    blanc = np.where(rue & (d > .3), np.clip((plein / np.maximum(alentour, 200) - 1.12) / .45, 0, 1), 0)
    S.garder("peinture", blanc.astype("f4"))
    c = np.array(S.lire("couleur_sol"), "f4")
    vert = np.clip((c[..., 1] / np.maximum(c[..., 0], .005) - .98) / .25, 0, 1) * (~rue)
    ecrire("T_Sol_Masques", np.dstack([((np.clip(d / AMPLITUDE + .5, 0, 1)) * 255).round(), ndi.gaussian_filter(vert, 1.5) * 255, blanc * 255]).astype("u1"))


def couleur():
    c = np.array(S.lire("couleur_sol"), "f4")
    sous_l_eau = np.clip(-S.relief() / .3, 0, 1)[..., None]              # fond du lagon, sans l'eau : 39_lagon.py
    c = c * (1 - sous_l_eau) + np.array(S.lire("fond"), "f4") * sous_l_eau
    ecrire("T_Sol_Couleur", srgb(c))


def toits():
    bati = np.array(S.lire("bati"))
    d = np.array(S.lire("brillance_dessus"))
    table = json.loads((PRODUITS / "toits_couleur.json").read_text(encoding="utf-8"))
    rvb = np.array([[.3, .29, .27]] + [v["rvb"] for v in table.values()], "f4")
    laser = np.array([1400.] + [v["laser"] for v in table.values()], "f4")
    dans = bati > 0
    i = ndi.distance_transform_edt(~dans, return_distances=True, return_indices=True)
    pres, ij = i[0] <= MARGE_TOIT, i[1]
    b = bati[ij[0], ij[1]]
    bon = dans & np.isfinite(d)
    plein = C.boucher(d, bon, (1, 3))
    m = np.clip(plein[ij[0], ij[1]] / np.maximum(laser[b], 150), .35, 1.7)
    m = ndi.median_filter(m, 3)                 # un point laser isolé n'est pas un détail du toit
    c = rvb[b] * m[..., None]
    c[~pres] = rvb[0]
    ecrire("T_Toits", srgb(np.clip(c, .015, .8)))


def canopee():
    """Le carré de forêt le plus dense du pilote, rendu raccordable par fondu de ses bords."""
    a, h = np.array(S.lire("arbres")), np.array(S.lire("hauteur"))
    p = a[:N // 64 * 64, :N // 64 * 64].reshape(N // 64, 64, N // 64, 64).mean((1, 3))
    k = COTE_FORET // 64 + 2
    dense = ndi.uniform_filter(p, k, origin=-(k // 2) + (k % 2 == 0), mode="constant")
    i, j = np.unravel_index(dense.argmax(), dense.shape)
    i, j = min(i * 64, N - k * 64), min(j * 64, N - k * 64)
    n, g = COTE_FORET, 128
    z = h[i:i + n + g, j:j + n + g]
    w = np.isfinite(z)
    z = np.where(w, z, ndi.gaussian_filter(np.nan_to_num(z), 3) / np.maximum(ndi.gaussian_filter(w.astype("f4"), 3), 1e-3))
    z = ndi.gaussian_filter(z, 1.0) - ndi.gaussian_filter(z, 60)
    f = np.clip(np.arange(g) / (g - 1), 0, 1)
    f = np.sqrt(f)
    q = z[:, :n].copy()
    q[:, :g] = q[:, :g] * f + z[:, n:] * np.sqrt(1 - f ** 2)
    r = q[:n].copy()
    r[:g] = r[:g] * f[:, None] + q[n:] * np.sqrt(1 - f ** 2)[:, None]
    r = ndi.zoom(np.pad(r, 8, mode="wrap"), 2, order=3)[16:-16, 16:-16]
    dx, dy = np.gradient(np.pad(r, 2, mode="wrap"), S.PAS / 2)[::-1]
    dx, dy = (np.clip(v[2:-2, 2:-2], -2.5, 2.5) for v in (dx, dy))
    v = np.dstack([-dx, -dy, np.ones_like(dx)])
    v /= np.linalg.norm(v, axis=-1, keepdims=True)
    ecrire("T_Canopee_N", ((v * .5 + .5) * 255).round().astype("u1"))
    # Le creux entre deux couronnes reçoit moins de lumière
    ombre = np.clip(.5 + .22 * (r - ndi.gaussian_filter(r, 8, mode="wrap")) / r.std(), .12, .95)
    ombre *= .5 / ombre.mean()
    ecrire("T_Canopee_D", np.repeat((np.clip(ombre, 0, 1) * 255).round().astype("u1")[..., None], 3, -1))
    print(f"forêt prise en est {S.CARRE_X0 + j * S.PAS:.0f}, nord {S.CARRE_Y0 + S.CARRE - i * S.PAS:.0f}, couverte à {100 * dense.max():.0f} %")


if __name__ == "__main__":
    import sys
    for f in sys.argv[1:] or ("couleur", "masques", "toits", "canopee"):
        globals()[f]()
