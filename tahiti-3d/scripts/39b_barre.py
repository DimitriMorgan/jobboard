"""Distance à la barre, pour que l'écume du récif suive les rouleaux. À lancer après 39_lagon.py.

La carte de la mer dit où l'écume peut naître, pas dans quel sens elle court : elle flottait en points isolés.
La houle se couche parallèle au fond en arrivant : la ligne des 2,5 m, lissée, donne le dessin des rouleaux. Déduit des profondeurs mesurées.
Sortie : couche alpha de data/produits/unreal/mer/T_Mer_{Pilote,Large}.png, 0 à 255 pour -127 à +128 m, positif vers le large.
"""
import numpy as np
from PIL import Image
from scipy import ndimage as ndi

from commun import CARRE, HORIZON_NX, PAS_H, PRODUITS

MER = PRODUITS / "unreal" / "mer"
CASSE = 2.5             # m : une houle d'un mètre et demi se brise vers cette profondeur
LISSE = 7.0             # m : plus fin, le dessin suivrait chaque sillon du récif


def main():
    for nom, large in (("Pilote", CARRE), ("Large", HORIZON_NX * PAS_H)):
        f = MER / f"T_Mer_{nom}.png"
        a = np.array(Image.open(f))[..., :3]
        pas = large / a.shape[1]
        fond = (a[..., 2] / 255.) ** 2 * 40             # profondeur, m : 39_lagon.py
        n, _ = ndi.label(ndi.gaussian_filter(np.minimum(fond, 8), LISSE / pas) > CASSE)
        t = np.bincount(n.ravel())
        t[0] = 0
        dehors = np.isin(n, np.nonzero(t > .02 * n.size)[0])
        # Derrière la digue, l'eau est calme : l'écume ne passe pas par-dessus
        atteint = ndi.binary_dilation(dehors, iterations=max(int(90 / pas), 1), mask=fond > .1) if pas < 5 else np.ones_like(dehors)
        a[..., 1] = np.where(atteint, a[..., 1], np.minimum(a[..., 1], 25))
        d = np.where(dehors, ndi.distance_transform_edt(dehors) - .5, .5 - ndi.distance_transform_edt(~dehors)) * pas
        d = ndi.gaussian_filter(np.clip(d, -200, 200), max(3 / pas, .5))
        Image.fromarray(np.dstack([a, np.clip(d + 127, 0, 255).round().astype("u1")])).save(f)
        b = a[..., 1] > 150
        print(f"T_Mer_{nom} : barre à {np.median(d[b]):.0f} m du bord (9 sur 10 entre {np.quantile(d[b], .05):.0f} et {np.quantile(d[b], .95):.0f} m)")


if __name__ == "__main__":
    main()
