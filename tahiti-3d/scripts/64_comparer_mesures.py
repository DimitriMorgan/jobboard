"""Ce que coûte chaque chose à chaque image : les mêmes vues de rue sous plusieurs réglages, et l'écart de chacun à la référence.

Usage : python scripts/64_comparer_mesures.py <Tahiti3D.exe | projet> [--passes=3] [--cas=sans_vie,sans_herbe] [--ajouter=r.Nom=0,r.Autre=1]
                                              [--vues=rue,carrefour] [--sortie=dossier]
  --cas     : seulement ces cas (la référence est toujours mesurée) ; sinon tous ceux de CAS
  --ajouter : un cas de plus, fait de variables console ; répétable
  --vues    : des vues de docs/vues.json
Les passes sont entrelacées (tous les cas, puis tous à nouveau, en sens inverse une fois sur deux) : une dérive du PC touche chacun pareil.
Chaque écart se calcule passe par passe contre la référence de la même passe ; on en donne la médiane, puis le plus petit et le plus grand.
Un écart dont les bornes entourent zéro n'est pas mesuré. Toujours sans fenêtre. Ne rien faire d'autre sur le PC pendant la mesure.
Sorties : data/produits/unreal/comparaison/ (comparaison.json, et le mesure.json et les images de chaque passage).
"""
import json
import re
import sys
from importlib import import_module
from pathlib import Path

import numpy as np

from commun import PRODUITS, RACINE

controle = import_module("62_controle_unreal")

CAS = {
    "reference": [],
    "sans_vie": ["-SansVie"],
    "sans_herbe": ["-Reglages=Tahiti.Herbe=0"],
    "sans_habillage": ["-SansHabillage"],
    "sans_pages_grossieres": ["-Reglages=r.Shadow.Virtual.NonNanite.IncludeInCoarsePages=0"],
    "instances_non_triees": ["-Reglages=r.SceneCulling.TreatInstancedDynamicAsUnCullable=1"],
}
VUES = ["rue", "carrefour", "quai", "mairie"]     # à hauteur d'homme
TEMPS = ["image_ms", "jeu_ms", "rendu_ms", "rendu_calcul_ms", "rhi_ms", "gpu_ms"]


def option(nom, defaut=""):
    return next((x.partition("=")[2] for x in sys.argv if x.startswith(f"--{nom}=")), defaut)


def passage(cible, args, fichier_vues, dossier):
    """Un lancement de l'application : {vue: {temps: médiane en ms}}."""
    dossier.mkdir(parents=True, exist_ok=True)
    (dossier / "mesure.json").unlink(missing_ok=True)
    regles = ["t.MaxFPS=0"] + [a.partition("=")[2] for a in args if a.startswith("-Reglages=")]         # sans la limite de l'application, sinon toutes les images durent pareil
    args = [a for a in args if not a.startswith("-Reglages=")] + ["-Reglages=" + ",".join(regles)]
    controle.lancer(cible, "Mesure", 600, f"-Vues={fichier_vues.as_posix()}", "-Long", *args, dossier=dossier)
    if not (dossier / "mesure.json").exists():
        sys.exit(f"Pas de mesure.json dans {dossier} : l'application n'a pas fini.")
    r = controle.lire("mesure.json", dossier)
    if refus := [g for g in r["reglages"] if not g["accepte"]]:
        sys.exit("Réglage refusé par Unreal, rien à comparer : " + ", ".join(f"{g['nom']}={g['demande']} (lu « {g['lu']} »)" for g in refus))
    return {v["vue"]: {"image_ms": float(np.median(v["serie_ms"])), **{t: v[t] for t in TEMPS[1:]}} for v in r["vues"]}


def bornes(x):
    return [round(float(f(x)), 2) for f in (np.median, np.min, np.max)]


def bilan(mesures):
    """mesures[cas][passe][vue][temps]. Écarts appariés, sur la moyenne des vues et vue par vue."""
    ref = mesures["reference"]
    r = {}
    for cas, passes in mesures.items():
        moyenne = {t: [np.mean([v[t] for v in p.values()]) for p in passes] for t in TEMPS}
        base = {t: [np.mean([v[t] for v in p.values()]) for p in ref] for t in TEMPS}
        r[cas] = {"valeur": {t: bornes(moyenne[t]) for t in TEMPS},
                  "ecart": {t: bornes(np.subtract(moyenne[t], base[t])) for t in TEMPS},
                  "vues": {vue: {t: bornes([p[vue][t] - q[vue][t] for p, q in zip(passes, ref)]) for t in TEMPS} for vue in passes[0]}}
    return r


def dire(r):
    large = max(map(len, r)) + 2
    def ligne(nom, valeurs, signe):
        print(f"{nom:{large}}" + "".join(f"{format(m, signe + '.2f'):>8} [{format(a, signe + '.2f')} ; {format(b, signe + '.2f')}]".ljust(26) for m, a, b in (valeurs[t] for t in TEMPS)))
    entete = " " * large + "".join(f"{t:>8}".ljust(26) for t in TEMPS)
    print("\nMoyenne des vues, en ms. Référence : médiane des passes [mini ; maxi]. Autres cas : écart à la référence.\n" + entete)
    ligne("reference", r["reference"]["valeur"], "")
    for cas, x in r.items():
        if cas != "reference":
            ligne(cas, x["ecart"], "+")
    for vue in r["reference"]["vues"]:
        print(f"\nVue {vue}, écarts\n" + entete)
        for cas, x in r.items():
            if cas != "reference":
                ligne(cas, x["vues"][vue], "+")


def comparer(cible):
    while "--fenetre" in sys.argv:          # jamais de fenêtre pendant une mesure
        sys.argv.remove("--fenetre")
    ajouts = [x.partition("=")[2] for x in sys.argv if x.startswith("--ajouter=")]
    cas = CAS | {a: [f"-Reglages={a}"] for a in ajouts}
    voulus = [n for n in option("cas").split(",") if n] or ([] if ajouts else list(CAS))
    if inconnus := [n for n in voulus if n not in cas]:
        sys.exit(f"Cas inconnus : {inconnus}. Connus : {list(CAS)}")
    noms = list(dict.fromkeys(["reference", *voulus, *ajouts]))
    vues = option("vues", ",".join(VUES)).split(",")
    liste = [v for v in json.loads((RACINE / "docs" / "vues.json").read_text(encoding="utf-8")) if v["nom"] in vues]
    if len(liste) != len(vues):
        sys.exit(f"Vues absentes de docs/vues.json : {set(vues) - {v['nom'] for v in liste}}")
    sortie = Path(option("sortie") or PRODUITS / "unreal" / "comparaison").resolve()
    sortie.mkdir(parents=True, exist_ok=True)
    fichier = sortie / "vues.json"
    fichier.write_text(json.dumps(liste, ensure_ascii=False), encoding="utf-8")
    passes = int(option("passes", "3"))
    mesures = {n: [] for n in noms}
    for p in range(passes):
        for n in noms if p % 2 == 0 else noms[::-1]:
            print(f"passe {p + 1}/{passes} : {n}", flush=True)
            mesures[n].append(passage(cible, cas[n], fichier, sortie / f"{re.sub(r'[^A-Za-z0-9_.=-]+', '_', n)}_{p}"))
    r = bilan(mesures)
    (sortie / "comparaison.json").write_text(json.dumps({"cible": cible, "passes": passes, "vues": vues, "cas": {n: cas[n] for n in noms},
                                                        "bilan": r, "mesures": mesures}, indent=1, ensure_ascii=False), encoding="utf-8")
    dire(r)
    print(f"\n{sortie / 'comparaison.json'}")


if __name__ == "__main__":
    a = [x for x in sys.argv[1:] if not x.startswith("--")]
    if not a:
        sys.exit(__doc__)
    comparer(a[0])
