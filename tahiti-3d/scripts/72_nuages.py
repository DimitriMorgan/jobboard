"""Nuages : où ils se forment (d'après le relief) et leur matière (bruit raccordable en trois dimensions).

L'alizé monte le long des versants : la couverture suit l'altitude, forte au-dessus de 800 à 1 400 m, faible sur la mer.
C'est un temps plausible, pas une météo mesurée.
Sorties, dans data/produits/unreal/ciel : T_Nuages_Carte.png (rouge : couverture, vert : altitude du sol / 2 500 m,
bleu : ciel dégagé devant la ville),
T_Nuages_Bruit.png (128 tranches de 128 x 128, rangées par 16 : rouge la forme, vert le détail)
"""
import importlib

import numpy as np
from PIL import Image
from scipy import ndimage as ndi
from scipy.spatial import cKDTree

from commun import PRODUITS

L = importlib.import_module("39_lagon")
SORTIE = PRODUITS / "unreal" / "ciel"
N = 128


def rang(a):
    r = np.empty(a.size, "f4")
    r[np.argsort(a, axis=None)] = np.linspace(0, 1, a.size)
    return r.reshape(a.shape)


def cellules(rng, n, points):
    """Bruit cellulaire : 1 au centre d'une bulle, 0 entre les bulles. Raccordable."""
    d = cKDTree(rng.uniform(0, n, (points, 3)), boxsize=n).query(np.stack(np.mgrid[:n, :n, :n], -1).reshape(-1, 3), workers=6)[0]
    return 1 - np.clip(d / (n / points ** (1 / 3)), 0, 1).reshape(n, n, n)


def ondes(rng, n, centre):
    f = np.fft.fftfreq(n, 1 / n)
    k = np.sqrt(sum(a ** 2 for a in np.meshgrid(f, f, f, indexing="ij")))
    k[0, 0, 0] = 1
    a = np.fft.ifftn(np.fft.fftn(rng.normal(size=(n, n, n))) * np.exp(-(np.log(k / centre) / .5) ** 2)).real
    return a / a.std()


def bruit():
    rng = np.random.default_rng(1767)
    bulles = .6 * cellules(rng, N, 60) + .28 * cellules(rng, N, 500) + .12 * cellules(rng, N, 4000)
    forme = rang(bulles * 2.2 + .22 * ondes(rng, N, 3) + .12 * ondes(rng, N, 7))
    detail = rang(.55 * cellules(rng, N, 1000) + .3 * cellules(rng, N, 8000) + .06 * ondes(rng, N, 14) + .15 * cellules(rng, N, 40000))
    v = (np.stack([forme, detail, np.zeros_like(forme)], -1) * 255).round().astype("u1")
    return v.reshape(N // 16, 16, N, N, 3).transpose(0, 2, 1, 3, 4).reshape(N // 16 * N, 16 * N, 3)


def carte():
    z = np.maximum(np.nan_to_num(L.relief(L.LARGE)), 0)
    pas = L.LARGE[4]
    d = ndi.gaussian_filter(z, 700 / pas)
    c = np.clip((d - 350) / 900, 0, 1)
    # Sous le vent, l'air redescend et le ciel s'ouvre : léger décalage de la couverture vers l'ouest-nord-ouest
    c = ndi.shift(ndi.gaussian_filter(c, 500 / pas), (-300 / pas, -600 / pas), order=1)
    # Devant Papeete, côté soleil de l'après-midi, le ciel reste ouvert : sinon une seule ombre éteint la ville
    x0, y0, nx, ny = L.LARGE[0], L.LARGE[1], c.shape[1], c.shape[0]
    X, Y = np.meshgrid(x0 + (np.arange(nx) + .5) * pas, y0 - (np.arange(ny) + .5) * pas)
    u = np.hypot(X - 226500, Y - 8059900) / 3200
    ouvert = np.clip(1.6 - u, 0, 1) ** .8
    return (np.dstack([c, np.clip(d / 2500, 0, 1), ouvert]) * 255).round().astype("u1")[::4, ::4]


def main():
    SORTIE.mkdir(parents=True, exist_ok=True)
    Image.fromarray(carte()).save(SORTIE / "T_Nuages_Carte.png")
    Image.fromarray(bruit()).save(SORTIE / "T_Nuages_Bruit.png")


if __name__ == "__main__":
    main()
