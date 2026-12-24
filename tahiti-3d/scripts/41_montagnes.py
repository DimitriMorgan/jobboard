"""Couleur des montagnes, à 16 m : la photo Sentinel-2 du 20/07/2025, sans les ombres qu'elle contient.

L'image porte le soleil de 10 h 20 (hauteur 44°, azimut 35°) : ombres portées bleu nuit, versants opposés trop clairs. Le moteur
ajoute les siennes, à une autre heure. Le relief dit quelle lumière chaque versant recevait ; la végétation dense, partout la même
à peu de chose près, donne la correction à appliquer. À l'ombre, le satellite ne voit presque rien : la couleur y est tirée vers
celle de la forêt au soleil, c'est une estimation.
Sorties : produits/unreal/sol/T_Horizon_Couleur.png, docs/rapports/montagnes.json. L'eau vient de T_Horizon_Fond.png (39_lagon.py).
Usage : python scripts/41_montagnes.py      une minute, 4 Go de mémoire
"""
import importlib
import json

import numpy as np
from numba import njit, prange
from PIL import Image
from scipy import ndimage as ndi

from commun import BRUT, PRODUITS, RAPPORTS

L = importlib.import_module("39_lagon")
T = importlib.import_module("70_sol_textures")
CADRE = (*L.LARGE[:2], 8192, 4096, L.LARGE[4] / 2)
CONVERGENCE = .774          # degrés entre le nord du plan et le nord géographique
PORTEE = 5000               # m : ombre portée la plus longue


@njit(parallel=True, cache=True)
def ombre(z, terre, di, dj, monte, n):
    """1 si le relief cache le soleil, adouci sur les derniers mètres."""
    r = np.zeros(z.shape, np.float32)
    for i in prange(z.shape[0]):
        for j in range(z.shape[1]):
            if not terre[i, j]:
                continue
            m = -99.
            for k in range(2, n):
                a, b = int(i + di * k), int(j + dj * k)
                if a < 0 or b < 0 or a >= z.shape[0] or b >= z.shape[1]:
                    break
                m = max(m, z[a, b] - z[i, j] - monte * k)
            r[i, j] = min(max(m / 12. + .5, 0.), 1.)
    return r


def main():
    f = json.loads((BRUT / "sentinel2_20250720" / "fiche.json").read_text(encoding="utf-8"))["properties"]
    haut, az = np.radians(f["view:sun_elevation"]), np.radians(f["view:sun_azimuth"] - CONVERGENCE)
    pas = CADRE[4]
    z = np.nan_to_num(L.relief(CADRE), nan=-50.)
    terre = z > .5
    photo = np.dstack([L.bande(b, CADRE) for b in ("B04", "B03", "B02")])
    ir = L.bande("B08", CADRE)
    gy, gx = np.gradient(ndi.gaussian_filter(z, .8), pas)
    est, nord, up = -gx, gy, np.ones_like(z)                     # lignes du nord au sud
    cosi = (est * np.sin(az) * np.cos(haut) + nord * np.cos(az) * np.cos(haut) + up * np.sin(haut)) / np.sqrt(gx ** 2 + gy ** 2 + 1)
    nuit = ombre(z, terre, -np.cos(az), np.sin(az), pas * np.tan(haut), int(PORTEE / pas))

    vert = terre & ((ir - photo[..., 0]) / np.maximum(ir + photo[..., 0], 1e-4) > .55)
    jour = nuit < .1
    ref = np.median(photo[vert & jour & (np.abs(cosi - np.sin(haut)) < .08)], 0)
    c = np.clip(cosi, -.1, 1)
    bornes = np.linspace(-.1, 1, 23)
    milieux = (bornes[1:] + bornes[:-1]) / 2
    k = np.digitize(c, bornes[1:-1])
    gain = np.ones_like(photo)
    courbe = []
    for b in range(3):
        v = np.array([np.median(photo[..., b][q]) if (q := vert & jour & (k == n)).sum() > 300 else np.nan for n in range(22)])
        v = np.interp(milieux, milieux[np.isfinite(v)], v[np.isfinite(v)])
        v = ndi.gaussian_filter1d(v, 1)
        courbe.append((v / ref[b]).round(2).tolist())
        gain[..., b] = np.interp(c, milieux, ref[b] / v)
    avant = photo.copy()
    lisse = np.dstack([ndi.gaussian_filter(gain[..., b], .8) for b in range(3)])
    corrige = photo * np.clip(lisse, .5, 4)
    # Ombre portée : on garde le contraste local, ramené autour de la forêt au soleil
    sombre = vert & (nuit > .6)
    base = np.median(photo[sombre], 0)
    clair = np.clip(photo.mean(-1, keepdims=True) / base.mean(), .4, 2.5) ** .45
    a = ndi.gaussian_filter(nuit, 1.2)[..., None]
    # Versants rasants, encore bleus sans être à l'ombre : même traitement, en fondu
    a = np.maximum(a, np.clip((.22 - c) / .15, 0, 1)[..., None]) * terre[..., None]
    corrige = corrige * (1 - a) + ref * clair * a
    # Ravins plus fins que le relief : points bleu nuit isolés, ramenés vers la végétation qui les entoure
    lum = lambda x: x @ np.array([.21, .72, .07], "f4")
    poids = ndi.gaussian_filter(terre.astype("f4"), 5) + 1e-3
    autour = np.dstack([ndi.gaussian_filter(corrige[..., b] * terre, 5) / poids for b in range(3)])
    trou = np.clip((.80 - lum(corrige) / np.maximum(lum(autour), 1e-4)) / .25, 0, 1) * terre
    corrige += (autour * .80 - corrige) * trou[..., None]

    fond = np.asarray(Image.open(PRODUITS / "unreal" / "sol" / "T_Horizon_Fond.png").convert("RGB").resize((CADRE[2], CADRE[3]), Image.BICUBIC))
    t = ndi.gaussian_filter(terre.astype("f4"), .7)[..., None]
    r = T.srgb(np.clip(corrige, 0, 1)) * t + fond * (1 - t)
    T.ecrire("T_Horizon_Couleur", r.round().astype("u1"))

    ecarts = lambda x: [round(float(np.median(lum(x)[vert & q]) / lum(ref)), 2) for q in (sombre, jour & (cosi < .45), jour & (cosi > .9))]
    b = {"soleil_de_la_photo": [round(float(np.degrees(haut)), 1), round(float(np.degrees(az)), 1)], "terre_km2": round(float(terre.sum() * pas ** 2 / 1e6)),
         "part_a_l_ombre": round(float((nuit[terre] > .5).mean()), 3), "foret_au_soleil": ref.round(4).tolist(),
         "clarte_ombre_contre_soleil_face_au_soleil": {"avant": ecarts(avant), "apres": ecarts(corrige)}}
    (RAPPORTS / "montagnes.json").write_text(json.dumps(b, indent=1, ensure_ascii=False), encoding="utf-8")
    print(json.dumps(b, ensure_ascii=False))


if __name__ == "__main__":
    main()
