"""Étape « vegetation » : modèles d'arbres (75_arbres_tahiti.py) et leurs matières. Les 67 000 arbres sont posés au lancement (TahitiHabillage.cpp)."""
import json

import unreal
from commun import PRODUITS

from .base import DOSSIER, F1, F3, MP, dire, eal, enregistrer, hlsl, importer, instance, lampes, noeud, refaire_matiere, sortir, terminer
from .base import mel

SOURCE = PRODUITS / "modeles" / "tahiti"
ARBRES = f"{DOSSIER}/Arbres"

FEUILLAGE = """
// Sommet : rouge = teinte de la feuille, vert = ouverture (0 au coeur de la couronne), bleu = feuille, sèche, fleur ou fruit
float3 C = Feuille * lerp(0.72, 1.30, Sommet.r) * lerp(0.80, 1.22, Teinte);
C *= lerp(float3(1.0, 1.0, 1.0), float3(1.35, 1.10, 0.75), Sommet.r * Sommet.r * 0.5);      // les jeunes feuilles tirent sur le jaune
// Un appareil photo voit la feuille moins verte que ses réflectances étroites : rouge et bleu mesurés sur les photos libres (docs/journal.md)
C += max(0.0, C.g - C) * float3(0.50, 0.0, 0.18);
C = lerp(C, Seche, saturate(1.0 - abs(Sommet.b - 0.33) * 6.0));
C = lerp(C, Fleur, saturate(1.0 - abs(Sommet.b - 0.66) * 6.0));
C = lerp(C, Fruit, saturate((Sommet.b - 0.85) * 8.0));
Ombre = lerp(0.35, 1.0, Sommet.g);
Travers = C * float3(1.10, 1.20, 0.55) * 0.75;                                               // lumière qui traverse la feuille
Lumiere = C * Lampes * 0.45 * saturate(1.4 - (P.z - Pied.z) / 800.0);
return C;
"""
ECORCE = "return Ecorce * lerp(0.75, 1.25, Sommet.r) * (0.85 + 0.3 * frac(sin(dot(floor(float2(Uv.x * 9.0, Uv.y * 3.5)), float2(12.9898, 78.233))) * 43758.5453));"
VENT = """
// Balancement lent de l'arbre et frémissement des feuilles. Unreal ne le calcule qu'à moins de 120 m.
float Phase = dot(Pied.xy, float2(0.0011, 0.0017));
float Rafale = 0.6 + 0.4 * sin(Temps * 0.35 + Phase * 0.4);
float2 Lent = float2(-1.0, 0.25) * (sin(Temps * 1.1 + Phase) + 0.4 * sin(Temps * 2.3 + Phase * 1.7)) * 9.0 * Rafale;
float3 Vite = float3(sin(Temps * 5.1 + P.y * 0.05), sin(Temps * 4.3 + P.x * 0.05), sin(Temps * 6.2 + (P.x + P.y) * 0.04)) * 1.8 * Rafale;
return (float3(Lent, 0.0) + Vite) * Souple * Souple;
"""


def matieres():
    f = refaire_matiere("M_Feuillage")
    f.set_editor_property("two_sided", True)
    for m in (f,):
        m.set_editor_property("tangent_space_normal", False)
    s = noeud(f, unreal.MaterialExpressionVertexColor, -1200, 0)
    e = {"Sommet": (s, "")} | {n: (noeud(f, unreal.MaterialExpressionVectorParameter, -1200, 200 + 150 * i, parameter_name=n), "")
                               for i, n in enumerate(("Feuille", "Seche", "Fleur", "Fruit"))}
    e["Teinte"] = (noeud(f, unreal.MaterialExpressionPerInstanceCustomData, -1200, 850, const_default_value=.5), "")
    e |= {"Lampes": lampes(f), "P": (noeud(f, unreal.MaterialExpressionWorldPosition, -1200, 950), ""), "Pied": (noeud(f, unreal.MaterialExpressionObjectPositionWS, -1200, 980), "")}
    k = hlsl(f, FEUILLAGE, e, {"Ombre": F1, "Travers": F3, "Lumiere": F3}, nom="Feuillage")
    sortir(k, "Lumiere", MP.MP_EMISSIVE_COLOR)
    sortir(k, "return", MP.MP_BASE_COLOR)
    sortir(k, "Ombre", MP.MP_AMBIENT_OCCLUSION)
    sortir(noeud(f, unreal.MaterialExpressionConstant, -300, 300, r=.72), "", MP.MP_ROUGHNESS)
    sortir(noeud(f, unreal.MaterialExpressionConstant, -300, 380, r=.22), "", MP.MP_SPECULAR)
    # Les normales suivent le volume de la couronne : l'envers d'une feuille ne doit pas les retourner
    n = hlsl(f, "return N * Face;", {"N": (noeud(f, unreal.MaterialExpressionVertexNormalWS, -1200, 1000), ""),
                                     "Face": (noeud(f, unreal.MaterialExpressionTwoSidedSign, -1200, 1100), "")}, y=1000, nom="Normale")
    sortir(n, "", MP.MP_NORMAL)
    v = hlsl(f, VENT, {"Temps": (noeud(f, unreal.MaterialExpressionTime, -1200, 1250), ""),
                       "P": (noeud(f, unreal.MaterialExpressionWorldPosition, -1200, 1350,
                                   world_position_shader_offset=unreal.WorldPositionIncludedOffsets.WPT_EXCLUDE_ALL_SHADER_OFFSETS), ""),
                       "Pied": (noeud(f, unreal.MaterialExpressionObjectPositionWS, -1200, 1450), ""),
                       "Souple": (s, "A")}, y=1250, nom="Vent")
    sortir(v, "", MP.MP_WORLD_POSITION_OFFSET)
    f.set_editor_property("shading_model", unreal.MaterialShadingModel.MSM_TWO_SIDED_FOLIAGE)
    sortir(k, "Travers", MP.MP_SUBSURFACE_COLOR)

    b = refaire_matiere("M_Ecorce")
    k = hlsl(b, ECORCE, {"Ecorce": (noeud(b, unreal.MaterialExpressionVectorParameter, -1200, 0, parameter_name="Ecorce"), ""),
                         "Sommet": (noeud(b, unreal.MaterialExpressionVertexColor, -1200, 200), ""),
                         "Uv": (noeud(b, unreal.MaterialExpressionTextureCoordinate, -1200, 400), "")}, nom="Ecorce")
    sortir(k, "", MP.MP_BASE_COLOR)
    for v, p in ((.9, MP.MP_ROUGHNESS), (.2, MP.MP_SPECULAR)):
        sortir(noeud(b, unreal.MaterialExpressionConstant, -300, 300, r=v), "", p)
    for m in (f, b):
        for u in (unreal.MaterialUsage.MATUSAGE_NANITE, unreal.MaterialUsage.MATUSAGE_INSTANCED_STATIC_MESHES):
            mel.set_material_usage(m, u)
        terminer(m)
    return f, b


def faire(acteurs, pipe):
    f, b = matieres()
    unreal.load_module("StaticMeshEditor")
    outil = unreal.get_editor_subsystem(unreal.StaticMeshEditorSubsystem)
    faits = []
    for a in json.loads((SOURCE / "modeles.json").read_text(encoding="utf-8"))["arbres"]:
        source, chemin = SOURCE / a["fichier"], f"{ARBRES}/SM_{a['nom']}"
        q = source.stat()
        marque = f"{q.st_size} {q.st_mtime_ns} v1"
        couleurs = {k.capitalize(): (*v, 1) for k, v in a["couleurs"].items()}
        mats = {"Feuillage": instance(f"Arbres/MI_{a['espece']}_{a['nom'].rsplit('_', 1)[-1]}_F", f, vecteurs={k: v for k, v in couleurs.items() if k != "Ecorce"}),
                "Ecorce": instance(f"Arbres/MI_{a['espece']}_{a['nom'].rsplit('_', 1)[-1]}_E", b, vecteurs={"Ecorce": couleurs["Ecorce"]})}
        if eal.does_asset_exist(chemin) and eal.get_metadata_tag(unreal.load_asset(chemin), "Source") == marque:
            s = unreal.load_asset(chemin)
            habits = [mats[str(x.material_slot_name)] for x in s.static_materials]
            if [x.material_interface for x in s.static_materials] != habits:
                for i, h in enumerate(habits):
                    s.set_material(i, h)
                enregistrer(s)
            continue
        # L'import nomme le maillage d'après le fichier ; on le range sous le nom attendu par l'application
        importer(source, ARBRES, pipe)
        s = unreal.load_asset(f"{ARBRES}/{a['nom']}") or unreal.load_asset(chemin)
        assert isinstance(s, unreal.StaticMesh), f"maillage absent : {a['nom']}"
        if s.get_name() != f"SM_{a['nom']}":
            eal.delete_asset(chemin) if eal.does_asset_exist(chemin) else None
            assert eal.rename_asset(s.get_path_name(), chemin), f"renommage refusé : {a['nom']}"
            s = unreal.load_asset(chemin)
        for i, x in enumerate(s.static_materials):
            s.set_material(i, mats[str(x.material_slot_name)])
        n = outil.get_nanite_settings(s)
        n.enabled = True
        n.shape_preservation = unreal.NaniteShapePreservation.PRESERVE_AREA         # de loin, les feuilles grossissent au lieu de disparaître
        n.fallback_target = unreal.NaniteFallbackTarget.PERCENT_TRIANGLES
        n.fallback_percent_triangles = .02
        outil.set_nanite_settings(s, n, apply_changes=False)
        c = outil.get_lod_build_settings(s, 0)
        c.distance_field_resolution_scale = 0
        outil.set_lod_build_settings(s, 0, c)
        eal.set_metadata_tag(s, "Source", marque)
        faits.append(s)
    unreal.SystemLibrary.collect_garbage()
    for s in faits:
        enregistrer(s)
    dire(f"{len(faits)} arbres importés")
