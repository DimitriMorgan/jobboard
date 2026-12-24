"""Contrôle l'application Unreal contre les données d'origine, sur le .exe ou sur le projet ouvert en mode jeu.

- Altitude : un rayon vertical, comme au clic, comparé à la tuile importée (ce qu'Unreal ajoute comme erreur)
  et au relief d'origine (erreur totale, simplification du maillage comprise : 3 cm, voir docs/precision.md).
- Clic : un rayon au milieu de chaque toit doit retrouver le bon bâtiment.
- Marche : 40 départs, jusqu'à 12 s de course tout droit ; ni chute sous le terrain, ni arrêt sans obstacle.
Usage : python scripts/62_controle_unreal.py <Tahiti3D.exe | projet> [--essai | --images | --vues[=nom,nom]]
  --essai  : seulement le km² du test de terrain
  --images : mesure les images par seconde et photographie chaque vue, au lieu de contrôler la géométrie
  --vues   : photographie les vues de docs/vues.json (toutes, ou celles nommées), et les réunit dans une planche
Sorties : docs/rapports/controle_unreal.json ou images_seconde.json ; images dans data/produits/unreal/
"""
import json
import subprocess
import sys
from collections import Counter

import geopandas as gpd
import numpy as np
import rasterio
from PIL import Image
from scipy.ndimage import map_coordinates

import maillage
from commun import CARRE, CARRE_X0, CARRE_Y0, ORIGINE, PRODUITS, PROJET_UE, RACINE, RAPPORTS

ESSAI_BOITE = (226600, 8058900, 227700, 8060000)     # comme dans 61_importer_unreal.py
POINTS, DEPARTS = 1000, 40
SEUIL_RMSE, SEUIL_MAX = .02, .10    # m, erreur admise d'Unreal (docs/recherche/unreal.md, section 4.6)
SORTIE = PRODUITS / "unreal"
PROJET = PROJET_UE / "Tahiti3D.uproject"


def lancer(cible, option, delai, *plus, dossier=SORTIE):
    """L'application écrit son résultat puis se ferme seule."""
    from importlib import import_module
    base = [str(import_module("63_construire").moteur() / "Binaries" / "Win64" / "UnrealEditor.exe"), str(PROJET), "-game"] if cible == "projet" else [cible]
    subprocess.run([*base, f"-{option}={dossier.as_posix()}", *plus, "-windowed", "-ResX=2560", "-ResY=1440", "-ForceRes", "-nosplash", "-unattended"],
                   timeout=3600 if cible == "projet" else delai, check=False)      # la première fois, l'éditeur compile tous ses shaders


def lire(nom, dossier=SORTIE):
    return json.loads((dossier / nom).read_text(encoding="utf-8-sig"))


def sol_des_tuiles(p):
    """Altitude des tuiles de terrain telles qu'elles sont données à Unreal."""
    r = np.full(len(p), np.nan)
    for t in json.loads((PRODUITS / "gltf" / "terrain.json").read_text(encoding="utf-8"))["tuiles"]:
        k = np.abs(p - (t["est"], t["nord"])).max(1) <= 256.5
        if t["fichier"].startswith("terrain/") and k.any():
            x, y, z = np.array(t["position_unreal_cm"]) / 100
            r[k] = np.fmax(r[k], maillage.altitudes(p[k], maillage.lire_glb(PRODUITS / "gltf" / t["fichier"]) + (ORIGINE[0] + x, ORIGINE[1] - y, z)))
    return r


def geometrie(cible, essai):
    b = ESSAI_BOITE if essai else (CARRE_X0 + 5, CARRE_Y0 + 5, CARRE_X0 + CARRE - 5, CARRE_Y0 + CARRE - 5)
    hasard = np.random.default_rng(2026)
    p = np.c_[hasard.uniform(b[0], b[2], POINTS), hasard.uniform(b[1], b[3], POINTS)]
    toits = []
    for f in ("batiments", "batiments_osm"):
        g = gpd.read_file(PRODUITS / f"{f}.gpkg")
        q = g.geometry.representative_point()
        toits += [(i, x, y, s) for i, x, y, s in zip(g.id_bati, q.x, q.y, g.source_hauteur) if b[0] < x < b[2] and b[1] < y < b[3]]
    m = np.c_[hasard.uniform(b[0], b[2], DEPARTS), hasard.uniform(b[1], b[3], DEPARTS), hasard.uniform(0, 360, DEPARTS)]
    (SORTIE / "points.json").write_text(json.dumps({"sol": p.tolist(), "toits": [t[1:3] for t in toits], "marches": m.tolist()}), encoding="utf-8")
    (SORTIE / "controle.json").unlink(missing_ok=True)
    lancer(cible, "Controle", 900)
    r = lire("controle.json")

    with rasterio.open(PRODUITS / "relief_pilote.tif") as s:
        z, T = s.read(1).astype("f8"), ~s.transform
    c, l = T * (p[:, 0], p[:, 1])
    vrai = map_coordinates(z, [l - .5, c - .5], order=1, mode="nearest")
    # Près d'une paroi (quai), un décalage de quelques cm change l'altitude de plusieurs mètres : à part.
    i, j = np.clip((l - .5).astype(int), 1, z.shape[0] - 3), np.clip((c - .5).astype(int), 1, z.shape[1] - 3)
    v = np.stack([z[i + a, j + d] for a in range(-1, 3) for d in range(-1, 3)])
    paroi = np.ptp(v, axis=0) > 1.5
    lu = np.array([np.nan if x is None else x for x in r["sol"]], "f8")
    e = lu - vrai
    bilan = {"cible": "km² d'essai" if essai else "pilote", "terrain": {
        "points": POINTS, "sans_reponse": int(np.isnan(lu).sum()), "pres_d_une_paroi": int(paroi.sum())}}
    u = lu - sol_des_tuiles(p)
    bilan["terrain"]["ajoute_par_unreal"] = {"rmse_m": round(float(np.sqrt(np.nanmean(u ** 2))), 5), "max_m": round(float(np.nanmax(np.abs(u))), 5)}
    bilan["terrain"]["conforme"] = bool(np.sqrt(np.nanmean(u ** 2)) < SEUIL_RMSE and np.nanmax(np.abs(u)) < SEUIL_MAX)
    for nom, k in (("hors_paroi", ~paroi & ~np.isnan(e)), ("paroi", paroi & ~np.isnan(e))):
        if k.any():
            bilan["terrain"][nom] = {"biais_m": round(float(e[k].mean()), 4), "rmse_m": round(float(np.sqrt((e[k] ** 2).mean())), 4),
                                     "p99_m": round(float(np.percentile(np.abs(e[k]), 99)), 3), "max_m": round(float(np.abs(e[k]).max()), 3)}
    trouves = [x[0] if x else None for x in r["toits"]]
    faux = [{"attendu": t[0], "obtenu": x} for t, x in zip(toits, trouves) if t[0] != x]
    bilan["clic"] = {"batiments": len(toits), "retrouves": len(toits) - len(faux), "terrain_au_dessus_du_toit": sum(bool(x and x[2]) for x in r["toits"]), "autres": faux[:40]}
    w = [x for x in r["marches"] if x]
    bilan["marche"] = {"departs": len(w), "sans_place_libre": DEPARTS - len(w), "chutes": int(sum(x[2] for x in w)),
                       "arrets": dict(Counter(x[3].split(" :")[0] for x in w)), "arrets_inconnus": [x for x in w if x[3].startswith("inconnu")],
                       "plus_bas_sous_le_sol_m": round(min((x[1] for x in w), default=0), 2),
                       "distance_m_centiles_10_50_90": [round(float(q), 1) for q in np.percentile([x[0] for x in w], [10, 50, 90])] if w else None}
    (RAPPORTS / "controle_unreal.json").write_text(json.dumps(bilan, indent=1, ensure_ascii=False), encoding="utf-8")
    print(json.dumps(bilan, indent=1, ensure_ascii=False))


def images(cible):
    (SORTIE / "mesure.json").unlink(missing_ok=True)
    lancer(cible, "Mesure", 600)
    r = lire("mesure.json") | {"cible": "projet" if cible == "projet" else "exe"}
    (RAPPORTS / "images_seconde.json").write_text(json.dumps(r, indent=1, ensure_ascii=False), encoding="utf-8")
    dire_vues(r)


def dire_vues(r):
    print(f"{r['largeur']} x {r['hauteur']}, {r['carte']}")
    for v in r["vues"]:
        print(f"{v['vue']:26} {v['ips_moyen']:6.1f} ips  99 % sous {v['ms_p99']:5.1f} ms  carte graphique {v['gpu_ms']:5.1f} ms")


def vues(cible, noms):
    dossier = SORTIE / "vues"
    dossier.mkdir(exist_ok=True)
    liste = [v for v in json.loads((RACINE / "docs" / "vues.json").read_text(encoding="utf-8")) if not noms or v["nom"] in noms]
    (dossier / "vues.json").write_text(json.dumps(liste, ensure_ascii=False), encoding="utf-8")
    (dossier / "mesure.json").unlink(missing_ok=True)
    lancer(cible, "Mesure", 600, f"-Vues={(dossier / 'vues.json').as_posix()}", dossier=dossier)
    dire_vues(lire("mesure.json", dossier))
    for n in range(0, len(liste), 2):                     # deux images par planche : lisibles d'un coup d'oeil
        p = Image.new("RGB", (1280, 720 * len(liste[n:n + 2])))
        for i in range(len(liste[n:n + 2])):
            p.paste(Image.open(dossier / f"vue_{n + i}.png").convert("RGB").resize((1280, 720), Image.LANCZOS), (0, 720 * i))
        p.save(dossier / f"planche_{n // 2}.jpg", quality=92)
        print(dossier / f"planche_{n // 2}.jpg", [v["nom"] for v in liste[n:n + 2]])


if __name__ == "__main__":
    a = [x for x in sys.argv[1:] if not x.startswith("--")]
    if not a:
        sys.exit(__doc__)
    v = next((x for x in sys.argv if x.startswith("--vues")), None)
    if v:
        vues(a[0], [n for n in v.partition("=")[2].split(",") if n])
    elif "--images" in sys.argv:
        images(a[0])
    else:
        geometrie(a[0], "--essai" in sys.argv)
