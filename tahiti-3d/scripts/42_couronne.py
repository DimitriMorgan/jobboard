"""Villes voisines vues de loin (Faa'a, Pirae, Arue, Mahina) : une image du sol à 4 m, à la place de Sentinel-2 agrandi.

Mesuré : la place des toits et des routes (BD carto), la teinte moyenne de chaque endroit (Sentinel-2, 10 m).
Déduit : la clarté de chaque toit, tirée au sort parmi celles de Papeete, puis la teinte de ce qui reste, pour que la moyenne tombe juste.
Ce n'est qu'une image posée sur le relief. Les volumes de ces villes relèvent de la phase 3.
Sortie : produits/unreal/sol/T_Couronne.png
"""
import json

import geopandas as gpd
import numpy as np
import shapely
from PIL import Image
from rasterio.features import rasterize
from rasterio.transform import from_origin
from scipy import ndimage as ndi

from commun import BATI, BATI_COURONNE, CARRE, CARRE_X0, CARRE_Y0, COUCHES, COURONNE, COURONNE_LONLAT, CRS_TRAVAIL, HORIZON_NX, HORIZON_X0, HORIZON_Y0, HORIZON_NY, PAS_H, PRODUITS, RAPPORTS

SOL = PRODUITS / "unreal" / "sol"
X0, Y1, NX, NY, PAS = COURONNE
FIN = 2                                                 # chaque maille est la moyenne de 2 x 2 : bords adoucis
LARGEUR = {"PRIMAIRE": 14, "EXPRESS": 14, "SECONDAIRE": 9, "TERTIAIRE": 7}
Image.MAX_IMAGE_PIXELS = None


def lineaire(a):
    a = np.asarray(a, "f4") / 255
    return np.where(a <= .04045, a / 12.92, ((a + .055) / 1.055) ** 2.4)


def srgb(a):
    a = np.clip(a, 0, 1)
    return np.where(a <= .0031308, a * 12.92, 1.055 * a ** (1 / 2.4) - .055) * 255


def dessiner(formes, type_="uint8", partout=False):
    return rasterize(formes, (NY * FIN, NX * FIN), transform=from_origin(X0, Y1, PAS / FIN, PAS / FIN), dtype=type_, all_touched=partout)


def moyenne(a):
    return a.reshape(NY, FIN, NX, FIN, *a.shape[2:]).mean((1, 3), dtype="f4")


def horizon():
    """Le morceau de l'image à 16 m qui couvre la couronne, en couleur linéaire, à 4 m."""
    im = Image.open(SOL / "T_Horizon_Couleur.png").convert("RGB")
    p = HORIZON_NX * PAS_H / im.width
    o, n = (X0 - HORIZON_X0) / p, (HORIZON_Y0 + HORIZON_NY * PAS_H - Y1) / p
    return lineaire(im.resize((NX, NY), Image.BICUBIC, box=(o, n, o + NX * PAS / p, n + NY * PAS / p)))


def teintes(rng, n):
    """Clartés de toits, prises sur ceux de Papeete."""
    t = np.asarray(Image.open(SOL / "T_Toits.png").convert("RGB"))
    g = gpd.read_file(BATI).to_crs(CRS_TRAVAIL).geometry
    c = shapely.get_coordinates(shapely.point_on_surface(g.values))
    k = t.shape[0] / CARRE
    i, j = ((CARRE_Y0 + CARRE - c[:, 1]) * k).astype(int), ((c[:, 0] - CARRE_X0) * k).astype(int)
    v = (i >= 0) & (i < t.shape[0]) & (j >= 0) & (j < t.shape[1])
    return lineaire(t[i[v], j[v]])[rng.integers(0, v.sum(), n)]


def main():
    rng = np.random.default_rng(42)
    base = horizon()
    g = shapely.force_2d(gpd.read_file(BATI_COURONNE).to_crs(CRS_TRAVAIL).geometry.values)
    couleur = np.r_[np.zeros((1, 3), "f4"), teintes(rng, len(g))]
    num = dessiner(((f, k + 1) for k, f in enumerate(g)), "int32")
    ft = moyenne((num > 0).astype("f4"))[..., None]
    toit = np.dstack([moyenne(couleur[num, b]) for b in range(3)])                  # déjà pondéré par la part de toit
    del num
    r = gpd.read_file(COUCHES, layer="routes", bbox=COURONNE_LONLAT, columns=["classement"]).to_crs(CRS_TRAVAIL)
    r = r[~r.classement.isin(["PISTE4-4", "PIETON"])]
    ligne = shapely.buffer(shapely.force_2d(r.geometry.values), [LARGEUR.get(x, 5) / 2 for x in r.classement], cap_style="flat")
    fr = moyenne((dessiner(ligne) > 0).astype("f4"))[..., None] * (1 - ft)
    route = np.array([.075, .075, .077], "f4")

    # Ce qui n'est ni toit ni route prend la teinte qui rend la bonne moyenne à l'échelle du satellite
    flou = lambda a: np.dstack([ndi.gaussian_filter(a[..., k], 3.2) for k in range(a.shape[-1])])
    reste = 1 - ft - fr
    vert = np.array([.030, .062, .018], "f4")                                      # jardin à l'ombre des arbres
    sol = (base - flou(toit + fr * route)) / np.maximum(flou(reste), .25)
    ville = np.clip(flou(ft + fr) * 3, 0, 1)
    borne = np.clip(sol, vert * .6, np.array([.16, .17, .11], "f4"))
    grain = 1 + .35 * ndi.gaussian_filter(rng.normal(size=(NY, NX)), 1.2)[..., None] * 3 * ville       # couronnes d'arbres et cours
    sol = base * (1 - ville) + borne * np.clip(grain, .5, 1.6) * ville
    im = toit + fr * route + reste * sol
    mer = base[..., 2] > base[..., 0] * 1.25                                      # le rivage reste celui de l'horizon
    im = np.where((mer & (ft[..., 0] + fr[..., 0] < .1))[..., None], base, im)
    Image.fromarray(srgb(im).round().astype("u1")).save(SOL / "T_Couronne.png")
    b = {"batiments": len(g), "troncons_de_route": len(ligne), "part_de_toit": round(float(ft.mean()), 4),
         "ecart_de_clarte_median": round(float(np.median(np.abs(flou(im) - flou(base)).mean(-1)[ville[..., 0] > .5])), 4)}
    (RAPPORTS / "couronne.json").write_text(json.dumps(b, indent=1, ensure_ascii=False), encoding="utf-8")
    print(json.dumps(b, ensure_ascii=False))


if __name__ == "__main__":
    main()
