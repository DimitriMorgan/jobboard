"""Couleur de l'eau et du fond du lagon, d'après Sentinel-2 (10 m) et la profondeur mesurée au laser.

Modèle (Maritorena et al., 1994) : vu du ciel, R(z) = R_large + (A - R_large) * exp(-g * z)
  R_large : l'eau du grand large, sans fond ; A : le fond, sans eau ; g : affaiblissement aller et retour, par mètre.
0. eau_propre() : R_large n'est pas le même partout, la rade est plus chargée. Mesuré là où le fond ne se voit plus.
1. regler()   : g et R_large pour le rouge, le vert et le bleu, sur les pixels mesurés.
2. fond()     : A en chaque point, entre sable et corail. Le détail sous 10 m vient du relief : une bosse est un corail.
                C'est une déduction, pas une mesure ; sous 8 m de fond le satellite ne voit plus assez, et A est estimé.
3. houle()    : part de la houle qui arrive en chaque point, arrêtée par le récif.
4. ecume()    : écume vue par le satellite sur le récif le 20/07/2025.
Sorties : travail/sol/fond.npy (50 cm), produits/unreal/sol/T_Horizon_Fond.png (repris par 41_montagnes.py), produits/unreal/mer/T_Mer_{Pilote,Large}.png
          (rouge houle, vert écume, bleu profondeur) et T_Eau_* (couleur propre de l'eau, x 8), docs/rapports/lagon.json.
"""
import importlib
import json
import time

import numpy as np
import rasterio
from numba import njit, prange
from PIL import Image
from rasterio.transform import from_origin
from rasterio.warp import Resampling, reproject
from scipy import ndimage as ndi

from commun import (BRUT, CARRE, CARRE_X0, CARRE_Y0, CRS_TRAVAIL, HORIZON_NX, HORIZON_NY, HORIZON_X0, HORIZON_Y0, PAS_H,
                    PRODUITS, RAPPORTS)

S, A = importlib.import_module("36_sol"), importlib.import_module("50_apercu_web")
SORTIE = PRODUITS / "unreal"
LARGE = (HORIZON_X0, HORIZON_Y0 + HORIZON_NY * PAS_H, 4096, 2048, HORIZON_NX * PAS_H / 4096)      # ouest, nord, largeur, hauteur, pas
PILOTE = (CARRE_X0, CARRE_Y0 + CARRE, 2048, 2048, CARRE / 2048)
VISIBLE = 8.0               # m : au-delà, le fond est estimé
PROFONDEUR = 40.0           # m : amplitude du canal bleu


def bande(nom, cadre):
    x0, y1, l, h, pas = cadre
    a = np.zeros((h, l), "f4")
    with rasterio.open(BRUT / "sentinel2_20250720" / f"{nom}.tif") as s:
        reproject(rasterio.band(s, 1), a, dst_transform=from_origin(x0, y1, pas, pas), dst_crs=CRS_TRAVAIL, num_threads=8,
                  resampling=Resampling.cubic if pas <= 10 else Resampling.average)
    return a / 1e4


def relief(cadre, fichier="relief_horizon.tif"):
    x0, y1, l, h, pas = cadre
    a = np.full((h, l), np.nan, "f4")
    with rasterio.open(PRODUITS / fichier) as s:
        reproject(rasterio.band(s, 1), a, dst_transform=from_origin(x0, y1, pas, pas), dst_crs=CRS_TRAVAIL, num_threads=8,
                  resampling=Resampling.average if pas > s.res[0] else Resampling.bilinear, dst_nodata=np.nan)
    return a


def quantile(x, y, q, tours=60):
    """Droite y = a + b x laissant une part q des points dessous. 60 000 points tirés au sort suffisent."""
    k = np.random.default_rng(0).permutation(len(x))[:60000]
    x, y = x[k], y[k]
    X = np.c_[np.ones(len(x)), x]
    c = np.linalg.lstsq(X, y, rcond=None)[0]
    for _ in range(tours):
        e = y - X @ c
        w = np.where(e > 0, q, 1 - q) / np.maximum(np.abs(e), 1e-3)
        c = np.linalg.solve((X * w[:, None]).T @ X, (X * w[:, None]).T @ y)
    return c


def regler():
    cadre = (HORIZON_X0, HORIZON_Y0 + HORIZON_NY * PAS_H, int(HORIZON_NX * PAS_H / 10), int(HORIZON_NY * PAS_H / 10), 10)
    r = np.dstack([bande(b, cadre) for b in ("B04", "B03", "B02")])
    nir, p = bande("B08", cadre), -relief(cadre)
    calme = nir < .03                                              # ni écume, ni bateau, ni terre dans le pixel
    plat = ndi.maximum_filter(p, 3) - ndi.minimum_filter(p, 3) < .8
    large = np.median(r[(p > 200) & calme], 0)
    bilan = {"r_large": [round(float(v), 4) for v in large], "g_par_metre": [], "sable": [], "corail": [], "pixels": []}
    for c in (1, 2):
        k = calme & plat & (p > 1.5) & (p < 14) & (r[..., c] > large[c] + .002)
        clair, sombre = (quantile(p[k], np.log(r[..., c][k] - large[c]), q) for q in (.92, .15))
        bilan["g_par_metre"].append(round(float(-clair[1]), 4))
        bilan["sable"].append(round(float(np.exp(clair[0]) + large[c]), 4))
        bilan["corail"].append(round(float(np.exp(sombre[0]) + large[c]), 4))
        bilan["pixels"].append(int(k.sum()))
    # Le rouge s'éteint en 3 m, et les fonds de moins d'un mètre sont plus sombres que les bancs de sable plus creux : une droite
    # sur la profondeur seule mélangerait les deux. On compare donc le rouge au fond déjà retrouvé par le vert, au même endroit.
    vert = large[1] + (r[..., 1] - large[1]) * np.exp(bilan["g_par_metre"][0] * np.clip(p, 0, 14))
    k = calme & plat & (p > .8) & (p < 3.5) & (r[..., 0] > large[0] + .004) & (vert > .15)
    a, g = quantile(p[k], np.log((r[..., 0][k] - large[0]) / vert[k]), .5)
    bilan["g_par_metre"].insert(0, round(float(-g), 4))
    bilan["sable"].insert(0, round(float(np.exp(a) * bilan["sable"][0]), 4))
    bilan["corail"].insert(0, round(float(np.exp(a) * bilan["corail"][0]), 4))
    bilan["pixels"].insert(0, int(k.sum()))
    return bilan


def eau_propre(cadre, p, b):
    """Couleur de l'eau elle-même : là où le fond ne se voit plus, c'est ce que voit le satellite. Ailleurs, celle de l'eau profonde voisine."""
    g, sable = np.array(b["g_par_metre"], "f4"), np.array(b["sable"], "f4")
    r = np.dstack([bande(k, cadre) for k in ("B04", "B03", "B02")])
    reste = np.exp(-g[1] * np.clip(p, 0, 60))
    k = (reste * sable[1] < .012) & (bande("B08", cadre) < .02) & (p < 900)
    w = ndi.binary_erosion(k, iterations=max(1, int(20 / cadre[4]))).astype("f4")
    haut, bas = np.zeros(r.shape, "f4"), np.zeros(p.shape, "f4")
    for sigma, poids in ((60, 1), (250, .01), (1500, 1e-5)):           # m : le plus proche l'emporte
        n = max(1, int(sigma / cadre[4] / 4))
        d = ndi.gaussian_filter(w[::n, ::n], sigma / cadre[4] / n)
        for c in range(3):
            v = ndi.gaussian_filter((np.maximum(r[..., c], .0001) * w)[::n, ::n], sigma / cadre[4] / n)
            haut[..., c] += poids * agrandir(v, p.shape)
        bas += poids * agrandir(d, p.shape)
    large = np.array(b["r_large"], "f4")
    return (haut + 1e-8 * large) / (bas + 1e-8)[..., None]


def agrandir(a, forme):
    y, x = (np.linspace(0, n - 1, m, dtype="f4") for n, m in zip(a.shape, forme))
    return ndi.map_coordinates(a, np.meshgrid(y, x, indexing="ij"), order=1).astype("f4")


def fond(photo, p, b, large):
    """Part de sable, d'après le vert et le bleu : le rouge ne remonte pas. Renvoie la couleur du fond."""
    g, sable, corail = (np.array(b[k], "f4") for k in ("g_par_metre", "sable", "corail"))
    z = np.clip(p, 0, VISIBLE)[..., None]
    a = large + (photo - large) * np.exp(g * z)
    s = ((a - corail) / (sable - corail))[..., 1:].mean(-1)
    s = np.clip(s, 0, 1)
    vu = np.clip((VISIBLE - p) / 3, 0, 1)
    return s * vu + (1 - vu) * .35


@njit(parallel=True, cache=True)
def _propager(p, pente, pas):
    """La houle vient du haut de l'image, décalée de « pente » mailles par ligne. Un haut-fond l'use en quelques dizaines de mètres."""
    h, l = p.shape
    e, casse = np.ones((h, l), "f4"), np.zeros((h, l), "f4")
    for i in range(1, h):
        for j in prange(l):
            x = min(max(j - pente, 0), l - 1.001)
            k = int(x)
            f = x - k
            amont = e[i - 1, k] * (1 - f) + e[i - 1, k + 1] * f
            # s'étale un peu sur les côtés : la houle contourne les pointes
            amont = .94 * amont + .03 * (e[i - 1, max(k - 2, 0)] + e[i - 1, min(k + 2, l - 1)])
            q = p[i, j]
            if q <= 0:
                e[i, j] = 0
            else:
                e[i, j] = amont * np.exp(-pas / 25 * min(max((3.0 - q) / 2.5, 0), 1))
            casse[i, j] = amont - e[i, j]
    return e, casse


def houle(p, pas):
    """Ce qu'il reste de la houle, et où elle casse. Moyenne de neuf directions, du nord-ouest au nord-est : d'octobre à mars, elle vient du nord."""
    return np.mean([_propager(p.astype("f4"), np.tan(np.radians(a)), pas) for a in range(-48, 49, 12)], 0)


def ecume(cadre, p):
    """Le proche infrarouge ne traverse pas l'eau : ce qui y brille en mer est de l'écume. Le port, plein de bateaux, est écarté."""
    n = bande("B08", cadre)
    mer = (p > .3) & (ndi.minimum_filter(p, max(3, int(30 / cadre[4]) | 1)) > 0)
    return np.where(mer, np.clip((n - .035) / .14, 0, 1), 0)


def carte(nom, cadre, p, eau, h, casse):
    # Écume vue par le satellite, plus celle qu'on déduit là où la houle s'use : sur la crête du récif et au pied des digues
    e = np.maximum(ecume(cadre, p) * np.clip(h * 4, 0, 1), np.clip(ndi.gaussian_filter(casse, 10 / cadre[4]) * 2.2, 0, .9) * (p > 0))
    d = np.sqrt(np.clip(p / PROFONDEUR, 0, 1))                     # racine : plus de finesse dans les petits fonds
    (SORTIE / "mer").mkdir(parents=True, exist_ok=True)
    Image.fromarray((np.dstack([h, e, d]) * 255).round().astype("u1")).save(SORTIE / "mer" / f"{nom}.png")
    # Très sombre : multipliée par 8 avant codage
    Image.fromarray(srgb(np.clip(eau * 8, 0, 1))[::2, ::2]).save(SORTIE / "mer" / f"{nom.replace('Mer', 'Eau')}.png")


def main():
    debut = time.time()

    def dire(*a):
        print(f"{time.time() - debut:5.0f} s", *a, flush=True)

    b = regler()
    dire(json.dumps(b))
    sable, corail = np.array(b["sable"], "f4"), np.array(b["corail"], "f4")

    # Horizon : terre inchangée, fond de l'eau sans l'eau
    photo, p = np.clip(A.photo(*LARGE) / 1e4, 0, 1), -relief(LARGE)
    p[np.isnan(p)] = 1000
    propre = eau_propre(LARGE, p, b)
    dire("eau du large")
    s = fond(photo, p, b, propre)[..., None]
    eau = np.clip(p / .5, 0, 1)[..., None]
    importlib.import_module("70_sol_textures").ecrire("T_Horizon_Fond", srgb(photo * (1 - eau) + (corail + s * (sable - corail)) * eau))
    h, casse = houle(p, LARGE[4])
    dire("houle")
    carte("T_Mer_Large", LARGE, p, propre, h, casse)
    dire("cartes du large")

    # Pilote : le détail vient du relief à 1 m
    n = CARRE
    fin = (CARRE_X0, CARRE_Y0 + CARRE, n, n, 1.0)
    p = -relief(fin, "relief_pilote.tif")
    vrai = np.dstack([bande(k, fin) for k in ("B04", "B03", "B02")])
    propre = eau_propre(fin, p, b)
    s = fond(vrai, p, b, propre)
    dire("fond du pilote, à 10 m")
    z = np.where(p > 0, -p, 0)
    bosse = z - ndi.gaussian_filter(z, 6)
    relatif = bosse / np.maximum(np.sqrt(ndi.gaussian_filter(bosse ** 2, 20)), .25)         # hauteur, en écarts-types du voisinage
    corailleux = 1 / (1 + np.exp(-(relatif - .3) * 2.5))
    moyenne = ndi.gaussian_filter(corailleux, 8)
    s = np.clip(s + (moyenne - corailleux) * 1.1 * np.clip(np.minimum(s, 1 - s) * 4, .15, 1) * np.clip((12 - p) / 4, 0, 1), 0, 1)
    f = corail + s[..., None].astype("f4") * (sable - corail)
    S.garder("fond", np.repeat(np.repeat(f, 2, 0), 2, 1).astype("f2"))
    x = ((PILOTE[0] + (np.arange(PILOTE[2]) + .5) * PILOTE[4]) - LARGE[0]) / LARGE[4] - .5
    y = (LARGE[1] - (PILOTE[1] - (np.arange(PILOTE[3]) + .5) * PILOTE[4])) / LARGE[4] - .5
    ici = np.meshgrid(y, x, indexing="ij")
    carte("T_Mer_Pilote", PILOTE, p[::2, ::2], propre[::2, ::2], *(ndi.map_coordinates(a, ici, order=1, mode="nearest") for a in (h, casse)))
    dire("cartes du pilote")

    b["source"] = "Sentinel-2 du 20/07/2025 et profondeurs LiDAR 2015 ; modèle de Maritorena et al., 1994"
    b["fond_estime_sous_m"] = VISIBLE
    (RAPPORTS / "lagon.json").write_text(json.dumps(b, indent=1, ensure_ascii=False), encoding="utf-8")

    # Contrôle : fond vu à travers l'eau du modèle, à côté du satellite
    vu = propre + (f - propre) * np.exp(-np.array(b["g_par_metre"], "f4") * np.maximum(p, 0)[..., None])
    mer = (p > .5) & (bande("B08", fin) < .03)                     # sans les bateaux
    e = (np.dstack([ndi.uniform_filter(vu[..., c] - vrai[..., c], 10) for c in range(3)]))[mer]
    dire("écart moyen au satellite, rouge vert bleu :", np.abs(e).mean(0).round(4), "réflectance moyenne :", vrai[mer].mean(0).round(4))
    for a in (vu, vrai):
        a[~mer] = .02
    Image.fromarray(np.hstack([srgb(np.clip(a * 3, 0, 1))[::4, ::4] for a in (vrai, vu, f / 3)])).save(S.SORTIE / "controle_lagon.png")


def srgb(c):
    return importlib.import_module("70_sol_textures").srgb(c)


if __name__ == "__main__":
    main()
