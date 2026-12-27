"""Petit mobilier des rues (92_rue.py) : une seule matière pour les 25 modèles, appelée à la fin de l'étape « habillage ».

L'UV de chaque sommet dit ce qu'il est : voir 92_rue.py. Palettes et cases des visuels sont lues dans rue_mobilier.json, jamais recopiées ici.
TahitiHabillage pose les modèles d'après Donnees/instances_rue.bin (92b_poser_rue.py) ; tout disparaît dans la vue Provenance.
"""
import json

import unreal
from commun import PRODUITS

from .base import DOSSIER, F1, F3, MP, dire, hlsl, lampes, lire_texture, mel, noeud, refaire_matiere, relier, sortir, terminer, texture

SOURCE = PRODUITS / "modeles" / "rue_mobilier"
F2 = unreal.CustomMaterialOutputType.CMOT_FLOAT2

PLACE = """
// Case du visuel : le genre est dans l'UV, le rang vient de la teinte de l'instance
const float4 Coins[NB_GENRES] = {COINS};
const float2 Rangs[NB_GENRES] = {RANGS};
if (Uv.x < 0.0) return float2(0.985, 0.985);
int G = clamp(int(floor(Uv.x * 0.5)), 0, NB_GENRES - 1);
float2 F = float2(Uv.x - 2.0 * G, Uv.y);
float Dos = step(2.0, F.y);
F.y -= 2.0 * Dos;
float Col = Rangs[G].x, N = Rangs[G].y;
float K = min(floor(Teinte * N), N - 1.0);
K = fmod(K + Dos * (1.0 + floor(N * 0.5)), N);
return Coins[G].xy + (float2(fmod(K, Col), floor(K / Col)) + F) * Coins[G].zw;
"""
RUE = """
const float3 Tons[NB_TONS] = {TONS};
const float3 Palettes[NB_PALETTES] = {PALETTES};             // premier ton, nombre, rugosité
float K = round(-Uv.x);                                      // 1 peinture, 2 verre, 3 sombre, 4 métal, 5 clair, 6 feuille ; négatif : un visuel
float3 C = Sommet;
Metal = 0.0; Reflet = 0.5; Rugueux = 0.5;
if (Uv.x >= 0.0) { C = Visuel.rgb * 0.92; Rugueux = 0.48; Reflet = 0.4; }
else if (K < 1.5)
{
    float3 Q = Palettes[clamp(int(Uv.y), 0, NB_PALETTES - 1)];
    C *= Tons[int(Q.x + min(floor(frac(Teinte * 13.7) * Q.y), Q.y - 1.0))];
    Rugueux = Q.z;
}
else if (K < 2.5) { Rugueux = 0.06; Reflet = 0.6; }
else if (K < 3.5) { Rugueux = 0.8; Reflet = 0.3; }
else if (K < 4.5) { Rugueux = 0.38; Metal = 0.75; }
else if (K > 5.5) { Rugueux = 0.5; Reflet = 0.35; }
// Poussière au pied, voile du temps partout : une lecture, projetée de côté, ou de dessus là où c'est à plat
float Bas = saturate(1.0 - P.z / 75.0), Peau = (K > 1.5 && K < 2.5) ? 0.25 : 1.0;
C *= lerp(1.0, lerp(0.74, 1.12, Usure.r), Peau * 0.8);
C = lerp(C, float3(0.165, 0.135, 0.100), saturate((Bas * Bas * 0.55 + 0.05) * (Usure.g * 2.4 - 0.5)) * Peau * 0.75);
Rugueux = lerp(Rugueux, 0.85, saturate(Usure.g * 1.4 - 0.45) * 0.35 * Peau);
C *= lerp(0.35, 1.0, Creux);
Lumiere = C * Lampes * 0.5;
return C;
"""


def matiere_rue(g):
    d = json.loads((SOURCE / "rue_mobilier.json").read_text(encoding="utf-8"))
    virgules = lambda n, l: ", ".join(f"float{n}({', '.join(f'{x:.6g}' for x in v)})" for v in l)
    coins, rangs, tons, palettes = [], [], [], []
    for c in d["cases"].values():
        x0, y0, x1, y1 = c[0]
        coins.append([v / d["cote"] for v in (x0, y0, x1 - x0, y1 - y0)])
        rangs.append((sum(q[1] == y0 for q in c), len(c)))
    for p in d["palettes"]:
        palettes.append((len(tons), len(p["couleurs"]), p["rugosite"]))
        tons += p["couleurs"]
    place = PLACE.replace("NB_GENRES", str(len(coins))).replace("COINS", virgules(4, coins)).replace("RANGS", virgules(2, rangs))
    code = RUE.replace("NB_TONS", str(len(tons))).replace("NB_PALETTES", str(len(palettes))).replace("{TONS}", "{" + virgules(3, tons) + "}").replace("{PALETTES}", "{" + virgules(3, palettes) + "}")
    m = refaire_matiere("M_Rue")
    s = noeud(m, unreal.MaterialExpressionVertexColor, -1200, 0)
    uv = noeud(m, unreal.MaterialExpressionTextureCoordinate, -2200, 0), ""
    teinte = noeud(m, unreal.MaterialExpressionPerInstanceCustomData, -2200, 150, const_default_value=.05), ""
    q = unreal.MaterialPositionTransformSource
    p = noeud(m, unreal.MaterialExpressionTransformPosition, -2200, 400, transform_source_type=q.TRANSFORMPOSSOURCE_WORLD, transform_type=q.TRANSFORMPOSSOURCE_INSTANCE)
    relier(noeud(m, unreal.MaterialExpressionWorldPosition, -2500, 400), "", p, "")
    n = noeud(m, unreal.MaterialExpressionVertexNormalWS, -2200, 550)
    a = hlsl(m, place, {"Uv": uv, "Teinte": teinte}, rend=F2, x=-1700, y=0, nom="Case du visuel")
    w = hlsl(m, "return float2(P.x + P.y, P.y * N.z - P.z) / 130.0 + frac(Teinte * float2(97.3, 31.7));", {"P": (p, ""), "N": (n, ""), "Teinte": teinte}, rend=F2, x=-1700, y=300, nom="UV usure")
    k = hlsl(m, code, {"Sommet": (s, ""), "Creux": (s, "A"), "Uv": uv, "Teinte": teinte, "P": (p, ""), "Lampes": lampes(m),
                       "Visuel": (lire_texture(m, "Visuels", (a, ""), texture(SOURCE / "T_Rue_Visuels.png", f"{DOSSIER}/Rue"), "couleur", y=200, parametre=False), "RGBA"),
                       "Usure": (lire_texture(m, "Usure", (w, ""), g["Beton"][0], "detail", y=500, parametre=False), "RGBA")},
             {"Lumiere": F3, "Metal": F1, "Rugueux": F1, "Reflet": F1}, nom="Rue")
    for sortie, propriete in (("return", MP.MP_BASE_COLOR), ("Lumiere", MP.MP_EMISSIVE_COLOR), ("Metal", MP.MP_METALLIC), ("Rugueux", MP.MP_ROUGHNESS), ("Reflet", MP.MP_SPECULAR)):
        sortir(k, sortie, propriete)
    for u in (unreal.MaterialUsage.MATUSAGE_NANITE, unreal.MaterialUsage.MATUSAGE_INSTANCED_STATIC_MESHES):
        mel.set_material_usage(m, u)
    return terminer(m)


def modeles(modele, g, pipe):
    """modele : la fonction de habillage.py. Rend les maillages refaits."""
    f = SOURCE / "rue_mobilier.json"
    if not f.exists():
        return []
    m = matiere_rue(g)
    faits = [modele(SOURCE / o["fichier"], "Rue", o["nom"], {"Rue": m}, pipe) for o in json.loads(f.read_text(encoding="utf-8"))["objets"]]
    dire(f"mobilier des rues : {sum(x is not None for x in faits)} modèles refaits sur {len(faits)}")
    return [x for x in faits if x]
