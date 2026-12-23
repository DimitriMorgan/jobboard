"""Télécharge les données et calcule toute la maquette du pilote, dans l'ordre. Ni Docker ni GDAL à installer.

Usage : python scripts/tout.py            (tout)
        python scripts/tout.py --depuis 5 (reprend à l'étape 5)
Les téléchargements et conversions déjà faits ne sont pas refaits. Le détail s'enregistre dans calcul.log,
à côté des données. Sous Windows, tout s'écrit sur G:, fichiers temporaires compris.
"""
import os
import shutil
import subprocess
import sys
import time

from commun import DONNEES, RACINE

ETAPES = [
    ("Téléchargement des données", "00_telecharger.py", "--pilote"),
    ("OpenStreetMap", "02_openstreetmap.py"),
    ("Conversion du LiDAR", "05_shom_vers_laz.py"),
    ("Relief et fond marin", "30_relief.py"),
    ("Tuiles de terrain", "32_terrain_gltf.py"),
    ("Emprises et toits", "31_toits.py", "emprises", "points", "archive"),
    ("Bâtiments", "33_batiments.py"),
    ("Mesure de la précision", "34_precision.py"),
    ("Noms et usages", "35_usages.py"),
    ("Aperçu pour navigateur", "50_apercu_web.py"),
]
PLACE = 25      # Go libres demandés au départ


def main():
    debut = int(sys.argv[sys.argv.index("--depuis") + 1]) if "--depuis" in sys.argv else 1
    try:
        tmp = DONNEES / "tmp"
        tmp.mkdir(parents=True, exist_ok=True)
    except OSError as e:
        sys.exit(f"Impossible d'écrire dans {DONNEES} : {e}")
    libre = shutil.disk_usage(DONNEES).free / 1e9
    if debut == 1 and libre < PLACE:
        sys.exit(f"Il reste {libre:.0f} Go sur le disque de {DONNEES}, il en faut {PLACE}.")
    env = os.environ | {"PYTHONUTF8": "1", "PYTHONUNBUFFERED": "1", "TEMP": str(tmp), "TMP": str(tmp), "TMPDIR": str(tmp)}
    journal = DONNEES / "calcul.log"
    print(f"Données dans {DONNEES}. Détail dans {journal}.", flush=True)
    t0 = time.time()
    with open(journal, "a", encoding="utf-8") as j:
        for n, (nom, script, *options) in enumerate(ETAPES, 1):
            if n < debut:
                continue
            print(f"[{n}/{len(ETAPES)}] {nom}...", end=" ", flush=True)
            j.write(f"\n=== {n} {nom} {time.strftime('%Y-%m-%d %H:%M:%S')}\n")
            j.flush()
            t = time.time()
            code = subprocess.run([sys.executable, str(RACINE / "scripts" / script), *options], env=env, stdout=j,
                                  stderr=subprocess.STDOUT).returncode
            print(f"{'fait' if code == 0 else 'ÉCHEC'} en {(time.time() - t) / 60:.1f} min", flush=True)
            if code:
                fin = journal.read_text(encoding="utf-8", errors="replace").splitlines()[-12:]
                print("\n".join(fin))
                sys.exit(f"\nArrêt à l'étape {n}. Pour reprendre ensuite : python scripts/tout.py --depuis {n}")
    shutil.rmtree(tmp, ignore_errors=True)
    print(f"Terminé en {(time.time() - t0) / 60:.0f} min. Tuiles pour Unreal : {DONNEES / 'produits' / 'gltf'}")


if __name__ == "__main__":
    main()
