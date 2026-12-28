"""Construit la carte Unreal à partir des tuiles glTF. S'exécute DANS l'éditeur (Python d'Unreal, sans fenêtre).

Lancé par 63_construire.py importer. Tout /Game/Tahiti est refait : ne rien y modifier à la main.
Variable TAHITI_ETAPES=sol,mer,ciel : garde les tuiles et refait seulement ces étapes, en une ou deux minutes chacune (scripts/ue).
Variable TAHITI_ESSAI=1 : seulement 1 km² autour du port et du front de mer, pour le test du terrain.
"""
import json
import os
import sys
import time
from pathlib import Path

import unreal

sys.path.insert(0, str(Path(__file__).resolve().parent))
from commun import PRODUITS  # noqa: E402
from ue import bati, ciel, feux, habillage, herbe, jardin, mer, sol, talus, vegetation, vie  # noqa: E402
from ue.base import DOSSIER, collection, dire, eal, enregistrer, importer, mel, poser  # noqa: E402

ESSAI = os.environ.get("TAHITI_ESSAI") == "1"
ETAPES = [e for e in os.environ.get("TAHITI_ETAPES", "").split(",") if e]
ESSAI_BOITE = (226600, 8058900, 227700, 8060000)     # est, nord : front de mer et port
PHOTOS = {"MI_Sol_Pilote": "T_Sol_Couleur", "MI_Sol_Horizon": "T_Horizon_Couleur", "MI_Toit": "T_Toits"}      # matière : photo
LOT = 12                                    # tuiles construites en même temps, puis enregistrées
RESIDENCE = 1024                            # Ko de chaque maillage gardés en mémoire, quelle que soit la distance
PRECISION_NANITE = 4                        # pas de 1/16 cm
# ---------- import

def pipeline_maillage():
    p = unreal.InterchangeGenericAssetsPipeline()
    c, m = p.common_meshes_properties, p.mesh_pipeline
    c.recompute_normals = c.recompute_tangents = False
    m.build_nanite = False          # réglé ensuite, avec le maillage de collision
    m.distance_field_resolution_scale = 0       # idem : 10 à 20 s par tuile, à ne calculer qu'une fois
    m.generate_lightmap_u_vs = False
    m.collision = False
    p.material_pipeline.import_materials = False
    p.material_pipeline.texture_pipeline.import_textures = False
    return p


def regler(maillage, matieres, champ):
    """Nanite sans perte, et collision sur le maillage complet : le clic lit l'altitude exacte. La construction part en arrière-plan.
    champ : finesse du champ de distance, qui sert à la lumière indirecte. 0 pour l'horizon, trop loin pour en recevoir."""
    unreal.load_module("StaticMeshEditor")
    e = unreal.get_editor_subsystem(unreal.StaticMeshEditorSubsystem)
    maillage.get_editor_property("body_setup").set_editor_property("collision_trace_flag", unreal.CollisionTraceFlag.CTF_USE_COMPLEX_AS_SIMPLE)
    for i, s in enumerate(maillage.static_materials):
        maillage.set_material(i, matieres.get(str(s.material_slot_name)) or next(iter(matieres.values())))
    n = e.get_nanite_settings(maillage)
    n.enabled = True
    n.position_precision = PRECISION_NANITE
    n.fallback_target = unreal.NaniteFallbackTarget.PERCENT_TRIANGLES
    n.fallback_percent_triangles = 1.0
    n.set_editor_property("target_minimum_residency_in_kb", RESIDENCE)          # toujours en mémoire : sans cela, une ville abordée en volant montrait des éclats à la place des maisons
    e.set_nanite_settings(maillage, n, apply_changes=False)
    c = e.get_lod_build_settings(maillage, 0)
    c.distance_field_resolution_scale = champ
    e.set_lod_build_settings(maillage, 0, c)        # lance la construction, avec tous les réglages d'un coup


# ---------- carte

def verifier():
    for i, nom in PHOTOS.items():
        t = mel.get_material_instance_texture_parameter_value(unreal.load_asset(f"{DOSSIER}/{i}"), "Photo")
        assert t and t.get_name() == nom, f"{i} : photo {t and t.get_name()} au lieu de {nom}"
        assert (Path(unreal.Paths.project_content_dir()) / Path(t.get_path_name().split(".")[0]).relative_to("/Game")).with_suffix(".uasset").exists(), \
            f"{nom} : pas enregistrée"


# ---------- carte

def tuiles():
    """(fichier, matières, étiquette, position en cm)"""
    g = PRODUITS / "gltf"
    r = []
    for t in json.loads((g / "terrain.json").read_text(encoding="utf-8"))["tuiles"]:
        r.append((t, "horizon" if t["fichier"].startswith("horizon") else "terrain", "Sol"))
    for t in json.loads((g / "batiments.json").read_text(encoding="utf-8"))["tuiles"]:
        r.append((t, "bati", "Bati"))
    if ESSAI:
        o, s, e, n = ESSAI_BOITE
        demi = {"terrain": 256, "bati": 100}
        r = [x for x in r if x[1] in demi and o - demi[x[1]] < x[0]["est"] < e + demi[x[1]] and s - demi[x[1]] < x[0]["nord"] < n + demi[x[1]]]
    return r


CIEL = (unreal.DirectionalLight, unreal.SkyAtmosphere, unreal.SkyLight, unreal.PostProcessVolume, unreal.VolumetricCloud, unreal.ExponentialHeightFog)
FAIRE = {"sol": lambda acteurs, pipe: sol.faire(), "mer": mer.faire, "ciel": ciel.faire, "vegetation": vegetation.faire, "habillage": habillage.faire,
         "herbe": herbe.faire, "vie": vie.faire, "feux": feux.faire, "jardin": jardin.faire, "talus": talus.faire,
         "terrain": lambda acteurs, pipe: [bati.refaire(g, {"Terrain": unreal.load_asset(f"{DOSSIER}/{m}")}, champ, pipe, tuiles(), regler)
                                           for g, m, champ in (("terrain", "MI_Sol_Pilote", 1), ("horizon", "MI_Sol_Horizon", 0))],
         "bati": lambda acteurs, pipe: bati.refaire("bati", bati.matieres(), 1, pipe, tuiles(), regler)}


def est_tuile(a):
    """Tuile de terrain ou de bâtiments. Un pont porte aussi l'étiquette Sol, pour qu'on marche dessus, mais vient de l'habillage."""
    return (a.actor_has_tag("Sol") or a.actor_has_tag("Bati")) and not a.actor_has_tag("etape_habillage")


def etapes(noms):
    """Refait quelques étapes sur la carte existante. Chacune ne détruit que ses propres acteurs."""
    debut = time.time()
    niveau = unreal.get_editor_subsystem(unreal.LevelEditorSubsystem)
    acteurs = unreal.get_editor_subsystem(unreal.EditorActorSubsystem)
    assert niveau.load_level(f"{DOSSIER}/Papeete"), "carte absente : lancer l'import complet"
    tous = acteurs.get_all_level_actors()
    # Unreal ne distingue pas les majuscules : sans préfixe, l'étape « sol » effacerait les tuiles « Sol »
    for a in tous:
        if any(a.actor_has_tag("etape_" + e) for e in noms) or ("ciel" in noms and isinstance(a, CIEL)) or ("mer" in noms and a.get_actor_label() == "Mer"):
            acteurs.destroy_actor(a)
    for e in noms:
        FAIRE[e](acteurs, pipeline_maillage())
        dire(f"étape {e} : {time.time() - debut:.0f} s")
    attendues = {Path(t["fichier"]).stem: (t, genre, etiquette) for t, genre, etiquette in tuiles()}
    presentes = {a.get_actor_label(): a for a in acteurs.get_all_level_actors() if est_tuile(a)}
    for nom in presentes.keys() - attendues.keys():         # les bâtiments d'une tuile ont pu tous passer dans la voisine
        acteurs.destroy_actor(presentes[nom])
        dire("retirée :", nom)
    for nom in attendues.keys() - presentes.keys():         # nouvelle, ou importée mais absente de la carte
        t, genre, etiquette = attendues[nom]
        assert eal.does_asset_exist(f"{DOSSIER}/{genre}/{nom}"), f"tuile {nom} pas encore importée : ajouter l'étape {genre}"
        poser(acteurs, unreal.load_asset(f"{DOSSIER}/{genre}/{nom}"), nom, unreal.Vector(*t["position_unreal_cm"]), etiquette)
        dire("posée :", nom)
    n = sum(est_tuile(a) for a in acteurs.get_all_level_actors())
    assert n == len(tuiles()), f"{n} tuiles sur la carte au lieu de {len(tuiles())} : rien n'est enregistré"
    niveau.save_current_level()
    verifier()
    dire(f"{n} tuiles en place")
    dire(f"TERMINE en {time.time() - debut:.0f} s")


def main():
    debut = time.time()
    if eal.does_directory_exist(DOSSIER):
        eal.delete_directory(DOSSIER)
    eal.make_directory(DOSSIER)
    collection()
    sol.faire()
    sol_p, sol_h, _ = (unreal.load_asset(f"{DOSSIER}/{n}") for n in PHOTOS)
    matieres = {"terrain": {"Terrain": sol_p}, "horizon": {"Terrain": sol_h}, "bati": bati.matieres()}

    niveau = unreal.get_editor_subsystem(unreal.LevelEditorSubsystem)
    acteurs = unreal.get_editor_subsystem(unreal.EditorActorSubsystem)
    assert niveau.new_level(f"{DOSSIER}/Papeete"), "carte non créée"

    pipe = pipeline_maillage()
    for e in ("mer", "ciel", "vegetation", "habillage", "jardin", "talus", "herbe", "vie", "feux"):       # avant les tuiles : une erreur se voit tout de suite
        FAIRE[e](acteurs, pipe)
    acteurs.spawn_actor_from_class(unreal.PlayerStart, unreal.Vector(0, 0, 30000))
    liste = tuiles()
    dire(len(liste), "tuiles")
    for k in range(0, len(liste), LOT):
        lot = []
        for t, genre, etiquette in liste[k:k + LOT]:
            nom, dossier = Path(t["fichier"]).stem, f"{DOSSIER}/{genre}"
            importer(PRODUITS / "gltf" / t["fichier"], dossier, pipe)
            maillage = unreal.load_asset(f"{dossier}/{nom}")
            assert isinstance(maillage, unreal.StaticMesh), f"{nom} : maillage absent, reçu {eal.list_assets(dossier)[:5]}"
            regler(maillage, matieres[genre], 0 if genre == "horizon" else 1)
            eal.set_metadata_tag(maillage, "Source", bati.version(PRODUITS / "gltf" / t["fichier"]))
            lot.append((maillage, nom, t, etiquette))
        for maillage, nom, t, etiquette in lot:
            enregistrer(maillage)         # attend la fin de sa construction
            poser(acteurs, maillage, nom, unreal.Vector(*t["position_unreal_cm"]), etiquette)
        niveau.save_current_level()
        del lot, maillage
        unreal.SystemLibrary.collect_garbage()
        dire(f"{min(k + LOT, len(liste))}/{len(liste)}, {time.time() - debut:.0f} s")
    eal.save_directory(DOSSIER)
    verifier()
    dire(f"TERMINE en {time.time() - debut:.0f} s")


etapes(ETAPES) if ETAPES else main()
