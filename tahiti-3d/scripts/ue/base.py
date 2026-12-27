"""Outils communs aux étapes d'import. S'exécute DANS l'éditeur Unreal."""
from pathlib import Path

import unreal
from commun import CARRE, CARRE_X0, CARRE_Y0, HORIZON_NX, HORIZON_NY, HORIZON_X0, HORIZON_Y0, ORIGINE, PAS_H, PRODUITS

DOSSIER = "/Game/Tahiti"
TRAVAIL_UE = PRODUITS / "unreal"
PILOTE = (CARRE_X0, CARRE_Y0 + CARRE, CARRE, CARRE)         # ouest, nord, largeur, hauteur
LARGE = (HORIZON_X0, HORIZON_Y0 + HORIZON_NY * PAS_H, HORIZON_NX * PAS_H, HORIZON_NY * PAS_H)

eal = unreal.EditorAssetLibrary
mel = unreal.MaterialEditingLibrary
outils = unreal.AssetToolsHelpers.get_asset_tools()
MP = unreal.MaterialProperty
TEINTE_CIEL = 255, 247, 222         # lumière diffuse du ciel (sRGB) : voir ciel.py. La mer la retire de son reflet, voir mer.py
F1, F2, F3, F4 = (getattr(unreal.CustomMaterialOutputType, f"CMOT_FLOAT{i}") for i in (1, 2, 3, 4))


def dire(*a):
    unreal.log("TAHITI " + " ".join(map(str, a)))


def importer(source, dossier, pipeline=None):
    p = unreal.ImportAssetParameters()
    p.is_automated = True
    p.replace_existing = True
    if pipeline:
        p.override_pipelines = [unreal.SoftObjectPath(pipeline.get_path_name())]
    g = unreal.InterchangeManager.get_interchange_manager_scripted()
    if not g.import_asset(dossier, unreal.InterchangeManager.create_source_data(str(source)), p):
        raise RuntimeError(f"import refusé : {source}")


def enregistrer(a):
    """Unreal ne fait que noter un enregistrement refusé, et continue. Ici, il arrête l'import."""
    if a is None or not eal.save_loaded_asset(a):
        raise RuntimeError(f"enregistrement refusé : {a and a.get_path_name()}")


def texture(fichier, dossier, genre="couleur", taille=0, entiere=True):
    """Importe et enregistre aussitôt : une texture perdue est remplacée en silence par une image par défaut.
    entiere : toujours chargée au complet. Les images posées par la position dans la scène en ont besoin : Unreal juge leur
    finesse utile sur les UV du maillage, qui n'ont rien à voir, et n'en garde sinon que la version floue.
    genre : couleur, normale, masques (valeurs brutes), detail (valeurs brutes et rugosité en alpha)."""
    nom, f = Path(fichier).stem, Path(fichier).stat()
    marque = f"{f.st_size} {f.st_mtime_ns} {genre} {taille} {entiere}"
    chemin = f"{dossier}/{nom}"
    if eal.does_asset_exist(chemin):                # inchangée : la réimporter coûterait une minute pour rien
        t = unreal.load_asset(chemin)
        if isinstance(t, unreal.Texture2D) and eal.get_metadata_tag(t, "Source") == marque:
            return t
    importer(fichier, dossier)
    t = unreal.load_asset(f"{dossier}/{nom}")
    assert isinstance(t, unreal.Texture2D), f"texture absente : {nom}"
    comp = unreal.TextureCompressionSettings
    t.set_editor_property("compression_settings", {"couleur": comp.TC_DEFAULT, "normale": comp.TC_NORMALMAP,
                                                   "masques": comp.TC_MASKS, "detail": comp.TC_BC7}[genre])
    t.set_editor_property("srgb", genre == "couleur")
    t.set_editor_property("never_stream", entiere)
    if taille:
        t.set_editor_property("max_texture_size", taille)
    eal.set_metadata_tag(t, "Source", marque)
    enregistrer(t)
    return t


def refaire_matiere(nom):
    """Matière vide, au même endroit : ceux qui l'utilisent (tuiles, instances) gardent leur lien."""
    chemin = f"{DOSSIER}/{nom}"
    if eal.does_asset_exist(chemin):
        m = unreal.load_asset(chemin)
        m.set_editor_property("shading_model", unreal.MaterialShadingModel.MSM_DEFAULT_LIT)
        mel.delete_all_material_expressions(m)
        return m
    return outils.create_asset(nom, DOSSIER, unreal.Material, unreal.MaterialFactoryNew())


def noeud(m, classe, x=0, y=0, **k):
    e = mel.create_material_expression(m, classe, x, y)
    for nom, v in k.items():
        e.set_editor_property(nom, v)
    return e


def relier(a, sortie, b, entree):
    if not mel.connect_material_expressions(a, sortie, b, entree):
        raise RuntimeError(f"branchement refusé : {a.get_name()}.{sortie} -> {b.get_name()}.{entree}, parmi {mel.get_material_expression_input_names(b)}")


def sortir(e, sortie, propriete):
    if not mel.connect_material_property(e, sortie, propriete):
        raise RuntimeError(f"sortie refusée : {e.get_name()}.{sortie} -> {propriete}")


def hlsl(m, code, entrees, sorties=None, rend=None, x=-400, y=0, nom="Calcul"):
    """Nœud de code. entrees : {nom: (nœud, broche)}. sorties : {nom: type}, à écrire dans le code en plus du retour."""
    k = noeud(m, unreal.MaterialExpressionCustom, x, y, code=code, output_type=rend or F3, description=nom)
    l = []
    for n in entrees:
        i = unreal.CustomInput()
        i.set_editor_property("input_name", n)
        l.append(i)
    k.set_editor_property("inputs", l)
    s = []
    for n, t in (sorties or {}).items():
        o = unreal.CustomOutput()
        o.set_editor_property("output_name", n)
        o.set_editor_property("output_type", t)
        s.append(o)
    k.set_editor_property("additional_outputs", s)
    for n, (e, broche) in entrees.items():
        relier(e, broche, k, n)
    return k


def lire_texture(m, nom, uv, defaut=None, genre="couleur", x=-1200, y=0, parametre=True):
    """Lecture d'une texture. Répétition et filtrage partagés : une matière est limitée à 16 lecteurs."""
    t = unreal.MaterialSamplerType
    e = noeud(m, unreal.MaterialExpressionTextureSampleParameter2D if parametre else unreal.MaterialExpressionTextureSample, x, y)
    if parametre:
        e.set_editor_property("parameter_name", nom)
    if defaut:
        e.set_editor_property("texture", defaut)
    e.set_editor_property("sampler_source", unreal.SamplerSourceMode.SSM_WRAP_WORLD_GROUP_SETTINGS)
    e.set_editor_property("sampler_type", {"couleur": t.SAMPLERTYPE_COLOR, "normale": t.SAMPLERTYPE_NORMAL, "masques": t.SAMPLERTYPE_MASKS,
                                           "detail": t.SAMPLERTYPE_LINEAR_COLOR}[genre])
    if uv:
        relier(uv[0], uv[1], e, "UVs")
    return e


def terminer(m):
    """Une matière en erreur ne se voit pas à l'import : l'objet disparaît seulement à l'écran. D'où l'arrêt ici."""
    fautes = list(mel.recompile_material(m) or [])
    if fautes:
        raise RuntimeError(f"{m.get_name()} ne compile pas : " + " | ".join(dict.fromkeys(fautes)))
    s = mel.get_statistics(m)                       # attend la compilation complète, et lève une erreur si elle échoue
    if s.num_pixel_shader_instructions <= 0:
        raise RuntimeError(f"{m.get_name()} : aucune instruction compilée")
    dire(f"{m.get_name()} : {s.num_pixel_shader_instructions} instructions, {s.num_samplers} lecteurs de texture")
    enregistrer(m)
    return m


def instance(nom, parent, textures=None, vecteurs=None, nombres=None):
    """nom : peut contenir un sous-dossier, « Arbres/MI_x »."""
    chemin = f"{DOSSIER}/{nom}"
    dossier, court = chemin.rsplit("/", 1)
    i = unreal.load_asset(chemin) if eal.does_asset_exist(chemin) else outils.create_asset(
        court, dossier, unreal.MaterialInstanceConstant, unreal.MaterialInstanceConstantFactoryNew())
    assert i, f"instance non créée : {nom}"
    mel.set_material_instance_parent(i, parent)
    for k, v in (textures or {}).items():
        mel.set_material_instance_texture_parameter_value(i, k, v)
        assert mel.get_material_instance_texture_parameter_value(i, k) == v, f"{nom} : {k} n'a pas pris {v.get_name()}"
    for k, v in (vecteurs or {}).items():
        mel.set_material_instance_vector_parameter_value(i, k, unreal.LinearColor(*v))
    for k, v in (nombres or {}).items():
        mel.set_material_instance_scalar_parameter_value(i, k, v)
    mel.update_material_instance(i)
    enregistrer(i)
    return i


def cadre(c):
    """Coin nord-ouest et taille d'une image, en cm dans la scène"""
    o, n, l, h = c
    return {"Coin": (100 * (o - ORIGINE[0]), 100 * (ORIGINE[1] - n), 0, 0), "Taille": (100 * l, 100 * h, 1, 1)}


def collection():
    """Réglages lus par toutes les matières : Provenance (0 ou 1), Nuit (0 à 1, plus entre chien et loup), et la part de foyers, de bureaux et de vitrines
    éclairés à cette heure (TahitiCiel.cpp)."""
    chemin = f"{DOSSIER}/MPC_Tahiti"
    c = unreal.load_asset(chemin) if eal.does_asset_exist(chemin) else outils.create_asset(
        "MPC_Tahiti", DOSSIER, unreal.MaterialParameterCollection, unreal.MaterialParameterCollectionFactoryNew())
    p = list(c.get_editor_property("scalar_parameters"))
    noms = [str(x.get_editor_property("parameter_name")) for x in p]
    for nom, defaut in (("Provenance", 0.), ("Nuit", 0.), ("Foyers", .4), ("Bureaux", .2), ("Vitrines", .5)):
        if nom not in noms:
            x = unreal.CollectionScalarParameter()
            x.set_editor_property("parameter_name", nom)
            x.set_editor_property("default_value", defaut)
            p.append(x)
    if len(p) != len(noms):
        c.set_editor_property("scalar_parameters", p)
        enregistrer(c)
    return c


LAMPES = """
[branch] if (Nuit <= 0.0) { return 0.0; }
// Lux au sol, calculés d'avance (96_nuit.py) : RVB ce qui reste allumé, alpha les vitrines du soir. Un mur lit le sol à 1,50 m devant lui.
float2 Uv = (P.xy + N.xy * 150.0 - Coin.xy) / Taille.xy;
float2 Bord = abs(Uv - 0.5);
float Soiree = saturate((Vitrines - 0.28) / 0.34);
float4 L = Texture2DSampleLevel(Carte, CarteSampler, Uv, 0);
float3 E = 48.0 * (L.rgb * L.rgb + L.a * L.a * Soiree * float3(1.0, 0.87, 0.72));
float Recu = 1.0;
[branch] if (N.z < 0.97)
{
    // D'où vient-elle ? La lumière monte vers sa lampe : la pente de l'image, lue vers le dehors du mur, donne la direction et la hauteur
    float2 Pas = float2(N.x < 0.0 ? -250.0 : 250.0, N.y < 0.0 ? -250.0 : 250.0) / Taille.xy;
    float4 A = Texture2DSampleLevel(Carte, CarteSampler, Uv + float2(Pas.x, 0.0), 0), B = Texture2DSampleLevel(Carte, CarteSampler, Uv + float2(0.0, Pas.y), 0);
    float2 Loin = 48.0 * (float2(A.g * A.g, B.g * B.g) + float2(A.a * A.a, B.a * B.a) * 0.87 * Soiree);
    float3 Vers = normalize(float3(clamp(Loin - E.g, -E.g, E.g) / (E.g + 0.4) * float2(N.x < 0.0 ? -1.7 : 1.7, N.y < 0.0 ? -1.7 : 1.7), 1.0));
    Recu = 0.75 * saturate(dot(N, Vers) * 0.85 + 0.15) / max(Vers.z, 0.5) + 0.25 * (0.6 + 0.4 * N.z);
}
return E * Recu / 3.14159 * Nuit * step(max(Bord.x, Bord.y), 0.5);
"""


def lampes(m, y=4200):
    """Lumière des lampadaires reçue ici, à multiplier par la couleur de l'objet. Une image (96_nuit.py) remplace des milliers de lampes."""
    c = cadre(PILOTE)
    carte = texture(TRAVAIL_UE / "sol" / "T_Nuit_Lumieres.png", f"{DOSSIER}/Sol", "detail")
    e = {"P": (noeud(m, unreal.MaterialExpressionWorldPosition, -1800, y), ""), "N": (noeud(m, unreal.MaterialExpressionVertexNormalWS, -1800, y + 100), ""),
         "Carte": (noeud(m, unreal.MaterialExpressionTextureObject, -1800, y + 200, texture=carte, sampler_type=unreal.MaterialSamplerType.SAMPLERTYPE_LINEAR_COLOR), ""),
         "Nuit": (noeud(m, unreal.MaterialExpressionCollectionParameter, -1800, y + 400, collection=collection(), parameter_name="Nuit"), ""),
         "Vitrines": (noeud(m, unreal.MaterialExpressionCollectionParameter, -1800, y + 900, collection=collection(), parameter_name="Vitrines"), "")}
    for i, n in enumerate(("Coin", "Taille")):
        e[n] = (noeud(m, unreal.MaterialExpressionConstant4Vector, -1800, y + 500 + 150 * i, constant=unreal.LinearColor(*c[n])), "")
    return hlsl(m, LAMPES, e, x=-1300, y=y, nom="Lampadaires"), ""


def poser(acteurs, maillage, nom, position, etiquette):
    a = acteurs.spawn_actor_from_class(unreal.StaticMeshActor, position)
    a.static_mesh_component.set_static_mesh(maillage)
    a.set_actor_label(nom)
    a.set_editor_property("tags", [etiquette])
    return a
