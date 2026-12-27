"""Étape « feux » : mâts, lampes et lignes d'arrêt (96_feux.py). TahitiVie pose les mâts et donne à chacun sa couleur ; sans la vie, TahitiHabillage les pose éteints.

Déduit, sauf le choix des carrefours : tout disparaît dans la vue Provenance.
"""
import json

import unreal
from commun import PRODUITS

from .base import DOSSIER, F3, MP, collection, dire, eal, enregistrer, hlsl, importer, lampes, mel, noeud, poser, refaire_matiere, sortir, terminer
from .habillage import ETIQUETTE, modele, nanite, repere_vehicule
from .jardin import matiere

SOURCE = PRODUITS / "modeles" / "feux"

# La couleur du sommet dit la lampe : rouge 100, orange 110, vert 010. L'instance dit laquelle est allumée : 1 verte, 2 orange, 3 rouge, 4 orange clignotant (Trafic::ECouleur).
LAMPE = """
int Lampe = Sommet.g < 0.5 ? 3 : Sommet.r < 0.5 ? 1 : 2;
bool Allumee = abs(Etat - Lampe) < 0.5 || (Etat > 3.5 && Lampe == 2 && frac(Temps * 0.8) < 0.5);
const float3 Tons[4] = {float3(0, 0, 0), float3(0.02, 1.0, 0.42), float3(1.0, 0.30, 0.0), float3(1.0, 0.022, 0.008)};
float3 Ton = Tons[Lampe];
// Diodes sous le verre, à 1,1 cm l'une de l'autre : de loin, elles se fondent
float2 Q = P.yz / 1.1;
Q.x += 0.5 * fmod(abs(floor(Q.y)), 2.0);
float Point = smoothstep(0.50, 0.12, length(frac(Q) - 0.5)) * 2.6 + 0.12, Net = saturate(1.6 - Distance / 700.0);
Point = lerp(1.0, Point, Net * (Pieton > 0.5 ? 0.5 : 1.0));
// cd/m² : de quoi se voir au soleil, et ne pas éblouir la nuit
Lumiere = Allumee ? Ton * Point * lerp(9000.0, 260.0, saturate(Nuit * 1.5)) : Ton * Lampes * 0.02;
return lerp(0.035, Ton, 0.10) * lerp(1.0, 0.7, Net * step(Point, 1.0));
"""


def matiere_lampe():
    m = refaire_matiere("M_Feu")
    s = noeud(m, unreal.MaterialExpressionVertexColor, -1200, 0)
    k = hlsl(m, LAMPE, {"Sommet": (s, ""), "Pieton": (s, "B"), "P": repere_vehicule(m, -1200, 300), "Lampes": lampes(m), "Distance": (noeud(m, unreal.MaterialExpressionPixelDepth, -1200, 500), ""),
                        "Etat": (noeud(m, unreal.MaterialExpressionPerInstanceCustomData, -1200, 600, const_default_value=0.), ""), "Temps": (noeud(m, unreal.MaterialExpressionTime, -1200, 700), ""),
                        "Nuit": (noeud(m, unreal.MaterialExpressionCollectionParameter, -1200, 800, collection=collection(), parameter_name="Nuit"), "")},
             {"Lumiere": F3}, nom="Lampe")
    sortir(k, "return", MP.MP_BASE_COLOR)
    sortir(k, "Lumiere", MP.MP_EMISSIVE_COLOR)
    sortir(noeud(m, unreal.MaterialExpressionConstant, -300, 300, r=.22), "", MP.MP_ROUGHNESS)
    for u in (unreal.MaterialUsage.MATUSAGE_NANITE, unreal.MaterialUsage.MATUSAGE_INSTANCED_STATIC_MESHES):
        mel.set_material_usage(m, u)
    return terminer(m)


def faire(acteurs, pipe):
    faits = []
    habits = {n: matiere(f"Objets/MI_autre_{n}") for n in ("Metal", "Sombre", "Verre")} | {"Lampe": matiere_lampe()}
    for o in json.loads((SOURCE / "feux.json").read_text(encoding="utf-8"))["objets"]:
        s = modele(SOURCE / o["fichier"], "Feux", o["nom"], habits, pipe, grossir=False)
        faits += [s] if s else []
    peinture = matiere("M_Marquage")
    for t in json.loads((PRODUITS / "gltf" / "habillage_feux.json").read_text(encoding="utf-8"))["tuiles"]:
        f = PRODUITS / "gltf" / t["fichier"]
        chemin, marque = f"{DOSSIER}/Habillage/{f.stem}", f"{f.stat().st_size} {f.stat().st_mtime_ns} v1"
        s = unreal.load_asset(chemin) if eal.does_asset_exist(chemin) else None
        if not s or eal.get_metadata_tag(s, "Source") != marque:
            importer(f, f"{DOSSIER}/Habillage", pipe)
            s = unreal.load_asset(chemin)
            assert isinstance(s, unreal.StaticMesh), f"{f.stem} : maillage absent"
            for i in range(len(s.static_materials)):
                s.set_material(i, peinture)
            nanite(s, .2, False)                                    # le trait se décale vers l'œil, comme les autres marquages
            eal.set_metadata_tag(s, "Source", marque)
            faits.append(s)
        a = poser(acteurs, s, f.stem, unreal.Vector(*t["position_unreal_cm"]), ETIQUETTE)
        a.set_editor_property("tags", [ETIQUETTE, "etape_feux"])
        c = a.static_mesh_component
        c.set_collision_enabled(unreal.CollisionEnabled.NO_COLLISION)
        c.set_editor_property("cast_shadow", False)
        c.set_cull_distance(110000)
    for s in faits:
        enregistrer(s)
    dire(f"feux : {len(faits)} maillages refaits")
