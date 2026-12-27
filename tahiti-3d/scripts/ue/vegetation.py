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
// Dans un même arbre, chaque branche a son ton ; un manguier porte par plaques des pousses rousses (vues de rue)
float3 Bn = (P - Pied) * 0.0125;
C *= 1.0 + 0.16 * sin(dot(Bn, float3(1.7, 0.6, 0.9)) + 2.0 * sin(dot(Bn, float3(-0.7, 1.3, 0.5)))) * float3(1.25, 1.0, 0.9);
[branch] if (Pousses > 0.0)
{
    float Plaque = frac(sin(dot(floor((P - Pied) / 75.0), float3(12.9898, 78.233, 37.719))) * 43758.5453);
    C = lerp(C, float3(0.118, 0.066, 0.030), 0.75 * step(1.0 - Pousses, Plaque) * smoothstep(0.35, 0.6, Sommet.r) * smoothstep(0.45, 0.75, Sommet.g));
}
float Sec = saturate(1.0 - abs(Sommet.b - 0.33) * 6.0);
C = lerp(C, Seche * lerp(0.6, 1.15, Sommet.r), Sec);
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
[branch] if (Folioles > 0.0)                            // une penne de flamboyant : des folioles d'un centimètre, et du noir entre elles
{
    float Fo = Uv.y * Folioles;
    C *= 1.0 - 0.72 * smoothstep(0.45, 0.90, abs(frac(Fo) - 0.5) * 2.0) * saturate(Large * 4.0) * saturate(1.5 - fwidth(Fo) * 2.0) * (1.0 - Sec) * step(Sommet.b, 0.5);
}
// Lumen ne voit pas les arbres, sans champ de distance : il éclairerait un buisson sous le couvert comme en plein ciel
Ombre = lerp(0.42, 1.0, Sommet.g) * lerp(1.0, 0.45, Couvert);
// Lumière qui traverse la feuille : jaune-vert. Plus de rouge, et l'arbre passe à l'automne. À contre-jour, seul le bord de la couronne s'allume ;
// au coeur, dix feuilles se suivent, et une feuille sèche ne laisse presque rien passer (vues de rue)
Travers = C * float3(1.10, 1.12, 0.50) * lerp(0.22, 0.62, Sommet.g * Sommet.g) * (1.0 - Bois) * (1.0 - 0.8 * Sec);
Rugueux = 0.72 - 0.17 * saturate(1.4 - fwidth(Rang) * 1.6) * (1.0 - Sec);              // de près, la cire d'une feuille brille
// Sous une diode, un feuillage paraît grisé, creusé de noir, et son éclat plafonne
Lumiere = lerp(C, dot(C, float3(0.2126, 0.7152, 0.0722)).xxx, 0.35) * Lampes / (1.0 + 0.10 * Lampes.g) * lerp(0.20, 0.42, Sommet.g) * saturate(1.4 - (P.z - Pied.z) / 800.0);
return C;
"""
ECORCE = """
// Sommet : rouge, clarté (creux entre deux racines, cicatrices) ; vert, ciel vu ; bleu, terre du pied
// Crevasse : 1, une vraie écorce (38_matieres.py) ; 0, le fût lisse d'un cocotier ou d'un bananier, où la même image, plus serrée, ne dessine que des gerçures
float3 C = Ecorce * lerp(0.50, 1.50, Sommet.r) * lerp((0.45 + 1.10 * Grain.g).xxx, Grain.rgb * 2.0, Crevasse);
C *= lerp(0.70, 1.30, saturate(Taches.g * 1.6 - 0.3));                                          // d'un pan à l'autre, l'écorce n'a pas le même âge
C = lerp(C, float3(0.21, 0.22, 0.18), 0.55 * smoothstep(0.60, 0.74, Taches.r) * smoothstep(0.35, 0.60, Grain.g));      // lichen gris, sur les crêtes
C = lerp(C, float3(0.034, 0.046, 0.016), 0.60 * saturate(N.z * 1.6 - 0.25) * saturate(2.2 - Taches.g * 3.0));       // mousse sur le dessus des branches
C = lerp(C, float3(0.088, 0.062, 0.040) * (0.5 + Grain.g), Sommet.b * Sommet.b * 0.80);                             // terre rejaillie par la pluie
Normale = normalize(float3(GrainN.xy * lerp(0.8, 1.6, Crevasse), GrainN.z));
Ombre = Sommet.g * saturate(0.35 + 1.3 * Grain.g);
return C;
"""
VENT = """
// Une rafale traverse la ville à 6 m/s et couche les arbres l'un après l'autre ; chacun revient à son pas, chaque branche au sien. Unreal ne le calcule qu'à moins de 120 m.
float Pas = 0.85 + 0.30 * frac(dot(Pied.xy, float2(0.01317, 0.00931)));
float Front = Temps * 0.55 + dot(P.xy, float2(0.00089, -0.00022));
float Rafale = saturate(0.5 + 0.28 * sin(Front) + 0.24 * sin(Front * 2.37 + 1.3 * sin(Front * 0.31)));
Rafale = 0.22 + Rafale * Rafale;
float Phase = dot(Pied.xy, float2(0.0211, 0.0317)), Br = dot(P - Pied, float3(0.011, 0.013, 0.009));
float2 Lent = float2(-1.0, 0.25) * (0.7 + sin(Temps * 1.1 * Pas + Phase) + 0.4 * sin(Temps * 2.7 * Pas + Phase * 1.7)) * 6.0;
float3 Branche = float3(sin(Temps * 1.9 * Pas + Br), sin(Temps * 1.6 * Pas + Br * 1.3 + 2.0), 0.5 * sin(Temps * 2.2 * Pas + Br * 0.7)) * 3.2;
float3 Vite = float3(sin(Temps * 5.1 + P.y * 0.05), sin(Temps * 4.3 + P.x * 0.05), sin(Temps * 6.2 + (P.x + P.y) * 0.04)) * 1.6;
return (float3(Lent, 0.0) + Branche + Vite) * Rafale * Souple * Souple;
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
    e |= {x: (noeud(f, unreal.MaterialExpressionScalarParameter, -1200, 1900 + 100 * i, parameter_name=x, default_value=0.0), "") for i, x in enumerate(("Pousses", "Folioles"))}
    k = hlsl(f, FEUILLAGE, e, {"Ombre": F1, "Travers": F3, "Lumiere": F3, "Rugueux": F1}, nom="Feuillage")
    sortir(k, "Lumiere", MP.MP_EMISSIVE_COLOR)
    sortir(k, "return", MP.MP_BASE_COLOR)
    sortir(k, "Ombre", MP.MP_AMBIENT_OCCLUSION)
    sortir(k, "Rugueux", MP.MP_ROUGHNESS)
    sortir(noeud(f, unreal.MaterialExpressionConstant, -300, 380, r=.26), "", MP.MP_SPECULAR)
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
    cote = (noeud(b, unreal.MaterialExpressionTextureCoordinate, -1700, 600), "")
    crevasse = (noeud(b, unreal.MaterialExpressionScalarParameter, -1700, 750, parameter_name="Crevasse", default_value=1.0), "")
    uv, large = (hlsl(b, code, {"Uv": cote} | ({"Crevasse": crevasse} if i == 0 else {}), rend=unreal.CustomMaterialOutputType.CMOT_FLOAT2, x=-1500, y=600 + 300 * i, nom=nom)
                 for i, (code, nom) in enumerate((("return Uv / lerp(0.42, 1.1, Crevasse);", "UV écorce"), ("return Uv.yx * float2(0.137, 0.171) + 0.37;", "UV taches"))))
    d = f"{DOSSIER}/Matieres"
    grain, relief = (texture(TRAVAIL_UE / "matieres" / f"T_Ecorce_{x}.png", d, g) for x, g in (("D", "detail"), ("N", "normale")))
    k = hlsl(b, ECORCE, {"Grain": (lire_texture(b, "Grain", (uv, ""), grain, "detail", y=600, parametre=False), "RGB"),
                         "GrainN": (lire_texture(b, "GrainN", (uv, ""), relief, "normale", y=850, parametre=False), "RGB"),
                         "Taches": (lire_texture(b, "Taches", (large, ""), grain, "detail", y=1100, parametre=False), "RGB"),
                         "Crevasse": crevasse, "N": (noeud(b, unreal.MaterialExpressionVertexNormalWS, -1200, 1350), ""),
                         "Ecorce": (noeud(b, unreal.MaterialExpressionVectorParameter, -1200, 0, parameter_name="Ecorce"), ""),
                         "Sommet": (noeud(b, unreal.MaterialExpressionVertexColor, -1200, 200), "")}, {"Normale": F3, "Ombre": F1}, nom="Ecorce")
    sortir(k, "return", MP.MP_BASE_COLOR)
    sortir(k, "Normale", MP.MP_NORMAL)
    sortir(k, "Ombre", MP.MP_AMBIENT_OCCLUSION)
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
                                      nombres={"Floraison": .62 if a["nom"] == "flamboyant_fleuri" else 0., "Pousses": {"manguier": .24}.get(a["espece"], .10 if a["nom"] == "foret_b" else 0.),
                                               "Folioles": 13. if a["espece"] == "flamboyant" else 0.}),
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
