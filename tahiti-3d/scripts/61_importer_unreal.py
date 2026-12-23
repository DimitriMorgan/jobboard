"""Construit la carte Unreal à partir des tuiles glTF. S'exécute DANS l'éditeur (Python d'Unreal, sans fenêtre).

Lancé par 63_construire.py importer. Tout /Game/Tahiti est refait : ne rien y modifier à la main.
Variable TAHITI_DECOR=1 : garde les tuiles et refait seulement la photo du sol, la mer et la lumière, en une minute.
Variable TAHITI_ESSAI=1 : seulement 1 km² autour du port et du front de mer, pour le test du terrain.
"""
import json
import math
import os
import sys
import time
from pathlib import Path

import unreal

sys.path.insert(0, str(Path(__file__).resolve().parent))
from commun import CARRE, CARRE_X0, CARRE_Y0, HORIZON_NX, HORIZON_NY, HORIZON_X0, HORIZON_Y0, ORIGINE, PAS_H, PRODUITS  # noqa: E402

DOSSIER = "/Game/Tahiti"
ESSAI = os.environ.get("TAHITI_ESSAI") == "1"
DECOR = os.environ.get("TAHITI_DECOR") == "1"
ESSAI_BOITE = (226600, 8058900, 227700, 8060000)     # est, nord : front de mer et port
VARIANTES = {"MI_Sol_Pilote": "sol_pilote", "MI_Sol_Horizon": "sol_horizon", "MI_Toit": "sol_pilote"}      # matière : photo
LOT = 12                                    # tuiles construites en même temps, puis enregistrées
PRECISION_NANITE = 4                        # pas de 1/16 cm
# Éclairage fixe de la phase 1 : 21 juin, 15 h à Papeete (UTC-10). Le soleil vient de la mer et éclaire les montagnes.
LON, LAT, JOUR, HEURE_UTC, CONVERGENCE = -149.567, -17.54, 172, 25.0, 0.774

eal = unreal.EditorAssetLibrary
mel = unreal.MaterialEditingLibrary
outils = unreal.AssetToolsHelpers.get_asset_tools()


def dire(*a):
    unreal.log("TAHITI " + " ".join(map(str, a)))


# ---------- import

def importer(source, dossier, pipeline=None):
    p = unreal.ImportAssetParameters()
    p.is_automated = True
    p.replace_existing = True
    if pipeline:
        p.override_pipelines = [unreal.SoftObjectPath(pipeline.get_path_name())]
    g = unreal.InterchangeManager.get_interchange_manager_scripted()
    if not g.import_asset(dossier, unreal.InterchangeManager.create_source_data(str(source)), p):
        raise RuntimeError(f"import refusé : {source}")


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
    e.set_nanite_settings(maillage, n, apply_changes=False)
    c = e.get_lod_build_settings(maillage, 0)
    c.distance_field_resolution_scale = champ
    e.set_lod_build_settings(maillage, 0, c)        # lance la construction, avec tous les réglages d'un coup


# ---------- matières

def noeud(m, classe, x, y, **k):
    e = mel.create_material_expression(m, classe, x, y)
    for nom, v in k.items():
        e.set_editor_property(nom, v)
    return e


def couleur(h):
    """#rrvvbb -> couleur linéaire"""
    c = [int(h[i:i + 2], 16) / 255 for i in (1, 3, 5)]
    return [v / 12.92 if v <= .04045 else ((v + .055) / 1.055) ** 2.4 for v in c]


PAL_SOL = ["#000000", "#d8d3c6", "#c4ad78", "#9db58d", "#86a9bd", "#6685a0", "#b7a7cb"]     # comme TahitiDonnees.cpp
PAL_BATI = ["#000000", "#12907f", "#efa31b", "#d3246c", "#5b57c9"]


def collection():
    c = outils.create_asset("MPC_Tahiti", DOSSIER, unreal.MaterialParameterCollection, unreal.MaterialParameterCollectionFactoryNew())
    p = unreal.CollectionScalarParameter()
    p.set_editor_property("parameter_name", "Provenance")
    p.set_editor_property("default_value", 0.0)
    c.set_editor_property("scalar_parameters", [p])
    eal.save_loaded_asset(c)
    return c


def matiere(nom, mpc, palette, multiple, rendu, textures=True):
    """rendu : code HLSL qui rend la couleur à partir de Photo (satellite) et Teinte (0 à 1, propre au bâtiment)."""
    m = outils.create_asset(nom, DOSSIER, unreal.Material, unreal.MaterialFactoryNew())
    sommet = noeud(m, unreal.MaterialExpressionVertexColor, -1200, 400)
    entrees = [("Code", sommet, "R"), ("Teinte", sommet, "G")]
    if textures:
        pos = noeud(m, unreal.MaterialExpressionWorldPosition, -1900, 0)
        xy = noeud(m, unreal.MaterialExpressionComponentMask, -1700, 0, r=True, g=True, b=False, a=False)
        coin = noeud(m, unreal.MaterialExpressionVectorParameter, -1900, 150, parameter_name="Coin")
        taille = noeud(m, unreal.MaterialExpressionVectorParameter, -1900, 350, parameter_name="Taille", default_value=unreal.LinearColor(1, 1, 1, 1))
        mc, mt = (noeud(m, unreal.MaterialExpressionComponentMask, -1700, y, r=True, g=True, b=False, a=False) for y in (150, 350))
        moins, div = noeud(m, unreal.MaterialExpressionSubtract, -1500, 50), noeud(m, unreal.MaterialExpressionDivide, -1350, 100)
        photo = noeud(m, unreal.MaterialExpressionTextureSampleParameter2D, -1200, 0, parameter_name="Photo",
                      sampler_source=unreal.SamplerSourceMode.SSM_CLAMP_WORLD_GROUP_SETTINGS)
        for a, sa, b, eb in ((pos, "", xy, ""), (coin, "", mc, ""), (taille, "", mt, ""), (xy, "", moins, "A"), (mc, "", moins, "B"),
                             (moins, "", div, "A"), (mt, "", div, "B"), (div, "", photo, "UVs")):
            assert mel.connect_material_expressions(a, sa, b, eb), (nom, b.get_name(), eb)
        entrees.append(("Photo", photo, "RGB"))
    prov = noeud(m, unreal.MaterialExpressionCollectionParameter, -1200, 650, collection=mpc, parameter_name="Provenance")
    entrees.append(("Provenance", prov, ""))
    pal = ", ".join("float3({:.4f}, {:.4f}, {:.4f})".format(*couleur(c)) for c in palette)
    code = (f"const float3 Palette[{len(palette)}] = {{{pal}}};\n"
            f"int C = clamp(int(round(Code * 255.0 / {multiple}.0)), 0, {len(palette) - 1});\n"
            f"float3 K = {rendu};\nreturn lerp(K, Palette[C], Provenance);")
    k = noeud(m, unreal.MaterialExpressionCustom, -700, 200, code=code, output_type=unreal.CustomMaterialOutputType.CMOT_FLOAT3,
              description=nom)
    l = []
    for n, _, _ in entrees:
        i = unreal.CustomInput()
        i.set_editor_property("input_name", n)
        l.append(i)
    k.set_editor_property("inputs", l)
    for n, e, s in entrees:
        assert mel.connect_material_expressions(e, s, k, n), (nom, n)
    mel.connect_material_property(k, "", unreal.MaterialProperty.MP_BASE_COLOR)
    for v, p, y in ((.95, unreal.MaterialProperty.MP_ROUGHNESS, 500), (.25, unreal.MaterialProperty.MP_SPECULAR, 600)):
        mel.connect_material_property(noeud(m, unreal.MaterialExpressionConstant, -400, y, r=v), "", p)
    mel.recompile_material(m)
    eal.save_loaded_asset(m)
    return m


def variante(nom, parent, photo, cadre):
    """cadre : ouest, nord, largeur, hauteur, en mètres"""
    i = outils.create_asset(nom, DOSSIER, unreal.MaterialInstanceConstant, unreal.MaterialInstanceConstantFactoryNew())
    mel.set_material_instance_parent(i, parent)
    o, n, l, h = cadre
    mel.set_material_instance_vector_parameter_value(i, "Coin", unreal.LinearColor(100 * (o - ORIGINE[0]), 100 * (ORIGINE[1] - n), 0, 0))
    mel.set_material_instance_vector_parameter_value(i, "Taille", unreal.LinearColor(100 * l, 100 * h, 1, 1))
    mel.set_material_instance_texture_parameter_value(i, "Photo", photo)
    eal.save_loaded_asset(i)
    return i


def photos():
    """Photo satellite du sol, enregistrée tout de suite : une texture perdue est remplacée en silence par une image par défaut."""
    r = {}
    for nom in ("sol_pilote", "sol_horizon"):
        importer(PRODUITS / "unreal" / f"{nom}.png", DOSSIER)
        r[nom] = unreal.load_asset(f"{DOSSIER}/{nom}")
        assert isinstance(r[nom], unreal.Texture2D), f"texture absente : {nom}"
        eal.save_loaded_asset(r[nom])
    return r


def verifier():
    for i, nom in VARIANTES.items():
        t = mel.get_material_instance_texture_parameter_value(unreal.load_asset(f"{DOSSIER}/{i}"), "Photo")
        assert t and t.get_name() == nom, f"{i} : photo {t and t.get_name()} au lieu de {nom}"
        assert (Path(unreal.Paths.project_content_dir()) / "Tahiti" / f"{nom}.uasset").exists(), f"{nom} : pas enregistrée"


def eau():
    """Eau provisoire : absorption générique, à remplacer en phase 2 par les propriétés mesurées du lagon."""
    if eal.does_asset_exist(f"{DOSSIER}/M_Mer"):
        m = unreal.load_asset(f"{DOSSIER}/M_Mer")
        m.set_editor_property("shading_model", unreal.MaterialShadingModel.MSM_DEFAULT_LIT)
        mel.delete_all_material_expressions(m)
    else:
        m = outils.create_asset("M_Mer", DOSSIER, unreal.Material, unreal.MaterialFactoryNew())
    # Les constantes d'abord : Unreal recompile à chaque réglage, et refuse la sortie d'eau tant qu'elle n'a pas ses entrées.
    entrees = {broche: noeud(m, unreal.MaterialExpressionConstant3Vector, -600, y, constant=unreal.LinearColor(*v, 0))
               for v, broche, y in (((.0004, .0011, .0014), "ScatteringCoefficients", 300), ((.0045, .0009, .0005), "AbsorptionCoefficients", 450))}
    s = noeud(m, unreal.MaterialExpressionSingleLayerWaterMaterialOutput, -200, 400)
    for broche, c in entrees.items():
        if not mel.connect_material_expressions(c, "", s, broche):
            raise RuntimeError(f"eau : broche {broche}, parmi {mel.get_material_expression_input_names(s)}")
    for v, p, y in ((.12, unreal.MaterialProperty.MP_ROUGHNESS, 0), (.5, unreal.MaterialProperty.MP_SPECULAR, 100)):
        mel.connect_material_property(noeud(m, unreal.MaterialExpressionConstant, -400, y, r=v), "", p)
    m.set_editor_property("shading_model", unreal.MaterialShadingModel.MSM_SINGLE_LAYER_WATER)
    mel.recompile_material(m)
    eal.save_loaded_asset(m)
    return m


# ---------- lumière

def soleil():
    """Hauteur et azimut (degrés, depuis le nord géographique). Précision de l'ordre du degré, suffisante ici."""
    d = math.radians(-23.44) * math.cos(2 * math.pi * (JOUR + 10) / 365)
    b = 2 * math.pi * (JOUR - 81) / 364
    equation = 9.87 * math.sin(2 * b) - 7.53 * math.cos(b) - 1.5 * math.sin(b)      # minutes
    h = math.radians(15 * (HEURE_UTC + LON / 15 + equation / 60 - 12))
    f = math.radians(LAT)
    haut = math.asin(math.sin(f) * math.sin(d) + math.cos(f) * math.cos(d) * math.cos(h))
    az = math.atan2(-math.sin(h) * math.cos(d), math.cos(f) * math.sin(d) - math.sin(f) * math.cos(d) * math.cos(h))
    return math.degrees(haut), math.degrees(az) % 360


def ambiance(acteurs):
    haut, az = soleil()
    a, h = math.radians(az - CONVERGENCE), math.radians(haut)
    vers = unreal.Vector(math.sin(a) * math.cos(h), -math.cos(a) * math.cos(h), math.sin(h))        # X est, Y sud
    dire(f"soleil : hauteur {haut:.1f}°, azimut {az:.1f}°")
    s = acteurs.spawn_actor_from_class(unreal.DirectionalLight, unreal.Vector(0, 0, 50000))
    s.set_actor_rotation((vers * -1).rotator(), False)
    c = s.light_component
    c.set_mobility(unreal.ComponentMobility.MOVABLE)
    for k, v in {"intensity": 100000.0, "atmosphere_sun_light": True, "light_source_angle": .53,
                 "dynamic_shadow_distance_movable_light": 400000.0}.items():
        c.set_editor_property(k, v)
    acteurs.spawn_actor_from_class(unreal.SkyAtmosphere, unreal.Vector())
    l = acteurs.spawn_actor_from_class(unreal.SkyLight, unreal.Vector(0, 0, 50000)).light_component
    l.set_mobility(unreal.ComponentMobility.MOVABLE)
    l.set_editor_property("real_time_capture", True)
    # Pas de brume en plus : SkyAtmosphere voile déjà les lointains, et Moorea disparaissait.
    p = acteurs.spawn_actor_from_class(unreal.PostProcessVolume, unreal.Vector())
    p.set_editor_property("unbound", True)
    r = p.get_editor_property("settings")
    # Un peu sous le réglage automatique : il éclaircit une ville entourée de forêt jusqu'à brûler les murs.
    for k, v in {"auto_exposure_bias": -.35, "auto_exposure_min_brightness": 10.5, "auto_exposure_max_brightness": 15.5}.items():
        r.set_editor_property("override_" + k, True)
        r.set_editor_property(k, v)
    p.set_editor_property("settings", r)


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


def decor(acteurs, pipe):
    """Mer, lumière et point de départ."""
    if not ESSAI:
        importer(PRODUITS / "unreal" / "SM_Mer.glb", DOSSIER, pipe)
        mer = unreal.load_asset(f"{DOSSIER}/SM_Mer")
        mer.set_material(0, eau())
        eal.save_loaded_asset(mer)
        a = poser(acteurs, mer, "Mer", unreal.Vector(), "Mer")
        a.static_mesh_component.set_collision_enabled(unreal.CollisionEnabled.NO_COLLISION)
        a.static_mesh_component.set_cast_shadow(False)
    ambiance(acteurs)
    acteurs.spawn_actor_from_class(unreal.PlayerStart, unreal.Vector(0, 0, 30000))


def refaire_decor():
    debut = time.time()
    niveau = unreal.get_editor_subsystem(unreal.LevelEditorSubsystem)
    acteurs = unreal.get_editor_subsystem(unreal.EditorActorSubsystem)
    assert niveau.load_level(f"{DOSSIER}/Papeete"), "carte absente : lancer l'import complet"
    tous = acteurs.get_all_level_actors()
    tuile = [a for a in tous if a.actor_has_tag("Sol") or a.actor_has_tag("Bati")]
    for a in tous:
        if a not in tuile:
            acteurs.destroy_actor(a)
    dire(f"{len(tuile)} tuiles gardées sur {len(tuiles())}")
    assert len(tuile) == len(tuiles()), "carte incomplète : lancer l'import complet"
    photo = photos()
    for i, nom in VARIANTES.items():
        a = unreal.load_asset(f"{DOSSIER}/{i}")
        mel.set_material_instance_texture_parameter_value(a, "Photo", photo[nom])
        eal.save_loaded_asset(a)
    decor(acteurs, pipeline_maillage())
    niveau.save_current_level()
    eal.save_directory(DOSSIER)
    verifier()
    dire(f"TERMINE en {time.time() - debut:.0f} s")


def main():
    debut = time.time()
    if eal.does_directory_exist(DOSSIER):
        eal.delete_directory(DOSSIER)
    eal.make_directory(DOSSIER)
    photo = photos()
    mpc = collection()
    sol = matiere("M_Sol", mpc, PAL_SOL, 40, "Photo")
    # Le satellite a des pixels de 10 m : la teinte d'un toit n'est qu'indicative, d'où la couleur adoucie.
    toit = matiere("M_Toit", mpc, PAL_BATI, 60, "lerp(Photo, dot(Photo, float3(.3, .6, .1)).xxx, .35) * (.88 + .2 * Teinte) + .03")
    mur = matiere("M_Mur", mpc, PAL_BATI, 60, "float3(.50, .48, .43) * (.9 + .15 * Teinte)", textures=False)
    pilote = (CARRE_X0, CARRE_Y0 + CARRE, CARRE, CARRE)
    large = (HORIZON_X0, HORIZON_Y0 + HORIZON_NY * PAS_H, HORIZON_NX * PAS_H, HORIZON_NY * PAS_H)
    sol_p, sol_h = variante("MI_Sol_Pilote", sol, photo["sol_pilote"], pilote), variante("MI_Sol_Horizon", sol, photo["sol_horizon"], large)
    matieres = {"terrain": {"Terrain": sol_p}, "horizon": {"Terrain": sol_h},
                "bati": {"Toit": variante("MI_Toit", toit, photo["sol_pilote"], pilote), "Mur": mur}}

    niveau = unreal.get_editor_subsystem(unreal.LevelEditorSubsystem)
    acteurs = unreal.get_editor_subsystem(unreal.EditorActorSubsystem)
    assert niveau.new_level(f"{DOSSIER}/Papeete"), "carte non créée"

    pipe = pipeline_maillage()
    decor(acteurs, pipe)            # avant les tuiles : une erreur se voit tout de suite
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
            lot.append((maillage, nom, t, etiquette))
        for maillage, nom, t, etiquette in lot:
            eal.save_loaded_asset(maillage)         # attend la fin de sa construction
            poser(acteurs, maillage, nom, unreal.Vector(*t["position_unreal_cm"]), etiquette)
        niveau.save_current_level()
        del lot, maillage
        unreal.SystemLibrary.collect_garbage()
        dire(f"{min(k + LOT, len(liste))}/{len(liste)}, {time.time() - debut:.0f} s")
    eal.save_directory(DOSSIER)
    verifier()
    dire(f"TERMINE en {time.time() - debut:.0f} s")


def poser(acteurs, maillage, nom, position, etiquette):
    a = acteurs.spawn_actor_from_class(unreal.StaticMeshActor, position)
    a.static_mesh_component.set_static_mesh(maillage)
    a.set_actor_label(nom)
    a.set_editor_property("tags", [etiquette])
    return a


refaire_decor() if DECOR else main()
