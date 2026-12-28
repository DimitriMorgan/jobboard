"""Étape « jardin » : quais, pontons, bateaux, cours et parcs (94_jardin.py, 94a_abords.py, 94b_jardin_poser.py). Reprend les matières des étapes « habillage » et « vegetation ».

Rien ici n'arrête le marcheur. Tout disparaît dans la vue Provenance, sauf les pontons relevés au laser.
"""
import json

import unreal
from commun import PRODUITS

from .base import DOSSIER, dire, eal, enregistrer, importer, instance, poser
from .habillage import ETIQUETTE, modele, nanite

SOURCE = PRODUITS / "modeles" / "jardin"


def matiere(chemin):
    m = unreal.load_asset(f"{DOSSIER}/{chemin}")
    assert m, f"matière absente : {chemin}. Lancer d'abord les étapes habillage et vegetation"
    return m


def faire(acteurs, pipe):
    faits = []
    muret, abords = matiere("M_Muret"), matiere("M_MurCloture")
    for genre in ("jardinponton", "jardinsol", "jardinosm", "jardinfil", "abords"):             # abords : piliers, allées, tours de maison (94a_abords.py)
        for t in json.loads((PRODUITS / "gltf" / f"habillage_{genre}.json").read_text(encoding="utf-8"))["tuiles"]:
            f = PRODUITS / "gltf" / t["fichier"]
            chemin, marque = f"{DOSSIER}/Habillage/{f.stem}", f"{f.stat().st_size} {f.stat().st_mtime_ns} v1"
            s = unreal.load_asset(chemin) if eal.does_asset_exist(chemin) else None
            if not s or eal.get_metadata_tag(s, "Source") != marque:
                importer(f, f"{DOSSIER}/Habillage", pipe)
                s = unreal.load_asset(chemin)
                assert isinstance(s, unreal.StaticMesh), f"{f.stem} : maillage absent"
                for i in range(len(s.static_materials)):
                    s.set_material(i, abords if genre == "abords" else muret)
                nanite(s, .2, genre != "jardinfil")                 # un cordage de 2 cm disparaît sous Nanite
                eal.set_metadata_tag(s, "Source", marque)
                faits.append(s)
            a = poser(acteurs, s, f.stem, unreal.Vector(*t["position_unreal_cm"]), ETIQUETTE)
            a.set_editor_property("tags", ([] if genre == "jardinponton" else [ETIQUETTE]) + ["etape_jardin"])
            c = a.static_mesh_component
            c.set_collision_enabled(unreal.CollisionEnabled.NO_COLLISION)
            if genre == "jardinfil":
                c.set_cull_distance(45000)
    for o in json.loads((SOURCE / "jardin.json").read_text(encoding="utf-8"))["objets"]:
        if o.get("plante"):
            k = {n.capitalize(): (*v, 1) for n, v in o["couleurs"].items()}
            habits = {"Feuillage": instance(f"Arbres/MI_jardin_{o['nom']}_F", matiere("M_Feuillage"), vecteurs={n: v for n, v in k.items() if n != "Ecorce"}, nombres={"Floraison": 0.},
                                           textures={"Limbe": matiere(f"Arbres/T_Limbe_{o['limbe']}")} if "limbe" in o else None),
                      "Ecorce": instance(f"Arbres/MI_jardin_{o['nom']}_E", matiere("M_Ecorce"), vecteurs={"Ecorce": k["Ecorce"]}, nombres={"Crevasse": 0.})}
        else:
            habits = {n: matiere(f"Objets/MI_{o['palette']}_{n}") for n in o["matieres"]}
        s = modele(SOURCE / o["fichier"], "Arbres" if o.get("plante") else "Objets", o["nom"], habits, pipe)
        faits += [s] if s else []
    f = PRODUITS / "modeles" / "pieds" / "pieds.json"                # 76c_pieds.py : terre, feuilles mortes et palmes tombées au pied des arbres
    for o in json.loads(f.read_text(encoding="utf-8"))["objets"] if f.exists() else []:
        k = {n.capitalize(): (*v, 1) for n, v in o["couleurs"].items()}
        habits = {"Muret": muret, "Feuillage": instance("Arbres/MI_pieds_F", matiere("M_Feuillage"), vecteurs={n: k[n] for n in ("Feuille", "Seche")}),
                  "Ecorce": instance("Arbres/MI_pieds_E", matiere("M_Ecorce"), vecteurs={"Ecorce": k["Ecorce"]})}
        s = modele(f.parent / o["fichier"], "Arbres", o["nom"], habits, pipe)
        faits += [s] if s else []
    for s in faits:
        enregistrer(s)
    dire(f"jardin : {len(faits)} maillages refaits")
