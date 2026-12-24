"""Vagues et écume raccordables, pour la surface de la mer. Habillage générique : aucune mesure de houle devant Papeete n'a été trouvée.

Chaque image est un morceau de mer calculé à partir d'un spectre (énergie en k^-4, étalée autour du vent) :
rouge, vert : pentes vers l'est et le sud ; bleu : hauteur ; alpha : carré de la pente. En s'éloignant, les images réduites
perdent les petites pentes ; l'alpha dit combien, et la matière le rend en rugosité : le reflet du soleil garde sa largeur réelle.
Sorties : data/produits/unreal/mer/T_Vagues_{Vent,Houle}.png et T_Ecume.png
"""
import numpy as np
from PIL import Image

from commun import PRODUITS

N = 1024
SORTIE = PRODUITS / "unreal" / "mer"
AMPLITUDE = 4.0         # écarts-types rangés dans 0-255
CARRE_PENTE = 8.0       # idem pour l'alpha, en pentes moyennes


def spectre(rng, crete, cap, ouverture, coupe):
    """crete : vagues dominantes par côté d'image. cap : d'où va la vague, en radians depuis l'est, vers le sud."""
    f = np.fft.fftfreq(N, 1 / N)
    kx, ky = np.meshgrid(f, f)
    k = np.hypot(kx, ky)
    k[0, 0] = 1
    d = np.cos((np.arctan2(ky, kx) - cap) / 2) ** 2
    e = np.exp(-1.25 * (crete / k) ** 2) * k ** -4.0 * d ** ouverture * np.exp(-(k / coupe) ** 2)
    e[0, 0] = 0
    h = np.sqrt(e) * (rng.normal(size=k.shape) + 1j * rng.normal(size=k.shape))
    z, sx, sy = (np.fft.ifft2(a).real for a in (h, 1j * kx * h, 1j * ky * h))
    m = np.sqrt((sx ** 2 + sy ** 2).mean())
    sx, sy, z = sx / m, sy / m, z / z.std()                     # pente quadratique moyenne ramenée à 1
    b = lambda a: np.clip(a / AMPLITUDE * .5 + .5, 0, 1)
    return np.dstack([b(sx), b(sy), b(z), np.clip((sx ** 2 + sy ** 2) / CARRE_PENTE, 0, 1)])


def ecume(rng):
    """Filaments d'écume : arêtes d'un bruit à plusieurs échelles."""
    f = np.fft.fftfreq(N, 1 / N)
    k = np.hypot(*np.meshgrid(f, f))
    k[0, 0] = 1
    a = np.zeros((N, N))
    for centre, poids in ((5, 1.), (13, .8), (34, .55), (90, .35), (220, .2)):
        filtre = np.exp(-(np.log(k / centre) / .45) ** 2)
        g = np.fft.ifft2(np.fft.fft2(rng.normal(size=(N, N))) * filtre).real
        a += poids * (1 - np.abs(g) / np.abs(g).mean() / 2)
    rang = np.empty(a.size)
    rang[np.argsort(a, axis=None)] = np.linspace(0, 1, a.size)  # réparti également : un seuil donne directement la part couverte
    return rang.reshape(a.shape)


def main():
    rng = np.random.default_rng(2015)
    SORTIE.mkdir(parents=True, exist_ok=True)
    for nom, a in (("T_Vagues_Vent", spectre(rng, 4, 0., 1.5, 220)), ("T_Vagues_Houle", spectre(rng, 8, 0., 14, 60))):
        Image.fromarray((a * 255).round().astype("u1")).save(SORTIE / f"{nom}.png")
    Image.fromarray((np.dstack([ecume(rng)] * 3) * 255).round().astype("u1")).save(SORTIE / "T_Ecume.png")


if __name__ == "__main__":
    main()
