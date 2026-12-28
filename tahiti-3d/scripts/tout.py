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
    ("Emprises et toits", "31_toits.py", "emprises", "points", "archive", "reprises"),
    ("Fiches de façade", "45_facades.py"),
    ("Bâtiments", "33_batiments.py"),
    ("Tuiles de terrain", "32_terrain_gltf.py"),
    ("Mesure de la précision", "34_precision.py"),
    ("Noms et usages", "35_usages.py"),
    ("Aperçu pour navigateur", "50_apercu_web.py"),
    ("Sol, rues et brillance laser", "36_sol.py"),
    ("Couleurs du sol et des toits", "37_couleurs.py"),
    ("Arbres relevés", "73_arbres.py"),
    ("Lagon et océan", "39_lagon.py"),
    ("Rouleaux du récif", "39b_barre.py"),
    ("Montagnes", "41_montagnes.py"),
    ("Images du sol et des toits", "70_sol_textures.py"),
    ("Villes voisines", "42_couronne.py"),
    ("Conteneurs, grues et ouvrages du port", "43_port.py"),
    ("Matières de détail", "38_matieres.py"),
    ("Vagues", "71_vagues.py"),
    ("Nuages", "72_nuages.py"),
    ("Modèles d'arbres", "75_arbres_tahiti.py"),
    ("Ponts, viaduc et passerelle", "84_ponts.py"),
    ("Rues, murs et clôtures", "78_rues.py"),
    ("Brins d'herbe", "85_herbe.py"),
    ("Plantation", "76_planter.py"),
    ("Décor des villes voisines", "44_voisins.py"),
    ("Monuments modelés d'après le laser", "80_monuments.py"),
    ("Équipements des toits", "82_toitures.py"),
    ("Auvents du centre-ville", "81_auvents.py"),
    ("Volume des façades", "87_volumes.py"),
    ("Équipement des cuves du port", "97_port.py"),
    ("Enseignes d'OpenStreetMap", "89_enseignes.py"),
    ("Modèles de véhicules, bateaux et mobilier", "77_objets.py"),
    ("Pose des véhicules et du mobilier", "79_mobilier.py"),
    ("Mobilier relevé par OpenStreetMap", "83_mobilier_osm.py"),
    ("Arbres écartés des murs, des voitures et du mobilier", "76b_degager.py"),
    ("Circulation", "88_vie.py"),
    ("Personnages", "90_personnages.py"),
    ("Trottoirs et passants", "91_trottoirs.py"),
    ("Usure de la chaussée, avaloirs", "95_chaussee.py"),
    ("Visuels et modèles du petit mobilier des rues", "92_rue.py"),
    ("Pose du petit mobilier des rues", "92b_poser_rue.py"),
    ("Intérieurs, salissures et tags", "93_bati_images.py"),
    ("Linge, plantes, stores et coffrets", "93_bati.py"),
    ("Loggias et parements des murs", "93c_facades.py"),
    ("Portails, allées et tours de maison", "94a_abords.py"),
    ("Pas d'herbe sur les allées", "85_herbe.py", "champ"),
    ("Tôles pliées, chauffe-eau et murets des toits", "98_toits.py"),
    ("Lumières de la nuit", "96_nuit.py"),
    ("Modèles des quais, des cours et des parcs", "94_jardin.py"),
    ("Bateaux, marina, quais, cours et parcs", "94b_jardin_poser.py", "--marina"),
    ("Gens assis, à table et aux étals", "97_gens.py"),
    ("Terre, feuilles mortes et palmes au pied des arbres", "76c_pieds.py"),
    ("Caniveaux, reprises du goudron, taches et herbes des trottoirs", "98_sols.py"),
    ("Talus : plantes, bord des routes, rigoles et garde-corps", "98_talus.py"),
    ("Feux tricolores", "96_feux.py"),
    ("Tables pour Unreal", "60_preparer_unreal.py"),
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
