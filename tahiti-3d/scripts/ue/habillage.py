"""Étape « habillage » : lignes et bordures des rues, murs (78_rues.py), clôtures et objets génériques posés en série.

Rien ici ne répond au clic ni n'arrête le marcheur, et tout disparaît dans la vue Provenance.
"""
import json

import unreal
from commun import PRODUITS

from .base import DOSSIER, F1, F3, MP, collection, dire, eal, enregistrer, hlsl, importer, instance, lampes, lire_texture, mel, noeud, poser, refaire_matiere, sortir, terminer
from .sol import grains, uv_grain

ETIQUETTE = "Habillage"
MODELES = PRODUITS / "modeles"
F2 = unreal.CustomMaterialOutputType.CMOT_FLOAT2

MARQUAGE = """
float Use = saturate((G.g - 0.34) * 5.0);                       // la peinture s'en va d'abord sur les gravillons
Rugosite = 0.62;
float3 C = lerp(float3(0.16, 0.155, 0.15), float3(0.56, 0.56, 0.53), lerp(0.55, 1.0, Use)) * lerp(0.85, 1.1, G.r);
Lumiere = C * Lampes;
return C;
"""
MURET = """
float Net = saturate(1.0 - Distance / 9000.0);
float3 C = Sommet * lerp(1.0, Enduit.g * 2.0, 0.6 * Net);
C *= lerp(1.0, saturate(Usure.r * 2.0), 0.55);
C *= lerp(float3(0.55, 0.50, 0.44), 1.0, saturate((Uv.y - 0.22) / 0.45));                   // terre rejaillie par la pluie
Lumiere = C * Lampes * 0.6;
return C;
"""
PEINTURES = """
const float3 Autos[10] = {float3(.62, .62, .60), float3(.62, .62, .60), float3(.66, .66, .65), float3(.36, .37, .38), float3(.20, .21, .22), float3(.07, .07, .075),
                          float3(.025, .025, .028), float3(.32, .022, .020), float3(.030, .065, .20), float3(.16, .14, .11)};
const float3 Fers[6] = {float3(.55, .55, .53), float3(.50, .49, .45), float3(.045, .10, .065), float3(.03, .03, .03), float3(.10, .055, .035), float3(.25, .27, .28)};
const float3 Boites[12] = {float3(.045, .11, .24), float3(.045, .11, .24), float3(.03, .16, .30), float3(.26, .055, .025), float3(.26, .055, .025), float3(.18, .035, .02),
                           float3(.30, .31, .31), float3(.055, .15, .085), float3(.38, .17, .03), float3(.62, .62, .60), float3(.62, .62, .60), float3(.10, .05, .035)};
const float3 Coques[8] = {float3(.66, .66, .65), float3(.66, .66, .65), float3(.66, .66, .65), float3(.66, .66, .65), float3(.018, .03, .07), float3(.02, .16, .36), float3(.03, .22, .12), float3(.45, .30, .02)};
const float3 Engins[2] = {float3(.45, .30, .02), float3(.02, .12, .30)};
float3 T = Famille < 0.5 ? Fers[int(Teinte * 5.99)] : Famille < 1.5 ? Autos[int(Teinte * 9.99)] : Famille < 2.5 ? float3(1.0, 1.0, 1.0) :
           Famille < 3.5 ? Boites[int(Teinte * 11.99)] * lerp(0.75, 1.1, frac(Teinte * 37.0)) : Famille < 4.5 ? Coques[int(Teinte * 7.99)] : Engins[int(Teinte * 1.99)];
float3 C = Sommet * lerp(1.0, T, Teinter) * lerp(0.35, 1.0, Creux);
Lumiere = Sommet * Emission * Nuit + C * Lampes * 0.45;
return C;
"""


def matiere_marquage(g):
    m = refaire_matiere("M_Marquage")
    pos = noeud(m, unreal.MaterialExpressionWorldPosition, -2200, 0)
    u = uv_grain(m, {"P": (pos, "")}, 90, 200)
    k = hlsl(m, MARQUAGE, {"G": (lire_texture(m, "Goudron", (u, ""), g["Goudron"][0], "detail", y=200, parametre=False), "RGBA"), "Lampes": lampes(m)}, {"Rugosite": F1, "Lumiere": F3}, nom="Peinture")
    sortir(k, "Lumiere", MP.MP_EMISSIVE_COLOR)
    sortir(k, "return", MP.MP_BASE_COLOR)
    sortir(k, "Rugosite", MP.MP_ROUGHNESS)
    # Le trait avance vers l'œil sans bouger à l'image : le terrain, simplifié de loin, passerait sinon par-dessus
    v = hlsl(m, "float3 V = Cam - P; float L = length(V); return V / max(L, 1.0) * min(L * 0.0022, L * 0.5);",
             {"P": (noeud(m, unreal.MaterialExpressionWorldPosition, -1200, 600,
                          world_position_shader_offset=unreal.WorldPositionIncludedOffsets.WPT_EXCLUDE_ALL_SHADER_OFFSETS), ""),
              "Cam": (noeud(m, unreal.MaterialExpressionCameraPositionWS, -1200, 700), "")}, y=600, nom="Devant")
    sortir(v, "", MP.MP_WORLD_POSITION_OFFSET)
    return terminer(m)


PISCINE = """
float2 A = Texture2DSample(Vent, VentSampler, P.xy / 420.0 + float2(0.05, 0.03) * Temps).xy + Texture2DSample(Vent, VentSampler, P.yx / 270.0 - float2(0.04, 0.05) * Temps).xy - 1.0;
Normale = normalize(float3(A * 0.10, 1.0));
return float3(0.045, 0.30, 0.36);
"""


def matiere_piscine():
    """Bassin clair vu à travers 1,5 m d'eau, réduit à sa couleur : trop petit pour simuler l'eau."""
    m = refaire_matiere("M_Piscine")
    m.set_editor_property("tangent_space_normal", False)
    vent = noeud(m, unreal.MaterialExpressionTextureObject, -1200, 0, texture=unreal.load_asset(f"{DOSSIER}/Mer/T_Vagues_Vent"),
                 sampler_type=unreal.MaterialSamplerType.SAMPLERTYPE_LINEAR_COLOR)
    k = hlsl(m, PISCINE, {"Vent": (vent, ""), "P": (noeud(m, unreal.MaterialExpressionWorldPosition, -1200, 200), ""),
                          "Temps": (noeud(m, unreal.MaterialExpressionTime, -1200, 300), "")}, {"Normale": F3}, nom="Piscine")
    sortir(k, "return", MP.MP_BASE_COLOR)
    sortir(k, "Normale", MP.MP_NORMAL)
    sortir(noeud(m, unreal.MaterialExpressionConstant, -300, 300, r=.06), "", MP.MP_ROUGHNESS)
    sortir(noeud(m, unreal.MaterialExpressionConstant, -300, 380, r=.255), "", MP.MP_SPECULAR)
    mel.set_material_usage(m, unreal.MaterialUsage.MATUSAGE_NANITE)
    return terminer(m)


def matiere_mur(nom, g):
    m = refaire_matiere(nom)
    uv = (noeud(m, unreal.MaterialExpressionTextureCoordinate, -2200, 0), "")
    u = hlsl(m, "return Uv / 1.4;", {"Uv": uv}, rend=F2, x=-1700, y=0, nom="UV enduit")
    w = hlsl(m, "return float2(Uv.x / 4.3, Uv.y / 9.0);", {"Uv": uv}, rend=F2, x=-1700, y=300, nom="UV coulures")
    k = hlsl(m, MURET, {"Uv": uv, "Sommet": (noeud(m, unreal.MaterialExpressionVertexColor, -1200, 600), ""),
                        "Distance": (noeud(m, unreal.MaterialExpressionPixelDepth, -1200, 750), ""),
                        "Enduit": (lire_texture(m, "Enduit", (u, ""), g["Enduit"][0], "detail", y=0, parametre=False), "RGBA"),
                        "Lampes": lampes(m),
                        "Usure": (lire_texture(m, "Usure", (w, ""), g["Beton"][0], "detail", y=300, parametre=False), "RGBA")}, {"Lumiere": F3}, nom="Mur")
    sortir(k, "return", MP.MP_BASE_COLOR)
    sortir(k, "Lumiere", MP.MP_EMISSIVE_COLOR)
    sortir(noeud(m, unreal.MaterialExpressionConstant, -300, 300, r=.9), "", MP.MP_ROUGHNESS)
    sortir(noeud(m, unreal.MaterialExpressionConstant, -300, 380, r=.3), "", MP.MP_SPECULAR)
    mel.set_material_usage(m, unreal.MaterialUsage.MATUSAGE_NANITE)
    return terminer(m)


def matieres_objets(mpc):
    """Une matière, un réglage par emplacement : peinture, verre, sombre, métal, clair, lampe."""
    m = refaire_matiere("M_Objet")
    s = noeud(m, unreal.MaterialExpressionVertexColor, -1200, 0)
    p = {n: (noeud(m, unreal.MaterialExpressionScalarParameter, -1200, 300 + 100 * i, parameter_name=n, default_value=v), "")
         for i, (n, v) in enumerate({"Famille": 0., "Teinter": 0., "Emission": 0., "Metal": 0., "Rugosite": .5, "Reflet": .5}.items())}
    k = hlsl(m, PEINTURES, {"Sommet": (s, ""), "Creux": (s, "A"), "Teinte": (noeud(m, unreal.MaterialExpressionPerInstanceCustomData, -1200, 150, const_default_value=.05), ""),
                            "Nuit": (noeud(m, unreal.MaterialExpressionCollectionParameter, -1200, 1000, collection=mpc, parameter_name="Nuit"), ""),
                            "Lampes": lampes(m), **{n: p[n] for n in ("Famille", "Teinter", "Emission")}}, {"Lumiere": F3}, nom="Objet")
    sortir(k, "return", MP.MP_BASE_COLOR)
    sortir(k, "Lumiere", MP.MP_EMISSIVE_COLOR)
    for n, q in (("Metal", MP.MP_METALLIC), ("Rugosite", MP.MP_ROUGHNESS), ("Reflet", MP.MP_SPECULAR)):
        sortir(p[n][0], "", q)
    for u in (unreal.MaterialUsage.MATUSAGE_NANITE, unreal.MaterialUsage.MATUSAGE_INSTANCED_STATIC_MESHES):
        mel.set_material_usage(m, u)
    terminer(m)
    r = {}
    for famille, code in (("cloture", 0.), ("vehicule", 1.), ("autre", 2.), ("conteneur", 3.), ("bateau", 4.), ("engin", 5.)):
        for nom, v in {"Peinture": {"Teinter": 1., "Rugosite": .28 if code == 1 else .5}, "Verre": {"Rugosite": .06, "Reflet": .6}, "Sombre": {"Rugosite": .8, "Reflet": .3},
                       "Metal": {"Metal": .75, "Rugosite": .42}, "Clair": {"Rugosite": .5}, "Lampe": {"Rugosite": .2, "Emission": 400.}}.items():
            r[famille, nom] = instance(f"Objets/MI_{famille}_{nom}", m, nombres={"Famille": code, **v})
    return r


def modele(source, dossier, nom, habits, pipe):
    """Un modèle à poser en série. L'import nomme le maillage d'après le fichier ; on le range sous le nom attendu par l'application."""
    chemin = f"{DOSSIER}/{dossier}/SM_{nom}"
    q = source.stat()
    marque = f"{q.st_size} {q.st_mtime_ns} v1"
    if not (eal.does_asset_exist(chemin) and eal.get_metadata_tag(unreal.load_asset(chemin), "Source") == marque):
        importer(source, f"{DOSSIER}/{dossier}", pipe)
        s = unreal.load_asset(f"{DOSSIER}/{dossier}/{nom}")
        assert isinstance(s, unreal.StaticMesh), f"maillage absent : {nom}"
        if eal.does_asset_exist(chemin):
            eal.delete_asset(chemin)
        assert eal.rename_asset(s.get_path_name(), chemin), f"renommage refusé : {nom}"
        s = unreal.load_asset(chemin)
        for i, x in enumerate(s.static_materials):
            s.set_material(i, habits[str(x.material_slot_name)])
        nanite(s, .05)
        eal.set_metadata_tag(s, "Source", marque)
        return s
    s = unreal.load_asset(chemin)
    if [x.material_interface for x in s.static_materials] != [habits[str(x.material_slot_name)] for x in s.static_materials]:
        for i, x in enumerate(s.static_materials):
            s.set_material(i, habits[str(x.material_slot_name)])
        return s
    return None


def nanite(s, secours, actif=True):
    """secours : part des triangles gardée dans le maillage de repli, qui sert aux reflets."""
    unreal.load_module("StaticMeshEditor")
    e = unreal.get_editor_subsystem(unreal.StaticMeshEditorSubsystem)
    n = e.get_nanite_settings(s)
    n.enabled = actif
    if actif:
        n.shape_preservation = unreal.NaniteShapePreservation.PRESERVE_AREA
        n.fallback_target = unreal.NaniteFallbackTarget.PERCENT_TRIANGLES
        n.fallback_percent_triangles = secours
    e.set_nanite_settings(s, n, apply_changes=False)
    c = e.get_lod_build_settings(s, 0)
    c.distance_field_resolution_scale = 0
    e.set_lod_build_settings(s, 0, c)


def faire(acteurs, pipe):
    g = grains()
    mpc = collection()
    habits = {"Marquage": matiere_marquage(g), "Bordure": matiere_mur("M_Muret", g)}
    habits |= {"Muret": habits["Bordure"], "Monument": habits["Bordure"], "Piscine": matiere_piscine(), "Mur": unreal.load_asset(f"{DOSSIER}/M_Mur")}
    objets = matieres_objets(mpc)
    d = f"{DOSSIER}/Habillage"
    faits = []
    for genre in ("rues", "murs", "monuments", "voisins", "auvents"):
        for t in json.loads((PRODUITS / "gltf" / f"habillage_{genre}.json").read_text(encoding="utf-8"))["tuiles"]:
            f = PRODUITS / "gltf" / t["fichier"]
            chemin, marque = f"{d}/{f.stem}", f"{f.stat().st_size} {f.stat().st_mtime_ns} v1"
            s = unreal.load_asset(chemin) if eal.does_asset_exist(chemin) else None
            if not s or eal.get_metadata_tag(s, "Source") != marque:
                importer(f, d, pipe)
                s = unreal.load_asset(chemin)
                assert isinstance(s, unreal.StaticMesh), f"{f.stem} : maillage absent"
                for i, x in enumerate(s.static_materials):
                    s.set_material(i, habits[str(x.material_slot_name)])
                nanite(s, .2, genre != "rues")          # les traits se décalent vers l'œil : hors de Nanite
                eal.set_metadata_tag(s, "Source", marque)
                faits.append(s)
            a = poser(acteurs, s, f.stem, unreal.Vector(*t["position_unreal_cm"]), ETIQUETTE)
            # Un monument est mesuré : il reste visible dans la vue de provenance
            a.set_editor_property("tags", ["etape_habillage"] if genre == "monuments" else [ETIQUETTE, "etape_habillage"])
            c = a.static_mesh_component
            c.set_collision_enabled(unreal.CollisionEnabled.NO_COLLISION)
            if genre == "rues":
                c.set_editor_property("cast_shadow", False)
                c.set_cull_distance(110000)
    for nom in ("grillage", "barreaux", "tole", "rocher_a", "rocher_b", "rocher_c"):
        s = modele(MODELES / "clotures" / f"{nom}.glb", "clotures", nom, {k: v for (fam, k), v in objets.items() if fam == "cloture"}, pipe)
        faits += [s] if s else []
    f = MODELES / "objets" / "objets.json"
    for o in json.loads(f.read_text(encoding="utf-8"))["objets"] if f.exists() else []:
        fam = "conteneur" if o["nom"].startswith("conteneur") else {"vehicule": "vehicule", "bateau": "bateau", "port": "engin"}.get(o["famille"], "autre")
        s = modele(MODELES / "objets" / o["fichier"], "Objets", o["nom"], {k: v for (q, k), v in objets.items() if q == fam}, pipe)
        faits += [s] if s else []
    for s in faits:
        enregistrer(s)
    dire(f"habillage : {len(faits)} maillages refaits")
