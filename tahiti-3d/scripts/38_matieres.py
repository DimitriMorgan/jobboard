"""Matières de détail Poly Haven (CC0), vues de près : goudron, béton, herbe, terre, sable, tôle, enduit, forêt, écorce.

Chaque matière donne deux textures de 2048² dans data/produits/unreal/matieres :
- T_<nom>_D.png : rouge, vert, bleu = couleur divisée par sa moyenne (0,5 = moyenne), alpha = rugosité.
  La vraie couleur vient des mesures (37_couleurs.py) : la matière n'apporte que le grain.
- T_<nom>_N.png : relief, au format DirectX qu'attend Unreal.
"""
import hashlib
import io
import json
import urllib.request
from concurrent.futures import ThreadPoolExecutor

import numpy as np
from PIL import Image
from scipy import ndimage as ndi

from commun import BRUT, PRODUITS

MATIERES = {"Goudron": "asphalt_04", "Beton": "concrete_pavement", "Herbe": "leafy_grass", "Terre": "brown_mud_03", "Sable": "coast_sand_01",
            "Tole": "corrugated_iron_02", "Enduit": "white_plaster_02", "Foret": "forrest_ground_01", "Roche": "aerial_rocks_02",
            "Ecorce": "bark_willow_02"}
CARTES = {"Diffuse": "D", "Rough": "R", "nor_dx": "N"}
TAILLE = "2k"
SORTIE = PRODUITS / "unreal" / "matieres"


def ouvrir(url):
    return urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": "asset-list/1.0"}), timeout=60).read()


def telecharger(nom):
    d = BRUT / "matieres" / nom
    d.mkdir(parents=True, exist_ok=True)
    fiche = d / "fiche.json"
    if not fiche.exists():
        f = json.loads(ouvrir(f"https://api.polyhaven.com/files/{nom}"))
        fiche.write_text(json.dumps({c: f[c][TAILLE]["jpg" if "jpg" in f[c][TAILLE] else "png"] for c in CARTES}, indent=1), encoding="utf-8")
    r = {}
    for c, x in json.loads(fiche.read_text(encoding="utf-8")).items():
        p = d / x["url"].rsplit("/", 1)[1]
        if not p.exists():
            o = ouvrir(x["url"])
            assert hashlib.md5(o).hexdigest() == x["md5"], f"{p.name} : empreinte fausse"
            p.write_bytes(o)
        r[c] = p
    return nom, r


def main():
    SORTIE.mkdir(parents=True, exist_ok=True)
    with ThreadPoolExecutor(4) as ex:
        recu = dict(ex.map(telecharger, MATIERES.values()))
    print(f"téléchargé : {sum(p.stat().st_size for r in recu.values() for p in r.values()) / 1e6:.0f} Mo")
    for nom, source in MATIERES.items():
        c = np.asarray(Image.open(io.BytesIO(recu[source]["Diffuse"].read_bytes())).convert("RGB"), "f4") / 255
        c = np.where(c <= .04045, c / 12.92, ((c + .055) / 1.055) ** 2.4)
        # Les grandes taches de la photo se répètent à chaque carreau et trahissent le motif : on ne garde que le grain
        flou = np.dstack([ndi.gaussian_filter(c[..., k], c.shape[0] / 14, mode="wrap") for k in range(3)])
        g = np.clip(c / flou * .5, 0, 1)
        rugosite = np.asarray(Image.open(recu[source]["Rough"]).convert("L").resize(c.shape[1::-1]))
        Image.fromarray(np.dstack([(g * 255).round().astype("u1"), rugosite])).save(SORTIE / f"T_{nom}_D.png")
        Image.open(recu[source]["nor_dx"]).convert("RGB").save(SORTIE / f"T_{nom}_N.png")
        print(nom, source, c.shape[:2], "couleur moyenne", c.mean((0, 1)).round(3))


if __name__ == "__main__":
    main()
