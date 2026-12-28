"""Étape « sol » : matières du terrain et des toits. Aucune géométrie n'est touchée."""
import unreal
from commun import CODE_RELIEF, COURONNE

from .base import (DOSSIER, F1, F3, LARGE, MP, PILOTE, TRAVAIL_UE, cadre, enregistrer, hlsl, instance, lampes, lire_texture, noeud, refaire_matiere, sortir,
                   terminer, texture)

PAL_SOL = ["#000000", "#d8d3c6", "#c4ad78", "#9db58d", "#86a9bd", "#6685a0", "#b7a7cb", "#d9a0a0"]     # comme TahitiDonnees.cpp
PAL_BATI = ["#000000", "#12907f", "#efa31b", "#d3246c", "#5b57c9"]
GRAIN = {"Goudron": 404, "Beton": 180, "Herbe": 200, "Terre": 130, "Sable": 400, "Tole": 270, "Enduit": 100, "Roche": 5000}
PENTE_BOSSES = .6                   # comme dans 70_sol_textures.py
PAROI = 700     # cm : la même roche, plaquée sur les talus par le côté     # côté réel, cm


def couleur(h):
    """#rrvvbb -> couleur linéaire"""
    c = [int(h[i:i + 2], 16) / 255 for i in (1, 3, 5)]
    return [v / 12.92 if v <= .04045 else ((v + .055) / 1.055) ** 2.4 for v in c]


def palette(p, multiple):
    v = ", ".join("float3({:.4f}, {:.4f}, {:.4f})".format(*couleur(c)) for c in p)
    return (f"const float3 Palette[{len(p)}] = {{{v}}};\nfloat3 Origine = Palette[clamp(int(round(Code * 255.0 / {multiple}.0)), 0, {len(p) - 1})];\n")


def communs(m, mpc):
    """Position, provenance et normale, utiles à toutes les matières exactes."""
    pos = noeud(m, unreal.MaterialExpressionWorldPosition, -2200, 0)
    return {"P": (pos, ""), "Coin": (noeud(m, unreal.MaterialExpressionVectorParameter, -2200, 150, parameter_name="Coin"), ""),
            "Taille": (noeud(m, unreal.MaterialExpressionVectorParameter, -2200, 350, parameter_name="Taille",
                             default_value=unreal.LinearColor(1, 1, 1, 1)), ""),
            "Sommet": (noeud(m, unreal.MaterialExpressionVertexColor, -2200, 600), "R"),
            "Teinte": (noeud(m, unreal.MaterialExpressionVertexColor, -2200, 750), "G"),
            "Provenance": (noeud(m, unreal.MaterialExpressionCollectionParameter, -2200, 900, collection=mpc, parameter_name="Provenance"), ""),
            "NM": (noeud(m, unreal.MaterialExpressionVertexNormalWS, -2200, 1050), "")}


def uv_carte(m, c):
    return hlsl(m, "return (P.xy - Coin.xy) / Taille.xy;", {k: c[k] for k in ("P", "Coin", "Taille")}, rend=unreal.CustomMaterialOutputType.CMOT_FLOAT2,
                x=-1700, nom="UV carte")


def uv_grain(m, c, cm, y):
    return hlsl(m, f"return P.xy / {cm:.1f};", {"P": c["P"]}, rend=unreal.CustomMaterialOutputType.CMOT_FLOAT2, x=-1700, y=y, nom=f"UV {cm}")


def grains():
    d = f"{DOSSIER}/Matieres"
    r = {}
    for nom in GRAIN:
        r[nom] = (texture(TRAVAIL_UE / "matieres" / f"T_{nom}_D.png", d, "detail"), texture(TRAVAIL_UE / "matieres" / f"T_{nom}_N.png", d, "normale"))
    return r


SOL = """
// Villes voisines : image à 4 m au lieu de 16, fondue sur ses bords
float2 Marge = saturate(min(UvC, 1.0 - UvC) * 14.0);
Couleur = lerp(Couleur, Voisines, Marge.x * Marge.y * (1.0 - Ville));
Zones.r *= 1.0 - Tablier;                                       // sur un pont (84_ponts.py), la rue ; dessous, la rivière
// Terre : la même empreinte revenait tous les 1,30 m et se lisait comme un pavage. Deux lectures décalées au hasard se relaient.
float2 Ut = P.xy / GRAIN_TERRE, Utx = ddx(Ut), Uty = ddy(Ut);
float Kt = 4.0 + 4.0 * sin(P.x / 210.0 + 2.0 * sin(P.y / 330.0)) * sin(P.y / 180.0 + 2.0 * sin(P.x / 290.0));
float2 Ua = Ut + sin(float2(3.0, 7.0) * floor(Kt)), Ub = Ut + sin(float2(3.0, 7.0) * (floor(Kt) + 1.0));
float4 TerreD = Texture2DSampleGrad(TerreT, TerreTSampler, Ua, Utx, Uty);
float3 NTerre = 0.0;
[branch] if (Distance < 9000.0 && Cote < 0.55 && Masques.g < 0.95)           // là où la terre se voit
{
    float4 Tb = Texture2DSampleGrad(TerreT, TerreTSampler, Ub, Utx, Uty);
    float Relais = smoothstep(0.3, 0.7, frac(Kt) + (Tb.g - TerreD.g) * 0.3);
    TerreD = lerp(TerreD, Tb, Relais);
    NTerre.xy = lerp(Texture2DSampleGrad(TerreNT, TerreNTSampler, Ua, Utx, Uty).xy, Texture2DSampleGrad(TerreNT, TerreNTSampler, Ub, Utx, Uty).xy, Relais) * 2.0 - 1.0;
    NTerre *= saturate(3.0 - Distance / 3000.0);
}
// Masques : distance au bord de chaussée, herbe, marquage
float Loin = saturate((Distance - 4000.0) / 26000.0);           // le grain s'efface, la répétition ne se voit pas
float ABordure = saturate(Zones.g * 2.0 - 1.0) * Ville, Couvert = saturate(1.0 - Zones.g * 2.0) * Ville;
// Sans bordure, le goudron s'arrête en dentelle : 15 cm de plus ou de moins, au gré des graviers
float Bord = ((Cote - 0.5) * 8.0 + (1.0 - ABordure) * (1.0 - Loin) * ((Goudron.g - 0.5) * 0.35 + (TerreD.g - 0.5) * 0.35)) * Ville;
Bord = lerp(Bord, 3.0, Tablier);
float Net = clamp(fwidth(Cote) * 5.0, 0.02, 0.5);              // m : un bord est franc, à un pixel près
float Rue = smoothstep(-Net, Net, Bord) * Ville * lerp(smoothstep(0.76, 0.88, NM.z + (Goudron.g - 0.5) * 0.15), 1.0, Tablier);      // aucune rue ne monte à 30° : là, c'est le talus
float Clarte = dot(Couleur, float3(0.3, 0.6, 0.1));
// Trottoirs (70_sol_textures.py) : leur largeur, jusqu'au mur ou à la clôture relevés, se lit le long de la rue ; comparée à la distance au bord, exacte, elle donne une
// limite franche avec une image à 1 m. Au-delà de 4 m, l'image du bord est à fond : l'autre, plus grossière, prend le relais.
// Dans les hauteurs, sans vrai trottoir, le bas-côté est moins net
float Soin = 1.0 - smoothstep(1500.0, 3500.0, P.z), Pave = step(0.5, Trottoirs.g);
float Bout = Trottoirs.r * 8.0 + (Cote > 0.012 ? (Cote - 0.5) * 8.0 : (Masques.r - 0.5) * 16.0) + (1.0 - Soin) * (0.6 * (HerbeD.g - 0.5) + 0.4 * sin(P.x / 340.0) * sin(P.y / 410.0));      // m jusqu'à sa limite
float Dur = smoothstep(-Net, Net, Bout) * step(0.04, Trottoirs.r) * (1.0 - Rue) * Ville * lerp(smoothstep(0.90, 0.96, NM.z), 1.0, Pave);
// De près, la limite entre herbe et terre suit les brins et les mottes, pas la maille de 50 cm
float Herbe = lerp(smoothstep(0.40, 0.60, Masques.g + (HerbeD.g - TerreD.g) * 0.7), Masques.g, Loin) * (1.0 - Rue) * (1.0 - Dur) * Ville;
// Loin des rues, le même drapeau que les bordures dit un sol dur : court ou canal
float Mineral = lerp(smoothstep(0.35, 0.65, (Clarte - 0.075) / 0.05 + (Beton.g - TerreD.g) * 0.8), saturate((Clarte - 0.075) / 0.05), Loin);
Mineral = max(max(Mineral, ABordure * smoothstep(1.7, 2.3, -Bord)) * (1.0 - Herbe), Dur) * (1.0 - Rue);
float Terre = saturate(1.0 - Rue - Herbe - Mineral);
// Le passage d'une pente à l'autre suit les mottes et les cailloux : la normale seule dessinait les triangles du relief
float Motte = TerreD.g * 0.35 + Goudron.g * 0.25 + Roche.g * 0.40 - 0.5;
float Raide = saturate((0.80 - NM.z + Motte * 0.25) / 0.15), Plat = smoothstep(0.84, 0.94, NM.z + Motte * 0.20);

TerreD.rgb = lerp(TerreD.rgb, 0.5, 0.45 * saturate((Clarte - 0.05) / 0.05) * Plat);              // une cour tassée, pas un labour
float4 G = Goudron * Rue + Beton * Mineral + HerbeD * Herbe + TerreD * Terre;
float3 N = NGoudron * Rue * 0.7 + NBeton * Mineral * 0.7 + NHerbe * Herbe * 1.1 + NTerre * Terre;
// Talus : la matière est plaquée dans le plan de la pente. Plaquée par le côté, sur un axe fixe, elle s'étirait en longues stries dès que la pente était de biais.
// Deux lectures, tournées de 45 degrés, se relaient : chacune change d'orientation là où l'autre est seule (matiere_sol).
float2 Aval = NM.xy / max(length(NM.xy), 0.0001);
float Biais = smoothstep(0.30, 0.70, 4.0 * Aval.x * Aval.x * Aval.y * Aval.y);
float4 Paroi = lerp(ParoiA, ParoiB, Biais);
Paroi.rgb = lerp(Paroi.ggg, Paroi.rgb, 0.4) * lerp(1.0, Roche.ggg * 2.0, 0.35);              // sa mousse est trop jaune pour un talus de Tahiti
G = lerp(G, lerp(Paroi, Roche, Loin), Raide * (1.0 - Rue));
N = lerp(N, NRoche * Loin, Raide * (1.0 - Rue));
float2 AvalA = abs(Aval.x) > abs(Aval.y) ? float2(Aval.x > 0.0 ? 1.0 : -1.0, 0.0) : float2(0.0, Aval.y > 0.0 ? 1.0 : -1.0), AvalB = float2(Aval.x > 0.0 ? 0.70711 : -0.70711, Aval.y > 0.0 ? 0.70711 : -0.70711);
float3 Cassures = lerp(NParoiA.x * float3(AvalA.y, -AvalA.x, 0.0) + NParoiA.y * float3(-0.616 * AvalA, 0.788), NParoiB.x * float3(AvalB.y, -AvalB.x, 0.0) + NParoiB.y * float3(-0.616 * AvalB, 0.788), Biais)
                * 1.3 * Raide * (1.0 - Rue) * (1.0 - Loin);

float Nu = (1.0 - Rue) * (1.0 - Mineral);
float3 C = Couleur * lerp(G.rgb * 2.0, 1.0, max(Loin, Nu * saturate((Distance - 3000.0) / 9000.0)));
// Talus de près, entre les plantes de 98_talus.py : terre rouge-brun, et la roche seulement par plaques. Aussi claire que la mesure ; au-delà de 150 m, la mesure seule (déduit).
float Bute = Raide * (1.0 - Rue) * Ville * step(0.0, P.z);
[branch] if (Bute > 0.01)
{
    // Un talus d'un mètre ou deux de large est plus étroit que l'image du satellite, et souvent dans l'ombre ce jour-là : jamais plus noir que du basalte mouillé
    C *= lerp(1.0, clamp(0.062 / max(Clarte, 0.001), 1.0, 3.0), Bute);
    float Pres_ = Bute * saturate((15000.0 - Distance) / 7000.0) * smoothstep(250.0, 450.0, P.z);                 // au bord de l'eau, c'est l'enrochement
    float2 Qt = float2(P.x + 0.6 * P.z, P.y - 0.6 * P.z) / 910.0;
    float Tm = Texture2DSampleGrad(TerreT, TerreTSampler, Qt, ddx(Qt), ddy(Qt)).g;
    float Affleure = smoothstep(0.52, 0.66, Tm + (Paroi.g - 0.5) * 0.45) * smoothstep(0.80, 0.55, NM.z);
    float3 Rouge = float3(0.118, 0.066, 0.036) * clamp(Clarte / 0.075, 0.60, 1.5) * lerp(0.42, 1.45, saturate(0.5 + (Paroi.g - 0.5) * 1.1 + (Tm - 0.5) * 0.9));
    C = lerp(C, Rouge, Pres_ * (1.0 - 0.85 * Affleure) * 0.78);
    Cassures *= lerp(1.0, 0.45 + 0.55 * Affleure, Pres_);
}
// De 20 à 700 m, entre ce grain et les mailles de 50 cm : touffes, mottes et blocs d'un demi-mètre à trois mètres, sans changer la teinte moyenne (déduit)
float Milieu = smoothstep(2000.0, 8000.0, Distance) * (1.0 - smoothstep(40000.0, 80000.0, Distance)) * Nu * Ville * saturate(P.z / 100.0);
float3 Px = ddx(P), Py = ddy(P);
[branch] if (Milieu > 0.01)
{
    float3 Vers = pow(abs(NM), 5.0);
    Vers /= dot(Vers, 1.0);
    float Tache = 0.0;
    float4 Tourne = float4(0.292, -0.956, 0.956, 0.292) / 1130.0;
    for (int f = 0; f < 2; f++)                                 // deux échelles, tournées l'une par rapport à l'autre : aucune répétition ne se voit
    {
        #define TOURNER(q) float2(dot(q, Tourne.xy), dot(q, Tourne.zw))
        float d = 0.5 * saturate(1.0 - dot(step(0.10, Vers), Vers));
        [branch] if (Vers.z > 0.10) { d += Vers.z * Texture2DSampleGrad(TerreT, TerreTSampler, TOURNER(P.xy), TOURNER(Px.xy), TOURNER(Py.xy)).g; }
        [branch] if (Vers.x > 0.10) { d += Vers.x * Texture2DSampleGrad(TerreT, TerreTSampler, TOURNER(P.yz), TOURNER(Px.yz), TOURNER(Py.yz)).g; }
        [branch] if (Vers.y > 0.10) { d += Vers.y * Texture2DSampleGrad(TerreT, TerreTSampler, TOURNER(P.xz), TOURNER(Px.xz), TOURNER(Py.xz)).g; }
        Tache += d - 0.5;
        Tourne = float4(0.857, 0.515, -0.515, 0.857) / 4270.0;
    }
    C *= max(1.0 + Tache * lerp(0.35 + 0.35 * Herbe, 1.2, saturate((0.97 - NM.z) / 0.15)) * Milieu, 0.2);
}
// Trottoirs pavés, là où une photo en montre (70_sol_textures.py) : 20 x 10 cm, en chevrons, rouges ou gris. Sous un pixel, le dessin s'efface.
float2 Pa = float2(P.x + P.y, P.y - P.x) * 0.0707107, Ca = floor(Pa), Qa = frac(Pa);
float Ka = fmod(fmod(Ca.x - Ca.y, 4.0) + 4.0, 4.0);
bool Debout = Ka > 1.5;
float2 Dec = float2(Ka > 0.5 && Ka < 1.5 ? 1.0 : 0.0, Ka > 1.5 && Ka < 2.5 ? 1.0 : 0.0);
float2 Ba = min(Qa + Dec, (Debout ? float2(1.0, 2.0) : float2(2.0, 1.0)) - Qa - Dec), Ia = Ca - Dec;
float Fin = saturate(1.3 - 1.6 * max(fwidth(Pa.x), fwidth(Pa.y)));
Pave *= Dur;
float Joint = 1.0 - smoothstep(0.03, 0.10, min(Ba.x, Ba.y));
float Hasard = frac(sin(dot(Ia, float2(12.9898, 78.233))) * 43758.5453);
float3 Brique = lerp(float3(0.150, 0.140, 0.126), float3(0.170, 0.066, 0.052), step(0.5, Trottoirs.b));
Brique *= lerp(0.90, lerp(0.78 + 0.40 * Hasard, 0.42, Joint), Fin) * lerp(1.0, G.g * 2.0, 0.25) * lerp(0.75, 1.15, saturate(Clarte * 5.0));
C = lerp(C, Brique, Pave * (1.0 - Loin));
// Ailleurs, le trottoir est en goudron comme la rue, un peu plus usé : vues de rue de 2025.
float Dalle = step(0.5, Trottoirs.b) * step(Trottoirs.g, 0.5) * Dur, Trottoir = Dur - Pave - Dalle;                          // béton coulé, goudron
C = lerp(C, float3(0.122, 0.112, 0.096) * lerp(Beton.rgb * 2.0 * lerp(0.60, 1.25, TerreD.g), 1.0, Loin), Dalle * 0.88);
C = lerp(C, float3(0.078, 0.074, 0.069) * lerp(Goudron.rgb * 2.0, 1.0, Loin), Trottoir * 0.85);
// Sans mur, il finit par une rive de béton de 10 cm ; contre un mur, elle passe dessous
C = lerp(C, float3(0.175, 0.165, 0.145) * Beton.g * 2.0, 0.85 * Dur * Soin * (1.0 - smoothstep(0.10 - Net * 0.5, 0.10 + Net, Bout)) * saturate(0.08 / Net) * (1.0 - Loin));
N = lerp(N, NGoudron * 0.8, Trottoir);

// Usure de la chaussée (95_chaussee.py) : deux bandes polies par voie, l'huile entre les deux, des fissures dans les petites rues. Déduit, sauf la place des voies.
float Poli = 0.0;
float2 Sens2 = Trafic.ba * 2.0 - 1.0, Va = normalize(float2(sqrt(saturate(0.5 + 0.5 * Sens2.x)), (Sens2.y > 0.0 ? -1.0 : 1.0) * sqrt(saturate(0.5 - 0.5 * Sens2.x))) + 1e-4);     // sens de la rue, y vers le sud
float Empreinte = max(fwidth(P.x), fwidth(P.y));                // cm par pixel
[branch] if ((Rue > 0.01 || Trottoir > 0.01) && Distance < 25000.0)
{
    float2 Travers = float2(-Va.y, Va.x);
    float Etroit = abs(dot(ddx(P.xy), Travers)) + abs(dot(ddy(P.xy), Travers));                  // cm par pixel, en travers de la rue
    float Tn = Texture2DSampleGrad(TerreT, TerreTSampler, P.yx / 1370.0, ddx(P.yx) / 1370.0, ddy(P.yx) / 1370.0).g - 0.5;       // des taches d'un à dix mètres
    float Lat = Voie * 250.0 + Tn * 12.0, Voit = saturate(1.6 - Etroit / 28.0);
    float Ecart2 = (Lat - 76.0) / 27.0, Bande = exp(-Ecart2 * Ecart2) * Voit, Huile = exp(-Lat * Lat / 676.0) * Voit;
    float Passage = Trafic.r * Rue * (0.85 + Tn);
    Poli = saturate(Bande * Passage);
    C *= lerp(1.0, lerp(0.78, 1.20, Trottoirs.a), Rue);                                         // l'âge du goudron : une valeur par rue
    C *= 1.0 + 0.05 * Poli - 0.15 * Huile * Passage - 0.10 * smoothstep(110.0, 190.0, Lat) * Passage + (0.35 * Tn) * (Rue + Trottoir) * (1.0 - Loin);
    Poli *= 1.0 - Provenance;
    [branch] if (Distance < 7000.0)
    {
        // Fissures : par plaques, là où l'on roule peu : les vues de rue montrent des grands axes unis ; elles se suivent en mailles de 40 cm à un mètre
        float Zf = smoothstep(0.10, 0.22, Texture2DSampleGrad(TerreT, TerreTSampler, P.xy / 5300.0 + 0.37, ddx(P.xy) / 5300.0, ddy(P.xy) / 5300.0).g - 0.5) * (Rue * saturate(1.3 - 2.0 * Trafic.r) * (0.35 + 1.1 * Trottoirs.a) + 0.5 * Trottoir) * saturate(1.8 - Empreinte / 1.5);
        [branch] if (Zf > 0.02)
        {
            float2 q = (P.xy + 14.0 * (float2(Goudron.g, TerreD.g) - 0.5)) / 78.0, c0 = floor(q);
            float d1 = 9.0, d2 = 9.0;
            for (uint i = 0; i < 9; i++)
            {
                float2 c = c0 + float2(i % 3, i / 3) - 1.0;
                float2 v = c + frac(sin(float2(dot(c, float2(127.1, 311.7)), dot(c, float2(269.5, 183.3)))) * 43758.5453) - q;
                float d = dot(v, v);
                if (d < d1) { d2 = d1; d1 = d; } else if (d < d2) { d2 = d; }
            }
            float Ecart_ = (sqrt(d2) - sqrt(d1)) * 39.0;           // cm jusqu'à la fissure
            C *= 1.0 - 0.62 * Zf * (1.0 - smoothstep(0.35, 0.8 + Empreinte, Ecart_));
        }
    }
}
// Feuilles tombées : le long des bordures et sous les arbres, sur tout ce qui est dur
[branch] if (Ville > 0.5 && Distance < 4500.0 && Trafic.g > 0.03)
{
    float Sol_ = saturate(Rue + Dur + Mineral) * Plat, Pied = exp(-max(Bord, 0.0) * 2.2) * Rue * ABordure, Reste = 0.10 * (1.0 - Rue) + 0.02 * Rue * (1.0 - Poli);
    float Combien = saturate(Trafic.g * (0.55 * Pied + Reste * 1.3)) * Sol_ * saturate(1.7 - Empreinte / 1.7);
    [branch] if (Combien > 0.004)
        for (int e = 0; e < 2; e++)
        {
            float Pf = e ? 7.0 : 11.5;
            float2 q = (e ? P.yx + 3.7 : P.xy) / Pf, c = floor(q);
            float4 h = frac(sin(float4(dot(c, float2(127.1, 311.7)), dot(c, float2(269.5, 183.3)), dot(c, float2(419.2, 371.9)), dot(c, float2(73.7, 157.3))) + e * 1.7) * 43758.5453);
            float2 v = q - c - 0.5 - 0.22 * (h.xy - 0.5);
            float s0 = sin(h.z * 6.2832), c0 = cos(h.z * 6.2832);
            v = float2(v.x * c0 - v.y * s0, v.x * s0 + v.y * c0) * Pf;                                  // cm
            float Lf = Pf * 0.33 * (0.7 + 0.5 * h.y), Forme = 1.0 - abs(v.x) / Lf;                                 // une amande
            float Feuille = step(h.w, Combien) * smoothstep(0.0, max(Empreinte, 0.25), Lf * 0.42 * sqrt(saturate(Forme)) * saturate(Forme * 1.6) - abs(v.y));
            float3 Tf = h.x < 0.45 ? float3(0.150, 0.078, 0.030) : h.x < 0.75 ? float3(0.075, 0.042, 0.020) : h.x < 0.92 ? float3(0.270, 0.170, 0.045) : float3(0.080, 0.105, 0.030);
            C = lerp(C, Tf * (0.75 + 0.5 * h.y) * (1.0 - 0.35 * exp(-v.y * v.y * 60.0)), Feuille);
            N = lerp(N, float3(v.y * c0, v.y * s0, 0.0) * 0.35, Feuille);
            Poli *= 1.0 - Feuille;
        }
}
N *= 1.0 - 0.35 * Poli;
N *= 1.0 - 0.6 * Pave;
// Sans bordure, le goudron s'effrite : gravillons et terre mêlés sur 40 cm
float Effrite = (1.0 - ABordure) * (1.0 - smoothstep(0.10, 0.55, Bord + (Goudron.g - 0.5) * 0.9 + (TerreD.g - 0.5) * 0.5)) * Rue * (1.0 - Tablier) * (1.0 - Loin);
C = lerp(C, float3(0.140, 0.108, 0.078) * lerp(0.4, 1.6, Goudron.g), 0.75 * Effrite);
// L'usure sombre du caniveau, puis la bordure de béton, larges de 20 cm
C *= lerp(1.0, 0.72, smoothstep(-0.05, 0.10, Bord) * (1.0 - smoothstep(0.15, 0.55, Bord)) * ABordure * (1.0 - Loin * 0.7));
float Bordure = smoothstep(-0.30, -0.24, Bord) * (1.0 - smoothstep(-0.10, -0.04, Bord)) * ABordure * (1.0 - Herbe * 0.6);
C = lerp(C, float3(0.21, 0.20, 0.18) * G.r * 2.0, Bordure * 0.75 * (1.0 - Loin) * smoothstep(5000.0, 12000.0, Distance));   // de près, la vraie bordure de 78_rues.py suffit
float Trait = smoothstep(0.35, 0.60, Masques.b) * Rue;
// Le laser voit la peinture par mailles de 50 cm, quatre fois trop larges : elle ne renforce les traits de 78_rues.py que de loin
C = lerp(C, float3(0.55, 0.55, 0.52) * lerp(1.0, G.g * 2.0, 0.6), Trait * 0.45 * smoothstep(6000.0, 20000.0, Distance));

// Versants lointains : grain et relief de la canopée relevée au laser
float Foret = Versant * saturate((Couleur.g / max(Couleur.r, 0.001) - 1.15) / 0.35) * step(300.0, P.z);
float Large_ = 0.0;
[branch] if (Foret > 0.01 && Distance > 25000.0)
{
    // De loin, des couronnes de huit mètres se fondent en un vert lisse : le même motif, quatre fois plus grand et tourné, garde les bosquets et les creux. Sa moyenne est 1 : la teinte mesurée reste.
    float2 q = float2(P.x * 0.819 + P.y * 0.574, P.y * 0.819 - P.x * 0.574) / 117000.0;
    Large_ = (CanopeeT.SampleGrad(CanopeeTSampler, q, ddx(q), ddy(q)).g * 2.0 - 1.0) * smoothstep(25000.0, 90000.0, Distance);
}
C *= lerp(1.0, CanopeeD * 2.0 * (1.0 + 2.2 * Large_), Foret);
// Les bandes étroites du satellite exagèrent le vert : ramené à ce que voit un appareil photo. Gris, terres et fond marin ne bougent pas.
C += max(0.0, C.g - C) * float3(0.42, 0.0, 0.0) * step(0.0, P.z);
// Touffes, mottes et rigoles d'un à quinze mètres, déduites là où le laser n'a rien vu (70_sol_textures.py)
float2 Pli = lerp(N.xy * (1.0 - Loin) + (Zones.ba - 0.502) * 2.0 * PENTE_BOSSES * Ville * (1.0 - Rue), NCanopee.xy * 0.9, Foret);

// Petits fonds : le satellite y voit des taches de 10 m. Pâtés de corail et sable, plus petits que ses pixels, ajoutés par-dessus (déduits) ; la teinte moyenne ne change pas.
float Fond = saturate(-P.z / 50.0 - 0.6) * saturate(1.0 + P.z / 900.0) * (1.0 - Rue);              // la trémie du boulevard Pomare est sous le niveau de la mer, au sec
float Pate = 0.0;
[branch] if (Fond > 0.01)
{
    // Trois tailles mêlées, vingt mètres, huit et un, sur des grilles tournées : une seule faisait une peau de léopard, répétée tous les 50 m
    float2 q = float2(P.x * 0.643 - P.y * 0.766, P.x * 0.766 + P.y * 0.643) / 61000.0;
    Pate = smoothstep(-0.02, 0.05, CanopeeD.g - 0.5 + 1.3 * (CanopeeT.SampleGrad(CanopeeTSampler, q, ddx(q), ddy(q)).g - 0.5) + 0.10 * (Roche.g - 0.5));
    C *= lerp(1.0, lerp(1.28, 0.62, Pate), Fond);                                                       // moyenne : 1
    Pate *= Fond * smoothstep(0.72, 0.86, NM.z);
}
Pli = lerp(Pli, NRoche.xy * 0.8, Pate);

// Quais et tombants sous l'eau : béton et roche couverts d'algues, jamais du sable
C *= lerp(1.0, float3(0.10, 0.13, 0.12), saturate((0.75 - NM.z) / 0.3) * saturate(-P.z / 60.0) * (1.0 - Rue));

Rugosite = lerp(lerp(max(G.a, 0.80), 0.92, Loin), 0.95, Foret);
// L'herbe et la terre se font de l'ombre à elles-mêmes : à contre-jour, le reflet rasant d'une surface lisse les blanchissait plus que le soleil ne les éclaire
Reflet = lerp(0.05, 0.35, saturate(Rue + 0.5 * (Mineral * (1.0 - Raide) + Trottoir + Pave)) * (1.0 - Foret));
Rugosite = lerp(Rugosite, 0.55, 0.3 * Poli);                                // le caillou poli renvoie le soleil bas, le reste du goudron non
Reflet = lerp(Reflet, 0.40, Poli);
float3 Haut = NM, Creux = float3(Pli, 0.0) + Cassures;
// Rivières : de l'eau basse au milieu du lit, des galets qui affleurent vers les bords. Déduit, sauf le tracé ; le relief ne bouge pas.
float Pixel = max(fwidth(P.x), fwidth(P.y));                    // cm : sous un pixel, galets et rides s'effacent
[branch] if (Zones.r * Ville > 0.02)
{
    float Pierre = 0.0, Ton = 0.0, Cellule = 58.0, Canal = smoothstep(0.53, 0.70, Zones.g);
    float2 Flanc = 0.0, Axe = float2(0.809, 0.588);
    for (int e = 0; e < 2; e++)                                 // galets de 40 cm, puis de 15
    {
        float2 q = float2(dot(P.xy, Axe), dot(P.xy, float2(-Axe.y, Axe.x))) / Cellule, c0 = floor(q), v1 = 0.0;
        float d1 = 8.0, h1 = 0.0;
        for (uint i = 0; i < 9; i++)
        {
            float2 c = c0 + float2(i % 3, i / 3) - 1.0;
            float3 h = frac(c.xyx * float3(0.1031, 0.1030, 0.0973) + e * 0.37);
            h += dot(h, h.yzx + 33.33);
            h = frac((h.xxy + h.yzz) * h.zyx);
            float2 v = (c + 0.05 + 0.9 * h.xy - q) * (0.75 + 0.8 * h.z);
            if (dot(v, v) < d1) { d1 = dot(v, v); v1 = v; h1 = h.z; }
        }
        float Net = saturate(1.6 - 4.0 * Pixel / Cellule), Bombe = saturate(1.3 - d1 * 4.0);
        Pierre += lerp(0.45, Bombe * (0.35 + 0.65 * h1), Net) * (e ? 0.30 : 0.70);
        Ton += (h1 - 0.5) * Net * (e ? 0.5 : 0.8) - (1.0 - smoothstep(0.0, 0.25, Bombe)) * Net * 0.45;
        Flanc -= (v1.x * Axe + v1.y * float2(-Axe.y, Axe.x)) * step(0.01, Bombe) * step(Bombe, 0.99) * Net * (e ? 0.6 : 1.0);
        Cellule = 21.0;
        Axe = float2(0.940, -0.342);
    }
    Pierre = lerp(Pierre, 0.28 + (Beton.g - 0.5) * 0.3, Canal);
    Ton *= 1.0 - Canal;
    Flanc *= 1.0 - Canal;
    float Prof = (Zones.r - 0.5) * 1.2 - (Pierre - 0.28) * 0.42;             // m d'eau au-dessus de la pierre
    float Eau = smoothstep(-0.015, 0.02, Prof) * smoothstep(-10.0, 15.0, P.z) * smoothstep(0.02, 0.10, Zones.r) * (1.0 - Provenance);
    float Bassin = smoothstep(0.90, 0.98, Zones.r), Sec = smoothstep(0.02, 0.20, Zones.r) * (1.0 - Bassin);
    C *= lerp(1.0, exp(Ton) * lerp(0.62, 1.0, smoothstep(0.02, 0.14, -Prof)), Sec);
    Creux = lerp(Creux, float3(Flanc, 0.0), Sec);
    // Sous l'eau, le fond se voit à travers une lame brun-vert ; elle ne renvoie que 2 % de la lumière de face
    C = lerp(C, lerp(C * float3(0.50, 0.50, 0.38), float3(0.014, 0.019, 0.011), saturate(Prof * 2.6)), Eau);
    float Fin = log2(max(Pixel * 1024.0 / 420.0, 1.0));
    float2 Ride = Texture2DSampleLevel(Vagues, VaguesSampler, P.xy / 420.0 + float2(0.031, 0.017) * Temps, Fin).xy
                + Texture2DSampleLevel(Vagues, VaguesSampler, P.yx / 270.0 - float2(0.023, 0.041) * Temps, Fin + 0.6).xy - 1.0;
    Haut = normalize(lerp(Haut, float3(0.0, 0.0, 1.0), Eau));
    Creux = lerp(Creux, float3(Ride * 0.22, 0.0), Eau);
    Rugosite = lerp(lerp(Rugosite, 0.62, Sec), 0.09, Eau);
    Reflet = lerp(Reflet, 0.25, Eau);
}
Lumiere = C * Lampes * Ville * (1.0 - Provenance);
// Sous une forêt, le ciel n'arrive qu'entre les feuilles : les arbres n'ont pas de champ de distance, la lumière indirecte les ignore
Ombre = lerp(1.0, 0.30, Couvert * (1.0 - Provenance));
Normale = normalize(Haut + Creux * (1.0 - Provenance));
return lerp(C, Origine, Provenance);
"""


def compresser(t, format_):
    """Autre format que ceux de base.texture, gardé d'un import à l'autre."""
    if t.get_editor_property("compression_settings") != format_:
        t.set_editor_property("compression_settings", format_)
        enregistrer(t)
    return t


CALQUES = "return L * Calque.a + Calque.rgb * Lampes * Ville * (1.0 - Provenance);"           # DBuffer : couleur déjà multipliée par l'opacité, alpha : ce qui reste du sol


def matiere_sol(mpc, g, sol, pilote, cote, zones, vagues, canopee, couronne, voies, trafic, trottoirs):
    m = refaire_matiere("M_Sol")
    m.set_editor_property("tangent_space_normal", False)        # normales données dans le repère de la scène
    c = communs(m, mpc)
    uv = uv_carte(m, c)
    e = {k: c[k] for k in ("P", "Provenance", "NM")} | {"Code": c["Sommet"], "Tablier": c["Teinte"]}
    e["Couleur"] = (lire_texture(m, "Photo", (uv, ""), sol, y=-300), "RGB")
    bord = lire_texture(m, "Bord", (uv, ""), cote, "detail", y=-900, parametre=False)
    bord.set_editor_property("sampler_type", unreal.MaterialSamplerType.SAMPLERTYPE_LINEAR_GRAYSCALE)
    e["Cote"] = (bord, "R")
    voie = lire_texture(m, "Voies", (uv, ""), voies, "detail", y=-1400, parametre=False)
    voie.set_editor_property("sampler_type", unreal.MaterialSamplerType.SAMPLERTYPE_LINEAR_GRAYSCALE)
    e["Voie"] = (voie, "R")
    e["Trafic"] = (lire_texture(m, "Trafic", (uv, ""), trafic, "detail", y=-1600, parametre=False), "RGBA")
    e["Trottoirs"] = (lire_texture(m, "Trottoirs", (uv, ""), trottoirs, "detail", y=-2100, parametre=False), "RGBA")
    e["Zones"] = (lire_texture(m, "Zones", (uv, ""), zones, "detail", y=-1200, parametre=False), "RGBA")
    e["Vagues"] = (noeud(m, unreal.MaterialExpressionTextureObject, -1200, -1500, texture=vagues,
                         sampler_type=unreal.MaterialSamplerType.SAMPLERTYPE_LINEAR_COLOR), "")
    e["Temps"] = (noeud(m, unreal.MaterialExpressionTime, -1200, -1700), "")
    e["Masques"] = (lire_texture(m, "Masques", (uv, ""), pilote, "masques", y=0), "RGBA")
    o, n, l, h, pas = COURONNE
    x = cadre((o, n, l * pas, h * pas))
    u = hlsl(m, "return (P.xy - Coin.xy) / Taille.xy;", {"P": c["P"]} | {n: (noeud(m, unreal.MaterialExpressionConstant4Vector, -2200, 1200 + 150 * i, constant=unreal.LinearColor(*v)), "")
                                                                         for i, (n, v) in enumerate(x.items())}, rend=unreal.CustomMaterialOutputType.CMOT_FLOAT2, x=-1700, y=1200, nom="UV couronne")
    e["UvC"] = (u, "")
    e["Voisines"] = (lire_texture(m, "Couronne", (u, ""), couronne, y=-600, parametre=False), "RGB")
    for i, (nom, ed, en) in enumerate((("Goudron", "Goudron", "NGoudron"), ("Beton", "Beton", "NBeton"), ("Herbe", "HerbeD", "NHerbe"),
                                       ("Roche", "Roche", "NRoche"))):
        u = uv_grain(m, c, GRAIN[nom], 300 + 500 * i)
        e[ed] = (lire_texture(m, nom, (u, ""), g[nom][0], "detail", y=300 + 500 * i, parametre=False), "RGBA")
        e[en] = (lire_texture(m, nom + "N", (u, ""), g[nom][1], "normale", y=550 + 500 * i, parametre=False), "RGB")
    for i, (cote, aval) in enumerate((("A", "abs(NM.x) > abs(NM.y) ? float2(NM.x > 0.0 ? 1.0 : -1.0, 0.0) : float2(0.0, NM.y > 0.0 ? 1.0 : -1.0)"),
                                      ("B", "float2(NM.x > 0.0 ? 0.70711 : -0.70711, NM.y > 0.0 ? 0.70711 : -0.70711)"))):       # plan penché de 52 degrés, face à la pente
        u = hlsl(m, f"float2 D = {aval};\nreturn float2(dot(P.xy, float2(D.y, -D.x)), dot(P.xy, D) * 0.616 - P.z * 0.788) / {PAROI:.1f};", {"P": c["P"], "NM": c["NM"]}, rend=unreal.CustomMaterialOutputType.CMOT_FLOAT2, x=-1700, y=3700 + 300 * i, nom=f"UV paroi {cote}")
        e["Paroi" + cote] = (lire_texture(m, "Paroi" + cote, (u, ""), g["Roche"][0], "detail", y=3700 + 500 * i, parametre=False), "RGBA")
        e["NParoi" + cote] = (lire_texture(m, "NParoi" + cote, (u, ""), g["Roche"][1], "normale", y=3950 + 500 * i, parametre=False), "RGB")
    t = unreal.MaterialSamplerType                              # lues plusieurs fois dans le calcul, à l'endroit qu'il choisit
    for i, (nom, image, genre) in enumerate((("TerreT", g["Terre"][0], t.SAMPLERTYPE_LINEAR_COLOR), ("TerreNT", g["Terre"][1], t.SAMPLERTYPE_NORMAL))):
        e[nom] = (noeud(m, unreal.MaterialExpressionTextureObject, -1200, -1900 - 200 * i, texture=image, sampler_type=genre), "")
    u = uv_grain(m, c, 25600, 2900)
    e["CanopeeD"] = (lire_texture(m, "Canopee", (u, ""), canopee[0], "detail", y=2900, parametre=False), "RGB")
    e["NCanopee"] = (lire_texture(m, "CanopeeN", (u, ""), canopee[1], "normale", y=3150, parametre=False), "RGB")
    e["CanopeeT"] = (noeud(m, unreal.MaterialExpressionTextureObject, -1200, -2500, texture=canopee[0], sampler_type=t.SAMPLERTYPE_LINEAR_COLOR), "")
    e["Distance"] = (noeud(m, unreal.MaterialExpressionPixelDepth, -1200, 3400), "")
    e["Ville"] = (noeud(m, unreal.MaterialExpressionScalarParameter, -1200, 3500, parameter_name="Ville", default_value=1.0), "")
    e["Versant"] = (noeud(m, unreal.MaterialExpressionScalarParameter, -1200, 3600, parameter_name="Versant", default_value=0.0), "")
    e["Lampes"] = lampes(m)
    k = hlsl(m, palette(PAL_SOL, CODE_RELIEF) + f"const float PENTE_BOSSES = {PENTE_BOSSES}, GRAIN_TERRE = {GRAIN['Terre']}.0;\n" + SOL, e, {"Rugosite": F1, "Reflet": F1, "Ombre": F1, "Normale": F3, "Lumiere": F3}, nom="Sol")
    # Les lampadaires sont calculés ici, pas par Unreal : une tache, une pièce de goudron (ue/usure.py) doivent y rester sombres
    calque = noeud(m, unreal.MaterialExpressionDBufferTexture, -400, 600)
    k2 = hlsl(m, CALQUES, {"L": (k, "Lumiere"), "Calque": (calque, "RGBA"), "Lampes": e["Lampes"], "Ville": e["Ville"], "Provenance": e["Provenance"]}, x=-100, y=600, nom="Calques la nuit")
    sortir(k2, "", MP.MP_EMISSIVE_COLOR)
    sortir(k, "return", MP.MP_BASE_COLOR)
    for s, p in (("Rugosite", MP.MP_ROUGHNESS), ("Reflet", MP.MP_SPECULAR), ("Normale", MP.MP_NORMAL), ("Ombre", MP.MP_AMBIENT_OCCLUSION)):
        sortir(k, s, p)
    return terminer(m)


TOIT = """
struct Bruit
{
    float h(float2 p) { p = frac(p * float2(0.1031, 0.1030)); p += dot(p, p.yx + 33.33); return frac((p.x + p.y) * p.x); }
    float n(float2 p) { float2 i = floor(p), f = p - i; f = f * f * (3.0 - 2.0 * f);
        return lerp(lerp(h(i), h(i + float2(1, 0)), f.x), lerp(h(i + float2(0, 1)), h(i + 1.0), f.x), f.y); }
    // Un trait large de l, tous les p, vu à travers un pixel large de w : sa part du pixel. Sous le pixel il pâlit au lieu de scintiller.
    float trait(float x, float p, float l, float w) { return clamp((0.5 * (l + w) - abs(frac(x / p + 0.5) - 0.5) * p) / w, 0.0, min(1.0, l / w)); }
    // Hauteur d'une tôle, en cm : ondulée, nervurée, ou emboutie en tuiles (x en travers de la pente, y le long)
    float onde(float x, float p, float h) { return 0.5 * h * sin(6.2831853 * x / p); }
    float nervure(float x, float p, float h, float haut, float pied) { return h * saturate((pied - abs(frac(x / p) - 0.5) * p) / (pied - haut)); }
    float marche(float y, float p, float h) { float f = frac(y / p); return h * min(f / 0.93, (1.0 - f) / 0.07); }
};
Bruit B;
// Un pan de moins de 3 % est une terrasse ; au-delà, c'est de la tôle. Les ondes suivent la pente mesurée, comptées depuis le bas du pan : les UV viennent de 33_batiments.py et de 87_volumes.py.
float Tan = length(NM.xy) / max(NM.z, 0.01), Pente = saturate((Tan - 0.029) / 0.002);
float Loin = saturate((Distance - 3000.0) / 17000.0);
Teinte = round(Teinte * 255.0) / 255.0;                         // interpolée, elle tremble un peu, et le tirage au sort en faisait du sable
int Sorte = int(Piece * 3.0 + 0.5);                             // 0 couverture, 1 tôle pliée, 2 plaque translucide, 3 soudure d'étanchéité (98_toits.py)
float U = Uv.x * 100.0, V = Uv.y * 100.0;
float2 Px = max(float2(fwidth(U), fwidth(V)), 0.02);            // cm par pixel
float4 K = frac(Teinte * float4(97.31, 61.73, 211.9, 331.7) + float4(0.13, 0.71, 0.37, 0.05));       // tirés au sort par bâtiment
float Clarte = dot(Couleur, float3(0.3, 0.6, 0.1));
float Age = saturate((K.w - 0.30) / 0.70) * (1.0 - 0.75 * smoothstep(0.24, 0.36, Clarte));           // un toit que le satellite voit blanc n'est pas rouillé
float3 C = Couleur;
float2 Relief = 0.0;
float Terni = 0.0, Oxyde = 0.0;
float Cordon = Sorte == 3 ? 1.0 - smoothstep(3.0, 6.0, sqrt(Px.x * Px.y)) : 0.0;                     // sept centimètres de large : à un pixel, il se fond dans la terrasse au lieu de se pointiller
[branch] if (Pente > 0.0 && Sorte != 3)
{
    int Genre = Sorte == 1 ? 3 : K.x < 0.40 ? 0 : K.x < 0.86 ? 1 : 2;
    float Pas = Genre == 0 ? 7.6 : Genre == 1 ? (K.z < 0.6 ? 25.0 : 33.3) : 18.3;
    float Large = Genre == 0 ? 76.0 : Genre == 1 ? 4.0 * Pas : 109.8, Long = lerp(270.0, 590.0, K.y);
    float Cote = NM.x + 1.7 * NM.y > 0.0123 ? 0.0 : 17.0;      // les deux versants ne portent pas les mêmes tôles
    float2 Tole = float2(floor(U / Large), floor(V / Long));
    float H1 = B.h(Tole + float2(Teinte * 255.0, Cote)), H2 = frac(H1 * 37.7), Fin = saturate(1.4 - Px.x / 45.0);
    // Le relief d'une tôle est la pente de sa hauteur, moyennée sur le pixel. Au-delà d'un tiers d'onde par pixel, le lissage d'image le hache en tirets (mesuré à l'écran) : il est déjà effacé
    float2 Voit = 1.0 - smoothstep(0.24, 0.36, float2(Px.x / min(Pas, 20.0), Px.y / 35.0)), W = max(Px, float2(0.25, 1.2)), D = 0.5 * W;
    if (Genre == 0) { Relief.x = (B.onde(U + D.x, 7.6, 1.7) - B.onde(U - D.x, 7.6, 1.7)) / W.x; }
    else if (Genre == 1) { Relief.x = (B.nervure(U + D.x, Pas, 2.9, 1.3, 3.2) - B.nervure(U - D.x, Pas, 2.9, 1.3, 3.2)) / W.x; }
    else if (Genre == 2)
    {
        Relief.x = (B.onde(U + D.x, 18.3, 2.3) - B.onde(U - D.x, 18.3, 2.3)) / W.x;
        float Vt = V + 1.7 * sin(6.2831853 * U / 18.3);         // le bord d'un rang suit le galbe des tuiles ; la crasse et l'ombre s'y tiennent
        Relief.y = (B.marche(Vt + D.y, 35.0, -0.9) - B.marche(Vt - D.y, 35.0, -0.9)) / W.y * Voit.y;
        C *= 1.0 - 0.34 * B.trait(Vt + 1.2, 35.0, 2.6, Px.y) * Voit.y;
    }
    Relief.x *= Voit.x;
    Terni = (Genre == 1 ? 0.10 : 0.16) * (1.0 - Voit.x) * (Genre < 3 ? 1.0 : 0.0);         // de loin, les ondes effacées élargissent encore le reflet du soleil
    // Coulures et peinture passée : étroites, longues, dans le sens de la pente
    float2 Lp = float2(U + 31.0 * Cote, V);
    float Coule = smoothstep(0.52, 0.80, B.n(Lp / float2(19.0, 330.0)) * 0.55 + B.n(Lp / float2(7.0, 140.0)) * 0.45 + 0.12 * (B.n(P.xy / 900.0) - 0.5));
    C *= lerp(1.0, (Genre == 3 ? 1.0 : 0.95 + 0.10 * H1), Fin);
    C *= lerp(1.0 + 0.04 * (1.0 - Loin), float3(0.80, 0.755, 0.70), Coule * (0.22 + 0.55 * Age));
    C *= lerp(1.0, TerreD.g * 2.0, 0.40 * (1.0 - Loin));
    [branch] if (Genre == 3)
    {
        // Faîtière, rive, noue : longueurs de deux mètres emboîtées, un pli marqué, plus clair d'être moins incliné
        C *= 1.05 - 0.45 * B.trait(U, 200.0, 0.8, Px.x) + 0.06 * (B.h(float2(floor(U / 200.0), Teinte * 255.0)) - 0.5);
        Oxyde = Age * smoothstep(0.55, 0.80, B.n(float2(U / 26.0, V / 9.0 + Teinte * 90.0)) * 0.7 + TerreD.r * 0.3) * 0.8;
        Oxyde = max(Oxyde, Age * 0.7 * B.trait(U, 200.0, 9.0, Px.x) * B.n(float2(U, V) / 3.0));
    }
    else
    {
        // Recouvrements : le trait d'ombre sous la tôle du dessus, et un bord sur deux qui s'oxyde
        float Joint = Genre == 2 ? 0.0 : B.trait(U, Large, 0.9, Px.x), Bout = Genre == 2 ? 0.0 : B.trait(V, Long, 1.4, Px.y);
        C *= 1.0 - 0.38 * Joint - 0.45 * Bout;
        float Rogne = B.n(float2(U / 6.0, V / 11.0)) * 0.6 + B.n(float2(U, V) / 2.3) * 0.4;
        float Sous = frac(V / Long) * Long, SousJ = abs(frac(U / Large + 0.5) - 0.5) * Large;
        Oxyde = Age * step(0.35, H2) * smoothstep(0.45, 0.75, Rogne + 0.35 * exp(-Sous / 14.0) + 0.30 * exp(-SousJ / 3.0) - 0.12) * (exp(-Sous / 22.0) + 0.8 * exp(-SousJ / 5.0));
        // Vis : sur chaque panne, une onde sur deux. Rondelle claire, puis une larme de rouille.
        float Panne = lerp(82.0, 125.0, K.z), Vis = Genre == 0 ? 15.2 : Pas, Vp = V + 0.5 * Panne;
        C *= 1.0 - 0.07 * B.trait(Vp, Panne, 7.0, Px.y);       // la panne se devine : la tôle y est tirée
        [branch] if (Px.x < 6.0 && Genre != 2)
        {
            float Vu = U + (Genre == 0 ? 5.7 : 0.5 * Pas), Ligne = frac(Vp / Panne + 0.5) * Panne - 0.5 * Panne;       // cm au-dessus de la vis
            float Point = B.trait(Vu, Vis, 1.5, Px.x) * saturate((0.75 + 0.5 * Px.y - abs(Ligne)) / Px.y);
            float Larme = B.trait(Vu, Vis, 1.6, max(Px.x, 0.8)) * step(Ligne, 0.0) * exp(Ligne / lerp(4.0, 22.0, B.h(float2(floor(Vu / Vis + 0.5), floor(Vp / Panne + 0.5)) + Teinte * 99.0)));
            C = lerp(C, 0.30, 0.55 * Point);
            Oxyde = max(Oxyde, (0.15 + 0.85 * Age) * 0.75 * Larme);
        }
        // Vieux toits : quelques tôles rouillées par plages, sauf si le satellite voit le toit clair ; d'autres remplacées par des neuves
        float Mange = step(H1, 0.13 * smoothstep(0.60, 0.95, Age) * (1.0 - smoothstep(0.13, 0.24, Clarte))) * Fin;
        Oxyde = max(Oxyde, Mange * 0.85 * smoothstep(0.30, 0.62, B.n(float2(U / 24.0, V / 95.0) + H2 * 40.0) * 0.6 + Rogne * 0.4 + 0.10));
        float Neuve = step(0.945, H1) * step(0.25, Age) * Fin;
        C = lerp(C, max(C, 0.10) * float3(1.24, 1.26, 1.28), Neuve * 0.8);
        if (Sorte == 2)                                         // plaque translucide, jaunie ou encrassée une par une
        {
            C = lerp(float3(0.185, 0.185, 0.178), float3(0.40, 0.345, 0.25), smoothstep(0.35, 0.65, B.h(float2(Tole.x, 7.0) + float2(Teinte * 255.0, Cote)))) * lerp(1.0, TerreD.g * 2.0, 0.6) * (1.0 - 0.25 * Coule);
            Oxyde = 0.0;
        }
    }
    float3 Rouille = lerp(float3(0.118, 0.056, 0.036), float3(0.172, 0.092, 0.056), B.n(float2(U / 13.0, V / 45.0) + 5.0)) * (0.75 + 0.5 * TerreD.r);
    C = lerp(C, Rouille, saturate(Oxyde));
}
else
{
    // Terrasse : étanchéité ou gravillon, poussière, et l'auréole des flaques qui sèchent toujours au même endroit
    C *= lerp(1.0, TerreD.g * 2.0, 0.45 * (1.0 - Loin));
    float Crasse = smoothstep(0.42, 0.66, B.n(P.xy / 900.0) * 0.45 + B.n(P.xy / 260.0) * 0.30 + TerreD.g * 0.25);
    C *= lerp(1.03, float3(0.89, 0.88, 0.86), Crasse * (0.45 + 0.55 * K.w));
    float Creux = B.n(P.xy / 430.0 + K.xy * 50.0) * 0.62 + B.n(P.xy / 150.0) * 0.30 + TerreD.r * 0.08, Pe = max(0.004 * max(Px.x, Px.y), 0.002);
    float Flaque = smoothstep(0.60, 0.63, Creux), Bords = 0.0;
    for (int f = 0; f < 3; f++) { float d = (Creux - 0.61 - 0.035 * f) / (0.006 + Pe); Bords += exp(-d * d) * (0.8 - 0.22 * f) * 0.006 / (0.006 + Pe); }
    C *= 1.0 - 0.10 * Flaque * (0.4 + 0.6 * K.z) - 0.30 * Bords * (0.4 + 0.6 * K.w);
    C = lerp(C, C * float3(0.72, 0.80, 0.62), 0.6 * smoothstep(0.66, 0.80, Creux) * step(0.55, K.w));                // un voile vert au fond
    if (K.y < 0.28) { C *= lerp(1.0, 0.72 + 0.56 * B.h(floor(P.xy / 2.6)), saturate(1.5 - Px.x / 1.6)); }                // gravillon
    if (Sorte == 3) { C *= lerp(1.0, lerp(0.80, 0.92, B.n(float2(U / 40.0, V / 3.0))), Cordon); }
}
Rugosite = lerp(lerp(0.88, 0.72, Cordon), lerp(0.42, 0.62, TerreD.r) + Terni + 0.30 * saturate(Oxyde), Pente);
if (Sorte == 2) { Rugosite = 0.35 + Terni; }
Reflet = lerp(0.3, lerp(0.55, 0.25, saturate(Oxyde)), Pente);
float3 Vers = normalize(float3(NM.y, -NM.x, 0.0) + float3(1e-6, 0.0, 0.0)), Monte = normalize(float3(-NM.xy * NM.z, dot(NM.xy, NM.xy)) + float3(0.0, 0.0, 1e-6));
Normale = normalize(NM - (Vers * Relief.x + Monte * Relief.y) * (1.0 - Provenance));
return lerp(C, Origine, Provenance);
"""


def matiere_toit(mpc, g, toits):
    m = refaire_matiere("M_Toit")
    m.set_editor_property("tangent_space_normal", False)
    c = communs(m, mpc)
    uv = uv_carte(m, c)
    e = {k: c[k] for k in ("P", "Provenance", "NM", "Teinte")} | {"Code": c["Sommet"], "Piece": (noeud(m, unreal.MaterialExpressionVertexColor, -2200, 900), "B"),
                                                                "Uv": (noeud(m, unreal.MaterialExpressionTextureCoordinate, -2200, 1050), "")}
    e["Couleur"] = (lire_texture(m, "Photo", (uv, ""), toits, y=0), "RGB")
    e["TerreD"] = (lire_texture(m, "Usure", (uv_grain(m, c, 410, 600), ""), g["Enduit"][0], "detail", y=600, parametre=False), "RGBA")
    e["Distance"] = (noeud(m, unreal.MaterialExpressionPixelDepth, -1200, 900), "")
    k = hlsl(m, palette(PAL_BATI, 60) + TOIT, e, {"Rugosite": F1, "Reflet": F1, "Normale": F3}, nom="Toit")
    sortir(k, "return", MP.MP_BASE_COLOR)
    for s, p in (("Rugosite", MP.MP_ROUGHNESS), ("Reflet", MP.MP_SPECULAR), ("Normale", MP.MP_NORMAL)):
        sortir(k, s, p)
    return terminer(m)


def faire():
    mpc = unreal.load_asset(f"{DOSSIER}/MPC_Tahiti")
    d = f"{DOSSIER}/Sol"
    s = TRAVAIL_UE / "sol"
    couleur_sol, masques, toits = (texture(s / f"{n}.png", d, k) for n, k in (("T_Sol_Couleur", "couleur"), ("T_Sol_Masques", "masques"), ("T_Toits", "couleur")))
    comp = unreal.TextureCompressionSettings
    couleur_sol = compresser(couleur_sol, comp.TC_BC7)          # le format courant fausse de 9 % la teinte des verts sombres
    # Le masque partage deux couleurs par carré de 2 m entre distance, herbe et marquage : le bord du goudron y sautait de 30 cm. Il a son image, non compressée.
    cote, zones = compresser(texture(s / "T_Sol_Bord.png", d, "detail"), comp.TC_GRAYSCALE), texture(s / "T_Sol_Zones.png", d, "detail")
    voies, trafic = compresser(texture(s / "T_Sol_Voies.png", d, "detail"), comp.TC_GRAYSCALE), texture(s / "T_Sol_Trafic.png", d, "detail")
    trottoirs = texture(s / "T_Sol_Trottoirs.png", d, "detail")
    vagues = texture(TRAVAIL_UE / "mer" / "T_Vagues_Vent.png", f"{DOSSIER}/Mer", "detail")
    canopee = texture(s / "T_Canopee_D.png", d, "detail"), texture(s / "T_Canopee_N.png", d, "normale")
    horizon = texture(s / "T_Horizon_Couleur.png", d)
    couronne = texture(s / "T_Couronne.png", d)
    g = grains()
    sol = matiere_sol(mpc, g, couleur_sol, masques, cote, zones, vagues, canopee, couronne, voies, trafic, trottoirs)
    toit = matiere_toit(mpc, g, toits)
    instance("MI_Sol_Pilote", sol, {"Photo": couleur_sol, "Masques": masques}, cadre(PILOTE), {"Ville": 1.0, "Versant": 0.0})
    instance("MI_Sol_Horizon", sol, {"Photo": horizon, "Masques": masques}, cadre(LARGE), {"Ville": 0.0, "Versant": 1.0})
    instance("MI_Toit", toit, {"Photo": toits}, cadre(PILOTE))
