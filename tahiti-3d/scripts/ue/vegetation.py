"""Étape « vegetation » : modèles d'arbres (75_arbres_tahiti.py) et leurs matières. Les 67 000 arbres sont posés au lancement (TahitiHabillage.cpp)."""
import json

import unreal
from commun import PRODUITS

from .base import (DOSSIER, F1, F3, MP, TRAVAIL_UE, dire, eal, enregistrer, hlsl, importer, instance, lampes, lire_texture, noeud, refaire_matiere, sortir, terminer,
                   texture)
from .base import mel

SOURCE = PRODUITS / "modeles" / "tahiti"
ARBRES = f"{DOSSIER}/Arbres"

FEUILLAGE = """
// Sommet : rouge = teinte de la feuille, vert = ouverture (0 au coeur de la couronne), bleu = feuille, sèche, fleur ou fruit
// Teinte (76_planter.py) : partie entière, la famille, plus 8 à l'ombre d'une couronne ; décimales, la nuance de la plante
float Code = floor(Teinte), Couvert = step(7.5, Code);
const float3 Familles[5] = {float3(1.0, 1.0, 1.0), float3(1.32, 1.20, 0.80), float3(0.60, 0.74, 0.80), float3(1.24, 0.96, 0.86), float3(1.50, 1.42, 1.85)};
float3 C = Feuille * Familles[clamp(int(Code - 8.0 * Couvert), 0, 4)] * lerp(0.72, 1.30, Sommet.r) * lerp(0.76, 1.28, frac(Teinte));
C *= lerp(float3(1.0, 1.0, 1.0), float3(1.35, 1.10, 0.75), Sommet.r * Sommet.r * 0.5);      // les jeunes feuilles tirent sur le jaune
// Un appareil photo voit la feuille moins verte que ses réflectances étroites : rouge et bleu mesurés sur les photos libres (docs/journal.md)
C += max(0.0, C.g - C) * float3(0.36, 0.0, 0.20);
C.r *= lerp(1.18, 1.0, Sommet.g);                       // au coeur de la couronne, la lumière a rebondi sur du bois et des feuilles mortes
C = lerp(C, Seche, saturate(1.0 - abs(Sommet.b - 0.33) * 6.0));
C = lerp(C, Fleur * lerp(0.35, 1.15, saturate(length(Uv - 0.5) * 3.0)), saturate(1.0 - abs(Sommet.b - 0.66) * 6.0));   // gorge plus sombre
C = lerp(C, Fruit, saturate((Sommet.b - 0.85) * 8.0));
// De loin, Nanite fond les fleurs dans les feuilles. Un flamboyant garde ses bouquets, d'une trentaine de centimètres, à l'extérieur de la couronne.
[branch] if (Floraison > 0.0 && Distance > 2500.0)
{
    float3 Bq = floor((P - Pied) / 34.0);
    float Bouquet = step(frac(sin(dot(Bq, float3(12.9898, 78.233, 37.719))) * 43758.5453), Floraison * smoothstep(0.45, 0.75, Sommet.g));
    C = lerp(C, Fleur, Bouquet * smoothstep(2500.0, 6000.0, Distance) * step(Sommet.b, 0.85));
}
// De près : nervures, bord plus sombre, une moitié de feuille plus claire que l'autre. Sous un pixel, tout s'efface.
float Bois = saturate((Sommet.b - 0.85) * 8.0);
float Large = abs(Uv.x - 0.5) * 2.0, Rang = (Uv.y + Large * 0.22) * 8.0;
float Pres = saturate(1.4 - fwidth(Rang) * 1.6) * (1.0 - Bois) * saturate(1.0 - Sommet.b * 4.0);
float Veines = max(1.0 - smoothstep(0.02, 0.09, Large), 0.35 * (1.0 - smoothstep(0.02, 0.20, abs(frac(Rang) - 0.5))) * step(0.05, Large));
C *= lerp(1.0, (0.94 + 0.28 * Veines) * lerp(1.08, 0.80, Large * Large) * lerp(0.92, 1.08, step(0.5, Uv.x)), Pres);
// Lumen ne voit pas les arbres, sans champ de distance : il éclairerait un buisson sous le couvert comme en plein ciel
Ombre = lerp(0.35, 1.0, Sommet.g) * lerp(1.0, 0.40, Couvert);
Travers = C * float3(1.15, 1.20, 0.55) * 0.75 * (1.0 - Bois);         // lumière qui traverse la feuille : jaune-vert. Plus de rouge, et l'arbre passe à l'automne
Lumiere = C * Lampes * 0.45 * saturate(1.4 - (P.z - Pied.z) / 800.0);
return C;
"""
ECORCE = """
// Crevasses en long, tous les 3 cm en travers et 25 cm en hauteur, sur deux échelles
float Creux = 0.0, Poids = 0.65;
float2 Q = float2(Uv.x * 34.0, Uv.y * 4.0);
for (int i = 0; i < 2; i++)
{
	float2 I = floor(Q), F = frac(Q); F = F * F * (3.0 - 2.0 * F);
	float4 H = frac(sin(float4(dot(I, float2(12.9898, 78.233)), dot(I + float2(1, 0), float2(12.9898, 78.233)),
		dot(I + float2(0, 1), float2(12.9898, 78.233)), dot(I + float2(1, 1), float2(12.9898, 78.233)))) * 43758.5453);
	Creux += Poids * lerp(lerp(H.x, H.y, F.x), lerp(H.z, H.w, F.x), F.y) * saturate(1.5 - max(fwidth(Q.x), fwidth(Q.y)));
	Q *= 2.7; Poids = 0.35;
}
// Arbres au tronc crevassé : vraie écorce (38_matieres.py). Cocotiers et bananiers gardent un bois lisse.
float3 Clair = Ecorce * lerp(0.80, 1.20, Sommet.r);
Normale = lerp(float3(0.0, 0.0, 1.0), normalize(float3(GrainN.xy * 1.3, GrainN.z)), Crevasse);
return Clair * lerp(lerp(0.55, 1.50, Creux).xxx, Grain.rgb * 2.0, Crevasse);
"""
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
    e["Uv"] = (noeud(f, unreal.MaterialExpressionTextureCoordinate, -1200, 1600), "")
    e["Distance"] = (noeud(f, unreal.MaterialExpressionPixelDepth, -1200, 1700), "")
    e["Floraison"] = (noeud(f, unreal.MaterialExpressionScalarParameter, -1200, 1800, parameter_name="Floraison", default_value=0.0), "")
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
    uv = hlsl(b, "return Uv / 1.1;", {"Uv": (noeud(b, unreal.MaterialExpressionTextureCoordinate, -1700, 600), "")}, rend=unreal.CustomMaterialOutputType.CMOT_FLOAT2, x=-1500, y=600, nom="UV écorce")
    d = f"{DOSSIER}/Matieres"
    grain, relief = (texture(TRAVAIL_UE / "matieres" / f"T_Ecorce_{x}.png", d, g) for x, g in (("D", "detail"), ("N", "normale")))
    k = hlsl(b, ECORCE, {"Grain": (lire_texture(b, "Grain", (uv, ""), grain, "detail", y=600, parametre=False), "RGB"),
                         "GrainN": (lire_texture(b, "GrainN", (uv, ""), relief, "normale", y=850, parametre=False), "RGB"),
                         "Crevasse": (noeud(b, unreal.MaterialExpressionScalarParameter, -1200, 1100, parameter_name="Crevasse", default_value=1.0), ""),
                         "Ecorce": (noeud(b, unreal.MaterialExpressionVectorParameter, -1200, 0, parameter_name="Ecorce"), ""),
                         "Sommet": (noeud(b, unreal.MaterialExpressionVertexColor, -1200, 200), ""),
                         "Uv": (noeud(b, unreal.MaterialExpressionTextureCoordinate, -1200, 400), "")}, {"Normale": F3}, nom="Ecorce")
    sortir(k, "return", MP.MP_BASE_COLOR)
    sortir(k, "Normale", MP.MP_NORMAL)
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
        mats = {"Feuillage": instance(f"Arbres/MI_{a['espece']}_{a['nom'].rsplit('_', 1)[-1]}_F", f, vecteurs={k: v for k, v in couleurs.items() if k != "Ecorce"},
                                      nombres={"Floraison": .62 if a["nom"] == "flamboyant_fleuri" else 0.}),
                "Ecorce": instance(f"Arbres/MI_{a['espece']}_{a['nom'].rsplit('_', 1)[-1]}_E", b, vecteurs={"Ecorce": couleurs["Ecorce"]},
                                   nombres={"Crevasse": 0. if a["espece"] in ("cocotier", "bananier") else 1.})}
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
