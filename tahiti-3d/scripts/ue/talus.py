"""Étape « talus » : plantes, racines et pierres des talus, bord des routes au-dessus du vide, rigoles et garde-corps (98_talus.py).
Reprend les matières des étapes « sol », « habillage » et « vegetation ». Tout est déduit et disparaît dans la vue Provenance. Rien n'arrête le marcheur."""
import json

import unreal
from commun import PRODUITS

from .base import DOSSIER, dire, eal, enregistrer, importer, instance, poser
from .habillage import ETIQUETTE, modele, nanite
from .jardin import matiere


def faire(acteurs, pipe):
    faits, muret = [], matiere("M_Muret")
    habits = {"Sol": matiere("MI_Sol_Pilote"), "Muret": muret, "Bordure": muret, "Metal": matiere("Objets/MI_cloture_Metal")}
    for t in json.loads((PRODUITS / "gltf" / "habillage_talus.json").read_text(encoding="utf-8"))["tuiles"]:
        f = PRODUITS / "gltf" / t["fichier"]
        chemin, marque = f"{DOSSIER}/Habillage/{f.stem}", f"{f.stat().st_size} {f.stat().st_mtime_ns} v1"
        s = unreal.load_asset(chemin) if eal.does_asset_exist(chemin) else None
        if not s or eal.get_metadata_tag(s, "Source") != marque:
            importer(f, f"{DOSSIER}/Habillage", pipe)
            s = unreal.load_asset(chemin)
            assert isinstance(s, unreal.StaticMesh), f"{f.stem} : maillage absent"
            for i, x in enumerate(s.static_materials):
                s.set_material(i, habits[str(x.material_slot_name)])
            nanite(s, .2)
            eal.set_metadata_tag(s, "Source", marque)
            faits.append(s)
        a = poser(acteurs, s, f.stem, unreal.Vector(*t["position_unreal_cm"]), ETIQUETTE)
        a.set_editor_property("tags", [ETIQUETTE, "etape_talus"])
        a.static_mesh_component.set_collision_enabled(unreal.CollisionEnabled.NO_COLLISION)
    source = PRODUITS / "modeles" / "talus"
    for o in json.loads((source / "talus.json").read_text(encoding="utf-8"))["objets"]:
        k = {n.capitalize(): (*v, 1) for n, v in o["couleurs"].items()}
        habits = {"Muret": muret, "Feuillage": instance(f"Arbres/MI_talus_{o['genre']}_F", matiere("M_Feuillage"), vecteurs={n: v for n, v in k.items() if n != "Ecorce"}, nombres={"Floraison": 0.}),
                  "Ecorce": instance(f"Arbres/MI_talus_{o['genre']}_E", matiere("M_Ecorce"), vecteurs={"Ecorce": k["Ecorce"]}, nombres={"Crevasse": 0.})}
        s = modele(source / o["fichier"], "Arbres", o["nom"], habits, pipe)
        faits += [s] if s else []
    for s in faits:
        enregistrer(s)
    dire(f"talus : {len(faits)} maillages refaits")
