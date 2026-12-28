"""Étape « bati » : tuiles de bâtiments et matière des façades.

Les volumes et la couleur des toits sont mesurés. Les façades sont de l'habillage : étages, fenêtres, balcons et peintures sont déduits
de la hauteur, de la surface et du zonage (33_batiments.py), puis tirés au sort. Les immeubles vus sur des photos libres ont une fiche
(45_facades.py), comme les cuves et les réservoirs, dont la tôle ou le béton sont déduits. Toutes disparaissent dans la vue Provenance.
Derrière les vitres, une pièce calculée sans géométrie ; sur les murs, un âge tiré au sort par bâtiment : images de 93_bati_images.py.
"""
import json
from pathlib import Path

import unreal
from commun import PRODUITS

from .base import DOSSIER, F1, F3, MP, TRAVAIL_UE, collection, dire, eal, enregistrer, hlsl, importer, lampes, lire_texture, noeud, refaire_matiere, sortir, terminer, texture
from .sol import PAL_BATI, communs, grains, palette, uv_grain

FACADE = """
#define BANDE(x, a, b, w) (saturate(((x) - (a)) / (w) + 0.5) - saturate(((x) - (b)) / (w) + 0.5))
// En nombres entiers : 87_volumes.py refait exactement le même tirage pour poser appuis et balcons au bon endroit
#define MELANGE(v) (uint(int(floor((v).x * 16.0 + 0.5))) * 374761393u + uint(int(floor((v).y * 16.0 + 0.5))) * 668265263u + uint(Teinte * 255.0 + 0.5) * 2246822519u)
#define HASARD(v) (float(((MELANGE(v) ^ (MELANGE(v) >> 13)) * 1274126177u) >> 16) / 65536.0)

// Repère du mur : le long, vers le haut, vers l'intérieur. Tout est en mètres.
float3 Long = float3(NM.y, -NM.x, 0.0);
float3 Vue = normalize(P - Cam);
float3 D = float3(dot(Vue, Long), Vue.z, max(-dot(Vue, NM), 0.03));
float Metres = Distance / 100.0;
float2 Px = Metres * 0.0010 / float2(max(D.z, 0.12), max(length(D.xz), 0.12));       // taille d'un pixel sur le mur
float L = Uv1.x, Rive = Uv1.y;
float2 W = Uv0;
float Pied = lerp(Uv2.x, Uv2.y, saturate(W.x / max(L, 0.01)));                          // le terrain devant le mur, lu à ses deux bouts
float Etages = max(round(Sommet.b * 255.0), 1.0);
int Marque = int(Type * 255.0 + 0.5);
int Genre = Marque / 60;                                                             // 0 maison, 1 immeuble, 2 atelier, 3 abri
int Reste = Marque - Genre * 60;                                                     // 1 mur à fiche, 2 mur à balcons (87_volumes.py), 3 les deux
int Fiche = (Reste & 1) != 0 ? int(Teinte * 255.0 + 0.5) : 0;                        // mur à fiche : la teinte n'est plus tirée au sort, c'est le numéro
float R1 = frac(Teinte * 157.7), R2 = frac(Teinte * 97.3 + 0.31), R3 = frac(Teinte * 61.1 + 0.67);

// Peinture : surtout des blancs et des crèmes, quelques couleurs
const float3 Murs[8] = {float3(.62, .59, .53), float3(.58, .52, .41), float3(.66, .65, .62), float3(.50, .46, .39), float3(.55, .47, .29),
                        float3(.50, .35, .27), float3(.40, .46, .37), float3(.39, .45, .48)};
const float3 ECLATS[3] = {float3(1.0, 0.74, 0.46), float3(1.0, 0.90, 0.76), float3(0.84, 0.93, 1.0)};             // lumières de boutique, comme dans 96_nuit.py
const float3 Toles[4] = {float3(.52, .53, .52), float3(.30, .33, .34), float3(.17, .28, .22), float3(.18, .26, .37)};
float3 Peinture = Genre == 2 ? Toles[int(R1 * 3.99)] : Murs[int(pow(R1, 1.5) * 7.99)];
float3 Second = Peinture * 0.85;
int Bas = 0;                                                                     // rez-de-chaussée d'un immeuble : 0 au hasard, 1 vitrines, 2 rideaux, 3 comme les étages, 4 ouvert
int Style = 0;                                                                   // 1 fenêtres, 2 loggias à muret, 3 à barreaux, 4 bandeaux vitrés, 5 mur de verre, 6 aveugle, 7 bardage, 8 cuve
if (Fiche > 0)
{
    // Lue sur une photo, la couleur porte déjà la saturation de l'appareil : une part en est retirée, le rendu la remet
    Peinture = FICHES[Fiche].rgb; Peinture = lerp(dot(Peinture, float3(0.3, 0.6, 0.1)).xxx, Peinture, 0.72) * 0.92;
    Second = SECONDS[Fiche]; Second = lerp(dot(Second, float3(0.3, 0.6, 0.1)).xxx, Second, 0.72) * 0.92; Style = int(FICHES[Fiche].a + 0.01); Bas = int(frac(FICHES[Fiche].a + 0.01) * 8.0);
    R2 = Style == 1 ? 0.2 : Style == 4 ? 0.95 : 0.55; R3 = Style == 2 ? 0.2 : 0.8;
}
// Découpage en étages et en travées
float Hf = max(Rive, 0.1) / Etages, Sol = W.y - Pied;
float Pas = Genre == 2 ? 6.5 : Genre == 1 ? lerp(2.9, 4.2, R2) : lerp(2.8, 3.8, R2);
float Nb = max(1.0, floor(L / Pas + 0.5));
float Wb = L / Nb;
float2 Id = float2(floor(W.x / Wb), floor(W.y / Hf));
float2 Q = W - Id * float2(Wb, Hf);
// Terrain en pente : le rez-de-chaussée est le premier niveau hors de terre, travée par travée ; une porte ne s'ouvre que si le sol est là
float PiedT = lerp(Uv2.x, Uv2.y, saturate((Id.x + 0.5) * Wb / max(L, 0.01)));
float Niveau = ceil((PiedT - 0.6) / Hf), Ecart = PiedT - Niveau * Hf;
bool Rdc = Id.y == Niveau, Seuil = Rdc && Ecart > -0.3;
bool Plein = L > 2.5 && Hf > 2.1 && Id.y >= Niveau && Id.y < Etages && Id.x >= 0.0 && Id.x < Nb;
float Vide = Niveau * Hf - PiedT;                                                    // plancher au-dessus du sol : le mur y descend jusqu'à terre
Ecart = max(Ecart, 0.0);
float H1 = HASARD(Id + 0.5), H2 = HASARD(Id * 1.7 + 3.1), HB = HASARD(float2(floor(W.x / Wb), 7.0));

// Parement : la moitié des murs vus en ville ne sont pas un enduit lisse. 1 clins, 2 panneaux à couvre-joints, 3 parpaings peints, 4 planches, 5 joints creux.
// Soubassement : une bande peinte ou carrelée qui suit le sol. Une fiche dit ce qu'on a vu ; sinon, tiré au sort par bâtiment.
int Parement = 0;
float Cp = frac(Teinte * 263.9 + 0.11), Cs = frac(Teinte * 347.3 + 0.53), Ct = frac(Teinte * 449.1 + 0.23), Hs = 0.0;
float3 Ton = Peinture * 0.52, Base = Peinture;
bool Enduite = Genre != 2 && Style != 5 && Style != 7 && Style != 8, Carrele = false, Cave = false;
if (Enduite)
{
    const float3 TONS[6] = {float3(.17, .17, .165), float3(.30, .295, .28), float3(.155, .095, .065), float3(.24, .085, .055), float3(.085, .15, .11), float3(.15, .17, .18)};
    Parement = Genre == 1 ? (Cp < 0.35 ? 5 : 0) : Genre == 0 ? (Cp < 0.20 ? 1 : Cp < 0.33 ? 2 : Cp < 0.42 ? 3 : 0) : Cp < 0.25 ? 1 : Cp < 0.55 ? 3 : Cp < 0.75 ? 4 : 0;
    Hs = Cs < 0.62 ? 0.0 : Cs < 0.84 ? 0.20 + 0.35 * frac(Cs * 23.0) : Cs < 0.94 ? 0.86 : 0.60; Carrele = Cs >= 0.94;
    if (Ct > 0.40) { Ton = TONS[int((Ct - 0.40) / 0.6001 * 6.0)]; }
    if (SOCLES[Fiche].a >= 0.0)
    {
        int Vus = int(SOCLES[Fiche].a + 0.5);
        Parement = Vus % 8; Hs = (Vus / 16) * 0.05; Carrele = ((Vus / 8) & 1) != 0; Ton = SOCLES[Fiche].rgb * 0.92;
    }
    Cave = Vide > 0.30 && W.y < Niveau * Hf;                                          // sous le plancher : parpaings bruts ou badigeonnés
    if (Cave) { Parement = 3; Base = Vide < 0.9 && Ct > 0.45 ? float3(0.34, 0.335, 0.315) : Peinture * 0.92; }             // tout un étage de parpaings : de la couleur du mur
}
float Net45 = saturate(4.5 - Metres / 10.0);                                          // le détail de près : plein à 35 m, sauté au-delà de 45
float Socle = Hs > 0.0 ? BANDE(Sol, -99.0, Hs, Px.y) : 0.0;
Base = lerp(Base, Ton, Socle);
float Grain = lerp(1.0, Enduit.g * 2.0, 0.22 * saturate(1.0 - Metres / 120.0));
// Vieillissement : un bâtiment sur trois est propre, un sur dix très abîmé ; le même mur n'est jamais sale partout.
// Sale : coulures, moisissures, fissures, plages de peinture, à 4 m par image. Vaste : la même image à 19 m, pour que rien ne se répète.
float Age = AGES[Fiche] >= 0.0 ? AGES[Fiche] : saturate(0.04 + 1.05 * pow(frac(Teinte * 311.7 + 0.17), 2.2));
float Coulure = 0.96 + (0.10 + 0.22 * Age) * (0.5 - Sale.r) + 0.10 * (Vaste.g - 0.5);
#define FILETS(part, doux) smoothstep(1.0 - (part) - (doux), 1.0 - (part) + (doux), Sale.r)
const float3 Suie = float3(0.30, 0.295, 0.265), Boue = float3(0.27, 0.215, 0.155);
// Sous les tropiques, l'eau du toit noircit le haut des murs, puis file sous chaque nez de dalle
float Haute = saturate(1.0 - (Rive - W.y) / ((0.35 + 3.6 * Age) * (0.35 + 1.3 * Vaste.g)));
float Dalle = Genre == 1 ? saturate(1.0 - (ceil(W.y / Hf) * Hf - 0.09 - W.y) / ((0.15 + 1.1 * Age) * (0.3 + 1.4 * Vaste.a))) : 0.0;
float Trainee = saturate(FILETS(Haute * (0.10 + 0.72 * Age), 0.24) * (0.30 + 0.70 * Haute) + 0.6 * FILETS(Dalle * (0.05 + 0.60 * Age), 0.22) * Dalle) * (Genre == 2 ? 0.35 : 0.85) * (0.50 + 0.50 * smoothstep(0.15, 0.80, Vaste.g));
// Moisissures : plus au sud, qui ne sèche pas, au pied et sous le toit
float Part = Age * (0.04 + 0.16 * saturate(0.5 + NM.y) + 0.30 * Haute + 0.30 * saturate(1.0 - Sol / 1.1)) * (Genre == 2 ? 0.3 : 1.0);
float Seuil0 = 1.0 - sqrt(Part * 0.45), Moisi = smoothstep(Seuil0 - 0.11, Seuil0 + 0.20, 0.65 * Sale.g + 0.35 * Vaste.g);
// Éclaboussures : la terre rejaillit sur 10 à 60 cm, en projections de plus en plus clairsemées ; tout en bas, le mur boit l'eau du sol
float Splash = 0.0, Humide = 0.0;
[branch] if (Sol < 1.2)
{
    float4 Fin4 = Texture2DSampleLevel(Taches, InterieursSampler, W / float2(0.61, 0.43) + Teinte * 9.0, clamp(log2(max(Px.x, Px.y) * 3900.0), 0.0, 9.0));
    float Jet = 0.70 * Fin4.g + 0.30 * Sale.g, Monte = Sol / (0.10 + 0.22 * Vaste.a + 0.42 * Age * Sale.a);
    Splash = smoothstep(0.0, 0.22, Jet - 0.30 - 0.55 * Monte) * (0.25 + 0.45 * Age) * (0.75 + 0.5 * Fin4.r);
    Humide = smoothstep(0.0, 0.14, Fin4.a - 0.20 - Sol / (0.06 + 0.10 * Vaste.a + 0.14 * Age)) * (0.30 + 0.45 * Age);
}
float Passe = smoothstep(0.35, 0.95, Vaste.a) * (0.08 + 0.42 * Age);
float3 C = lerp(Base, dot(Base, float3(0.3, 0.6, 0.1)) * float3(1.13, 1.12, 1.08), Passe);
// Reprises de peinture : des rectangles au rouleau, à portée de bras, jamais tout à fait du bon ton
float Reprise = 0.0;
[branch] if (Genre < 2 && Sol < 2.9 && Metres < 90.0)
{
    float2 Carre = float2(floor(W.x / 3.7), floor(Sol / 1.45)), Dans = float2(frac(W.x / 3.7) * 3.7, frac(Sol / 1.45) * 1.45);
    float Ra = HASARD(Carre * 1.3 + 41.0), Rb = HASARD(Carre * 1.7 + 53.0);
    Reprise = step(Ra, 0.05 + 0.22 * Age) * saturate(9.0 - Metres / 10.0) * BANDE(Dans.x + 0.05 * Sale.a, 0.25, 1.7 + 1.7 * Rb, 0.02 + Px.x) * BANDE(Dans.y + 0.05 * Sale.g, 0.10, 0.75 + 0.6 * frac(Rb * 7.0), 0.02 + Px.y);
    C = lerp(C, Base * lerp(0.88, 1.13, frac(Rb * 31.0)) + 0.02 * frac(Rb * 57.0), Reprise);
}
// Peinture qui s'écaille sur les plus vieux : l'enduit gris reparaît
[branch] if (Age > 0.5 && Genre != 2)
{
    float Ecaille = saturate((Age - 0.50) * 2.2) * 0.20 * (0.25 + Haute + 0.8 * saturate(1.0 - Sol / 1.3));
    C = lerp(C, float3(0.40, 0.385, 0.345) * (0.8 + 0.4 * Sale.g), 0.9 * smoothstep(Ecaille + 0.012, Ecaille - 0.012, 0.75 * Sale.a + 0.25 * Vaste.a) * step(0.004, Ecaille));
}
C *= Grain * Coulure * lerp(1.0, Suie, Trainee * (1.0 - 0.6 * Reprise)) * lerp(1.0, float3(0.36, 0.375, 0.32), Moisi * 0.72 * (1.0 - 0.7 * Reprise));
C = lerp(C, Boue * Grain, saturate(Splash));
C *= lerp(1.0, float3(0.30, 0.31, 0.27), Humide) * (1.0 - 0.50 * exp(-max(Sol, 0.0) / 0.03) * saturate(1.0 - Px.y / 0.10));
C *= 1.0 - 0.60 * saturate(Sale.b * 1.6) * saturate(1.0 - Metres / 35.0) * step(0.22, Age) * saturate(Vaste.g * 3.0 - 1.2) * (Genre == 2 ? 0.0 : 1.0);
float Brille = 0.0;                                                                 // carrelage
float3 N = float3(0.0, 0.0, -1.0) + float3(NEnduit.xy * (Parement == 0 && Genre != 2 && frac(Teinte * 521.3) < 0.45 ? 0.55 : 0.12) * saturate(1.0 - Metres / 60.0), 0.0);
[branch] if (Parement > 0 && Parement < 5)
{
    // Une image par parement, raccordée (93c_facades.py) : R la teinte, 0,8 pour 1, VB la pente. Au loin, elle vaut partout 0,95.
    float Cote = Parement == 1 ? 3.40 : Parement == 2 ? 2.44 : Parement == 3 ? 1.60 : 2.24;
    float2 Up = clamp(frac(float2(W.x + 2.44 * floor(R1 * 40.0) * 0.5, -W.y) / Cote), Px / Cote * 0.5, 1.0 - Px / Cote * 0.5);
    float3 Pa = Metres < 130.0 ? Texture2DSampleGrad(Parements, InterieursSampler, (float2((Parement - 1) & 1, (Parement - 1) >> 1) + Up) * 0.5, float2(Px.x / Cote * 0.5, 0.0), float2(0.0, Px.y / Cote * 0.5)).rgb : float3(0.76, 0.502, 0.502);
    // Clins : une planche d'angle de 9 cm ferme chaque bout
    float Bout = min(W.x, L - W.x), Angle = Parement == 1 ? BANDE(Bout, -9.0, 0.09, Px.x) : 0.0;
    C *= lerp(Pa.r * 1.25, 1.05 - 0.4 * BANDE(Bout, 0.086, 0.094, Px.x) * Net45, Angle);
    N.xy += (Pa.gb - 0.502) * 2.0 * (1.0 - Angle);
}
[branch] if (Enduite && Net45 > 0.0)
{
    if (Parement == 5 && Sol > Hs)
    {
        // Joints creux entre les panneaux de façade : à chaque travée, à chaque plancher
        float Xj = (frac(W.x / Wb + 0.5) - 0.5) * Wb, Yj = W.y - round(W.y / Hf) * Hf + 0.09, Loin = step(1.0, W.x) * step(1.0, L - W.x);
        C *= 1.0 - 0.60 * Net45 * max(BANDE(abs(Xj), -1.0, 0.009, Px.x) * Loin, BANDE(abs(Yj), -1.0, 0.010, Px.y));
        N.xy -= 0.6 * Net45 * float2(sign(Xj) * BANDE(abs(Xj), 0.006, 0.014, Px.x) * Loin, sign(Yj) * BANDE(abs(Yj), 0.007, 0.015, Px.y));
    }
    // Sous le plancher, une grille d'aération une travée sur deux
    if (Cave && Vide > 0.85 && L > 2.5)
    {
        float2 Gr = float2(Q.x - Wb * 0.5, W.y - Niveau * Hf + 0.42);
        C = lerp(C, float3(0.035, 0.035, 0.032) + 0.20 * BANDE(frac(Gr.y / 0.04), 0.0, 0.40, Px.y / 0.04) * saturate(1.0 - Px.y / 0.03), Net45 * step(fmod(Id.x, 2.0), 0.5) * BANDE(abs(Gr.x), -1.0, 0.20, Px.x) * BANDE(abs(Gr.y), -1.0, 0.10, Px.y));
    }
    if (Hs > 0.0 && Sol < Hs + 0.05)
    {
        // Le soubassement déborde de 15 mm : son arête prend le jour, un filet de poussière s'y pose
        float Arete = BANDE(Sol, Hs - 0.018, Hs, Px.y) * Net45;
        N.y += 0.9 * Arete; C *= (1.0 - 0.38 * BANDE(Sol, Hs, Hs + 0.010, Px.y) * Net45) * (1.0 + 0.22 * Arete);
        if (Carrele)
        {
            // Carreaux de 30 cm, joints clairs
            float2 Ck = float2(W.x, Sol) / 0.30 + 0.5, Cx = abs(frac(Ck) - 0.5) * 0.30;
            float Jc = max(BANDE(Cx.x, -1.0, 0.0022, Px.x), BANDE(Cx.y, -1.0, 0.0022, Px.y));
            C *= lerp(1.0, (0.90 + 0.18 * HASARD(floor(Ck) + 0.5)) * (1.0 - 0.35 * Jc), Socle * Net45);
            Brille = Socle * (1.0 - Jc) * (1.0 - Splash) * Net45;
        }
    }
}
float Rug = lerp(0.88, 0.30, Brille), Ref = 0.35;
float3 Lum = 0.0, Plus = 0.0;
float Abri = 1.0;

[branch] if (Style == 8)
{
    // Cuve : viroles de tôle soudées tous les 2,4 m ; de place en place, un peu de rouille coule sous un cordon
    float V = W.y / 2.4, Net = saturate(1.0 - Px.y / 0.5), S = W.x / 0.4;
    float Tirage = HASARD(float2(floor(S), floor(V)));
    float Rouille = smoothstep(0.78, 1.0, Tirage) * sin(frac(S) * 3.1416) * pow(frac(V), lerp(6.0, 1.2, frac(Tirage * 97.0))) * saturate(1.0 - Px.x / 0.3) * 0.45;
    C = Peinture * lerp(1.0, Grain, 0.5) * lerp(0.80, 1.0, saturate(Sol / 0.6)) * (0.95 + 0.05 * HASARD(float2(3.0, floor(V))));
    C = lerp(C, float3(0.27, 0.15, 0.08), Rouille) * (1.0 - 0.20 * Net * BANDE(abs(V - round(V)) * 2.4, -1.0, 0.03, Px.y));
    N = float3(0.0, 0.0, -1.0); Rug = 0.45; Ref = 0.5;
}
else [branch] if (Genre == 2)
{
    // Bardage : nervures verticales tous les 25 cm
    float X = frac(W.x / 0.25);
    float Net = saturate(1.0 - Px.x / 0.08);
    float Creux = BANDE(X, 0.30, 0.70, 0.12);
    N.x += (BANDE(X, 0.22, 0.38, 0.05) - BANDE(X, 0.62, 0.78, 0.05)) * 0.55 * Net;
    C *= lerp(0.93, lerp(1.0, 0.80, Creux), Net);
    // Rouille : elle part des rives et du pied de tôle
    float Rouille = FILETS(0.015 + Age * (0.05 + 0.40 * saturate(Haute * 0.7 + saturate(1.0 - Sol / 0.8))), 0.05);
    C = lerp(C, float3(0.21, 0.105, 0.055) * (0.6 + 0.8 * Sale.g), Rouille * 0.8);
    Rug = 0.5; Ref = 0.5;
}

// Ouverture de la travée : largeur, hauteur, allège, profondeur, nature
float Large = 0.0, Haut = 0.0, Allege = 0.0, Fond = 0.10;
int Nature = 0;                                                                      // 1 fenêtre, 2 porte, 3 loggia, 4 vitrine, 5 rideau de fer
if (Plein)
{
    float Porte = HASARD(float2(L, 19.0)) < 0.55 ? floor(R3 * Nb) : -1.0;             // pas une porte sur chaque mur
    if (Style == 5 || Style == 6 || Style == 8) { Nature = 0; }
    else if (Genre == 0 || (Genre == 1 && R1 * 0.0 + R2 < 0.35))
    {
        Nature = 1; Large = min(Genre == 0 ? lerp(1.1, 1.9, H1) : 1.5, Wb - 0.6); Allege = 0.92; Haut = min(1.25, Hf - Allege - 0.3);
        if (Seuil && Id.x == Porte) { Nature = 2; Large = 0.95; Allege = Ecart + 0.02; Haut = min(2.1, Hf - Allege - 0.2); Fond = 0.14; }
        else if (H2 < 0.18) { Nature = 0; }
    }
    else if (Genre == 1)
    {
        if (R2 < 0.72) { Nature = 3; Large = Wb - 0.36; Allege = 0.0; Haut = Hf - 0.38; Fond = 1.45; }
        else { Nature = 1; Large = Wb - 0.16; Allege = 0.95; Haut = Hf - Allege - 0.55; Fond = 0.16; }
    }
    else if (Genre == 2)
    {
        if (Seuil && HB < 0.42 && Wb > 4.0) { Nature = 5; Large = min(4.2, Wb - 1.0); Allege = Ecart; Haut = min(4.2, Rive - PiedT - 0.7); Fond = 0.12; }
    }
    else if (Seuil && Id.x == Porte && L > 2.5) { Nature = 2; Large = 0.9; Allege = Ecart + 0.02; Haut = min(2.0, Hf - Allege - 0.15); }
    if ((Genre == 1 || Genre == 2) && Seuil && Style != 6 && Bas == 4)
    {
        Nature = 3; Large = Wb - 0.5; Allege = Ecart; Haut = min(3.2, Hf - 0.45) - Allege; Fond = 1.45;
    }
    else if (Genre == 1 && Seuil && (Rive > 5.0 || Bas > 0) && Style != 6 && Bas < 3)
    {
        Nature = Bas == 2 || (Bas == 0 && HB < 0.38) ? 5 : 4; Large = Wb - 0.34; Allege = Ecart + (Nature == 4 ? 0.16 : 0.0); Haut = min(2.75, Hf - 0.35) - Allege; Fond = 0.30;
    }
    if (Large < 0.4 || Haut < 0.4) { Nature = 0; }
}
if (Genre == 1 && Rive > 5.0 && Style != 6)
{
    float Joint = BANDE(abs(W.y - round(W.y / Hf) * Hf), -1.0, 0.09, Px.y);          // nez de dalle
    C = lerp(C, float3(0.50, 0.49, 0.46) * Grain * Coulure, Joint * 0.7 * step(0.5, round(W.y / Hf)));
}

if (Style == 4 && Plein && !Rdc && frac(Id.y * 0.5) > 0.25) { C = lerp(C, Second * Grain * Coulure, BANDE(Q.y, 0.0, 0.95, Px.y)); }
[branch] if (Style == 5 && Plein && !Seuil)
{
    // Mur de verre : trame de 1,5 m sur un demi-étage, vitrage à peine teinté qui renvoie le ciel
    float Tv = L / max(1.0, round(L / 1.5)), Th = Hf * 0.5;
    float M = max(BANDE(abs(frac(W.x / Tv + 0.5) - 0.5) * Tv, -1.0, 0.035, Px.x), BANDE(abs(frac(W.y / Th + 0.5) - 0.5) * Th, -1.0, 0.035, Px.y));
    float2 Case = floor(W / float2(Tv, Th));
    float Store = step(HASARD(Case * float2(1.0, 0.5) + 17.0), 0.28) * BANDE(frac(W.y / Hf), HASARD(Case * float2(1.0, 0.5) + 29.0), 9.0, Px.y / Hf);
    C = lerp(lerp(Second * lerp(0.75, 1.2, HASARD(Case)), float3(0.30, 0.31, 0.31), Store * 0.45), Peinture, M);
    N = float3((HASARD(Case) - 0.5) * 0.012, (HASARD(Case + 3.7) - 0.5) * 0.012, -1.0);                                       // aucune vitre n'est posée tout à fait droit
    Rug = lerp(0.04, 0.4, M); Ref = lerp(1.0, 0.5, M);
    // La nuit, un plateau allumé se lit à son plafond et à ses rampes de tubes, vus à travers la vitre ; un store les cache
    float Hp = HASARD(floor(W / float2(Tv * 4.0, Hf)) + 13.0), Yh = Hf - frac(W.y / Hf) * Hf;
    float Zp = D.y > 0.02 ? Yh * D.z / D.y : 99.0, Fuit = saturate(1.0 - Zp / 9.0);
    float Tubes = BANDE(frac(Zp / 2.3), 0.44, 0.56, 0.02 + Px.y * 2.0) * step(0.18, frac(Zp * D.x / max(D.z, 0.1) / 1.6 + W.x / 1.6)) * saturate(1.0 - Px.y * 4.0);
    float Vu5 = lerp(D.y > 0.02 && Zp < 9.0 ? 0.30 + 0.45 * Fuit + 3.0 * Tubes * Fuit : 0.22 + 0.10 * saturate(1.0 - Yh / Hf), 0.34, Store);
    Lum = Nuit * step(1.0 - Bureaux, Hp) * (1.0 - M) * float3(0.88, 0.95, 1.0) * Vu5 * lerp(0.7, 1.5, frac(Hp * 41.0));
}

[branch] if (Nature > 0)
{
    float X0 = (Wb - Large) * 0.5;
    float2 O = Q - float2(X0, Allege);
    float Trou = BANDE(O.x, 0.0, Large, Px.x) * BANDE(O.y, 0.0, Haut, Px.y);
    // Encadrement et appui
    float Cadre = BANDE(O.x, -0.09, Large + 0.09, Px.x) * BANDE(O.y, -0.09, Haut + 0.09, Px.y) - Trou;
    if (Genre == 0 && Nature == 1) { C = lerp(C, float3(0.62, 0.61, 0.58) * Coulure, saturate(Cadre) * 0.8); }
    // La pluie ruisselle de l'appui et salit le mur dessous, surtout aux deux bouts
    float Sous = saturate(-O.y / 0.05) * saturate(1.0 + O.y / lerp(0.7, 1.6, H2)) * BANDE(O.x, -0.10, Large + 0.10, 0.06 + Px.x);
    if (Nature == 1)
    {
        float Bout = saturate(1.0 - min(O.x, Large - O.x) / 0.35);
        C *= lerp(1.0, Suie, 0.85 * Sous * FILETS(Sous * (0.10 + 0.60 * Age) * (0.6 + 0.6 * Bout), 0.16));
        // Le climatiseur goutte : même tirage que 87_volumes.py, qui le pose 78 cm sous l'appui
        if (Large > 0.9 && HASARD(float2(Id.x + 0.5, Id.y + 60.5)) < (Genre == 0 ? 0.10 : 0.22))
        {
            float Chute = saturate(1.0 - (-0.78 - O.y) / (0.5 + 1.8 * H1)) * step(O.y, -0.78);
            float Ecart2 = abs(O.x - Large * 0.5 - 0.22 + 0.03 * (Sale.a - 0.5));
            C *= lerp(1.0, float3(0.42, 0.36, 0.26), (0.55 + 0.35 * Age) * Chute * saturate(1.0 - Ecart2 / (0.035 + 0.05 * Sale.r + Px.x)));
        }
    }

    // Où le regard touche l'intérieur du retrait
    float3 Inv = 1.0 / float3(abs(D.x) < 1e-3 ? (D.x > 0.0 ? 1e-3 : -1e-3) : D.x, abs(D.y) < 1e-3 ? (D.y > 0.0 ? 1e-3 : -1e-3) : D.y, D.z);
    float2 O2 = clamp(O, 0.002, float2(Large, Haut) - 0.002);
    float Tx = ((D.x > 0.0 ? Large : 0.0) - O2.x) * Inv.x, Ty = ((D.y > 0.0 ? Haut : 0.0) - O2.y) * Inv.y, Tz = Fond * Inv.z;
    float Tt = min(Tz, min(Tx, Ty));
    float3 T = float3(O2, 0.0) + D * Tt;
    // La pièce derrière la vitre : rang dans l'atlas (-1 : pas de vitre), ce qui pend devant, profondeur, part de vitre, jour qui entre, lumière du soir et du jour
    int Salle = -1, Voile = -1;
    float Prof = 3.8, Glace = 0.0, Entree = 1.0, Allure = 0.0;
    float3 Soir = 0.0, Lueur = 0.0;
    float2 V0 = 0.0, V1 = float2(Large, Haut);                                                                                       // rectangle vitré
    float H3 = frac(H1 * 521.7 + H2 * 3.1), H4 = frac(H2 * 613.3 + H1 * 7.7), H5 = frac(H1 * 1187.9 + H2 * 97.7);                  // tirés de H1 et H2 : trois hachages de moins
    float3 Ci = Peinture * 0.9; float3 Ni = float3(0.0, 0.0, -1.0); float RugI = 0.85, RefI = 0.35; float3 LumI = 0.0;
    float2 PxI = Px * (1.0 + Fond * 0.1);
    // Le fond d'une galerie de rez-de-chaussée est une boutique : vitrine ou rideau de fer, derrière un trumeau de 22 cm
    bool Galerie = Nature == 3 && Bas == 4 && Seuil, Loge = Nature == 3 && !Galerie;
    int Paroi = Galerie ? (HB < 0.38 ? 5 : 4) : Nature;
    if (Galerie) { V0 = float2(0.22, 0.0); V1 = float2(Large - 0.22, min(2.75, Haut - 0.12)); }
    float La = V1.x - V0.x, Ha = V1.y - V0.y;                                            // ouverture du fond
    float Nv3 = max(2.0, round((Large - 0.24) / 1.05));                                  // vantaux d'une loggia
    // Un logement s'allume seul ; dans un bureau, par plateaux de quatre travées. L'éclat et la couleur des lampes changent d'une pièce à l'autre.
    bool Plateau = Genre == 1 && (R2 >= 0.72 || Style == 4);
    float Allume = step(1.0 - (Plateau ? Bureaux : Foyers), Plateau ? HASARD(float2(floor(Id.x / 4.0) + 0.5, Id.y + 40.5)) : H2) * Nuit * lerp(0.8, 2.6, frac(H2 * 97.0)), Hc = frac(H1 * 53.0);
    float3 Chaud = Plateau ? float3(0.90, 0.97, 1.0) : Hc < 0.45 ? float3(1.0, 0.64, 0.33) : Hc < 0.68 ? float3(1.0, 0.82, 0.58) : Hc < 0.92 ? float3(0.88, 0.97, 1.0) : float3(0.16, 0.24, 0.50);
    // Le plafonnier d'une loggia, une fois sur deux ; sinon la seule lueur de la pièce
    bool Globe = frac(H2 * 53.0) < 0.5;
    float3 Lampe = T - float3(Large * 0.5, Haut - 0.08, 0.75), Porche = Allume * (Globe ? 1.0 : 0.15) * Chaud * step(0.5, Fond) / (0.40 + dot(Lampe, Lampe));
    float Creuse = T.z;                                                                 // plus on s'enfonce, moins la rue éclaire
    if (Tt < Tz - 1e-4)
    {
        Ni = Tx < Ty ? float3(D.x > 0.0 ? -1.0 : 1.0, 0.0, 0.0) : float3(0.0, D.y > 0.0 ? -1.0 : 1.0, 0.0);
        Ci *= Tx < Ty ? 0.85 : (D.y > 0.0 ? 1.0 : 0.6);
        [branch] if (Nature == 3)
        {
            // Flancs, dalle et plafond d'une loggia ou d'une galerie : plinthe, carreaux de 30 cm, taches, plafonnier
            float2 F = Tx < Ty ? T.zy : T.xz;
            float PxF = max(PxI.x, PxI.y) / max(Tx < Ty ? abs(D.x) : abs(D.y), 0.15) * 0.8;
            float4 Ta = 0.5;
            [branch] if (Net45 > 0.0) { Ta = lerp(0.5, Texture2DSampleLevel(Taches, InterieursSampler, F / 2.3 + H3 * 7.0, clamp(log2(PxF * 890.0), 0.0, 8.0)), Net45); }
            if (Tx < Ty)
            {
                float Bas2 = BANDE(F.y, -1.0, 0.08, PxF);
                Ci = lerp(Ci, float3(0.24, 0.225, 0.20), Bas2 * 0.8) * (1.0 - (0.10 + 0.35 * Age) * smoothstep(0.55, 1.0, Ta.r) - 0.30 * Age * smoothstep(0.6, 1.0, Ta.g) * saturate(1.4 - F.y));
                Ci *= (1.0 - 0.45 * exp(-F.y / 0.14)) * (1.0 - 0.35 * exp(-(Haut - F.y) / 0.16)) * (1.0 - 0.45 * exp(-(Fond - F.x) / 0.16));
            }
            else
            {
                float Bord = min(F.x, Large - F.x);
                if (D.y < 0.0)
                {
                    const float3 SOLS[4] = {float3(.36, .33, .28), float3(.30, .30, .29), float3(.27, .12, .08), float3(.44, .42, .38)};
                    Ci = (Galerie ? float3(0.34, 0.33, 0.31) : SOLS[int(frac(Teinte * 137.9) * 3.99)]) * (1.0 - (0.15 + 0.4 * Age) * smoothstep(0.45, 1.0, Ta.g));
                    [branch] if (Net45 > 0.0)
                    {
                        float2 Ck = F / 0.30 + 0.5, Cx = abs(frac(Ck) - 0.5) * 0.30;
                        Ci *= lerp(1.0, (0.92 + 0.14 * HASARD(floor(Ck) + 0.5)) * (1.0 - 0.38 * max(BANDE(Cx.x, -1.0, 0.003, PxF), BANDE(Cx.y, -1.0, 0.003, PxF))), Net45 * saturate(1.0 - PxF / 0.04));
                    }
                    RugI = 0.45;
                }
                else
                {
                    // Le béton du plafond boit l'eau du balcon d'au-dessus : auréoles et nez noirci
                    Ci = float3(0.60, 0.59, 0.55) * (1.0 - (0.15 + 0.55 * Age) * smoothstep(0.50, 0.95, Ta.g) - 0.35 * Age * exp(-F.y / 0.12));
                    [branch] if (Globe && Metres < 120.0)
                    {
                        float Rg = length(F - float2(Large * 0.5, 0.75)), Dq = BANDE(Rg, -1.0, 0.13, PxF);
                        Ci = lerp(Ci * (1.0 - 0.30 * exp(-max(Rg - 0.13, 0.0) / 0.03) * Net45), float3(0.74, 0.73, 0.70) * (0.80 + 0.20 * BANDE(Rg, -1.0, 0.105, PxF)), Dq);
                        LumI = Allume * Chaud * Dq * 6.0;
                    }
                }
                Ci *= (1.0 - 0.42 * exp(-Bord / 0.15)) * (1.0 - 0.45 * exp(-(Fond - F.y) / 0.18));
            }
        }
        LumI += Porche * Ci;
    }
    else
    {
        float2 B = T.xy;
        [branch] if (Nature == 1)
        {
            float M = max(BANDE(abs(B.x - Large * 0.5), Large * 0.5 - 0.05, 9.0, PxI.x), BANDE(abs(B.y - Haut * 0.5), Haut * 0.5 - 0.05, 9.0, PxI.y));
            bool Bureau = Genre == 1 && (R2 >= 0.72 || Style == 4);
            Salle = Bureau ? 8 + int(H3 * 3.99) : int(H3 * 7.99);
            Voile = H4 < 0.56 ? (Bureau ? 8 : 0) + int(H4 / 0.56 * (Bureau ? 3.99 : 7.99)) : -1;
            Prof = Bureau ? 4.6 : 3.8;
            RefI = 0.6; Glace = 1.0;
            if (frac(Teinte * 211.3) < (Genre == 0 ? 0.55 : 0.30))
            {
                // Naco : lames de verre basculées, dans un cadre d'aluminium. Claires, dépolies, ou de tôle peinte selon la maison ; souvent entrouvertes.
                float Net = saturate(1.0 - PxI.y / 0.06), Sorte = frac(Teinte * 419.7);
                float Lame = frac(B.y / 0.15), Fente = H5 < 0.4 ? BANDE(Lame, -1.0, 0.26, PxI.y / 0.15) : BANDE(Lame, -1.0, 0.07, PxI.y / 0.15);
                M = max(M, BANDE(abs(frac(B.x / (Large / max(1.0, round(Large / 0.75))) + 0.5) - 0.5) * 0.75, -1.0, 0.025, PxI.x));
                float3 Lisse = Sorte < 0.45 ? float3(0.02, 0.024, 0.024) : Sorte < 0.80 ? float3(0.27, 0.29, 0.285) : float3(0.50, 0.49, 0.46);
                Allure = (Sorte < 0.45 ? 0.30 : Sorte < 0.80 ? 0.80 : 1.0) * (1.0 - lerp(H5 < 0.4 ? 0.26 : 0.07, Fente, Net));               // ce que la lame cache
                Ci = lerp(Lisse * lerp(1.0, lerp(0.70, 1.15, Lame), Net) * Coulure, float3(0.55, 0.55, 0.53), M);
                Ni = normalize(float3(0.0, lerp(0.0, 0.32, Net) * (1.0 - M) * (1.0 - Fente), -1.0));
                RugI = lerp(Sorte < 0.45 ? 0.12 : 0.30, 0.45, M); RefI = lerp(0.6, 0.08, Fente * Net * step(H5, 0.4) * (1.0 - M));
                Soir = Chaud * lerp(0.35, 1.0, Lame) * (Sorte < 0.80 ? 1.0 : 0.6);
            }
            else
            {
                // Coulissant : vantaux de 90 cm, l'un devant l'autre ; un sur huit est resté ouvert
                float Nv = max(2.0, round(Large / 0.95)), Vt = B.x / Large * Nv, Rang = floor(Vt);
                float Mv = BANDE(abs(Vt - round(Vt)) * Large / Nv, -1.0, 0.030, PxI.x);
                float Ouvert = H5 < 0.125 && Rang == 0.0 ? 1.0 : 0.0;
                M = max(M, Mv);
                M = max(M, BANDE(abs(B.y - Haut * 0.5), Haut * 0.5 - 0.085, 9.0, PxI.y) * (1.0 - Ouvert));
                Allure = 0.06 + 0.10 * Sale.a * Age;                                                                       // la poussière sur le verre
                float3 Alu = frac(Teinte * 83.1) < 0.7 ? float3(0.55, 0.55, 0.53) : frac(Teinte * 83.1) < 0.88 ? float3(0.09, 0.075, 0.06) : float3(0.30, 0.19, 0.10);
                Ci = lerp(float3(0.10, 0.10, 0.09), Alu, M) * lerp(1.0, 0.82, (1.0 - M) * fmod(Rang, 2.0));
                Ni = normalize(float3((H5 - 0.5) * 0.02 + (fmod(Rang, 2.0) - 0.5) * 0.012, (H4 - 0.5) * 0.012, -1.0));
                RugI = lerp(0.05 + 0.10 * Sale.a * Age, 0.42, M); RefI = lerp(0.65 * (1.0 - Ouvert), 0.45, M);
                Allure *= 1.0 - Ouvert; Soir = Chaud;
            }
            Glace = 1.0 - M;
        }
        else [branch] if (Nature == 2)
        {
            const float3 Portes[4] = {float3(.22, .13, .07), float3(.55, .54, .51), float3(.12, .22, .18), float3(.14, .20, .32)};
            float Panneau = BANDE(abs(B.x - Large * 0.5), 0.10, Large * 0.5 - 0.12, PxI.x) * BANDE(abs(frac(B.y / (Haut * 0.5)) - 0.5), 0.0, 0.40, PxI.y);
            Ci = Portes[int(R3 * 3.99)] * lerp(0.8, 1.0, Panneau); RugI = 0.6;
        }
        else [branch] if (Loge)
        {
            // Fond de loggia. Sur les photos, presque tout le mur est vitré : des coulissants d'un flanc à l'autre, avec ou sans imposte ; ailleurs, une porte pleine et une fenêtre.
            float4 Ta = 0.5;
            [branch] if (Net45 > 0.0) { Ta = lerp(0.5, Texture2DSampleLevel(Taches, InterieursSampler, B / 2.3 + H3 * 5.0, clamp(log2(max(PxI.x, PxI.y) * 890.0), 0.0, 8.0)), Net45); }
            float3 Mural = Second * lerp(1.0, Enduit.g * 2.0, 0.15) * (1.0 - (0.08 + 0.35 * Age) * smoothstep(0.55, 1.0, Ta.r) - 0.35 * Age * smoothstep(0.6, 1.0, Ta.g) * saturate(1.3 - B.y));
            Mural = lerp(Mural, float3(0.24, 0.225, 0.20), 0.8 * BANDE(B.y, -1.0, 0.08, PxI.y));
            float3 Alu = frac(Teinte * 83.1) < 0.66 ? float3(0.58, 0.58, 0.56) : frac(Teinte * 83.1) < 0.86 ? float3(0.085, 0.07, 0.055) : float3(0.27, 0.27, 0.27);
            bool Vitree = (frac(Teinte * 233.3 + 0.4) < 0.68) != (H5 < 0.10) || Large < 2.5, Tourne = H1 < 0.5;
            float2 Bm = float2(Tourne ? Large - B.x : B.x, B.y);
            float Ht = Haut > 2.42 && Vitree && frac(Teinte * 71.3) < 0.62 ? Haut - 0.09 : min(2.12, Haut - 0.12), Baie, M, Ouvert = 0.0;
            [branch] if (Vitree)
            {
                V0 = float2(0.12, 0.03); V1 = float2(Large - 0.12, Ht);
                float Vt = (B.x - V0.x) / (V1.x - V0.x) * Nv3, Rang = floor(Vt), Xv = abs(Vt - round(Vt)) * (V1.x - V0.x) / Nv3;
                Baie = BANDE(B.x, V0.x, V1.x, PxI.x) * BANDE(B.y, 0.0, V1.y, PxI.y);
                Ouvert = H5 > 0.84 && Rang == floor(frac(H5 * 57.0) * Nv3) ? BANDE(B.y, 0.05, 2.06, PxI.y) : 0.0;
                M = max(max(BANDE(Xv, -1.0, 0.032, PxI.x), BANDE(min(B.x - V0.x, V1.x - B.x), -9.0, 0.055, PxI.x)), max(BANDE(B.y, -9.0, 0.11, PxI.y) * (1.0 - Ouvert), BANDE(V1.y - B.y, -9.0, 0.055, PxI.y)));
                M = max(M, BANDE(B.y, 2.06, 2.13, PxI.y) * step(2.3, Ht));
                // Un vantail passe derrière l'autre : son bord porte une ombre
                Alu *= 1.0 - 0.30 * fmod(Rang, 2.0) - 0.25 * BANDE(Xv, 0.018, 0.032, PxI.x);
                Ni = normalize(float3((fmod(Rang, 2.0) - 0.5) * 0.014, (H4 - 0.5) * 0.012, -1.0));
            }
            else
            {
                float La3 = min(1.55, Large - 1.65);
                V0 = float2(1.32, 1.00); V1 = float2(1.32 + La3, min(2.10, Haut - 0.12));
                Baie = BANDE(Bm.x, V0.x, V1.x, PxI.x) * BANDE(Bm.y, V0.y, V1.y, PxI.y);
                float Xf = Bm.x - V0.x, Naco = frac(Teinte * 211.3) < 0.5 ? 1.0 : 0.0;
                M = max(BANDE(abs(Xf - La3 * 0.5), La3 * 0.5 - 0.05, 9.0, PxI.x), BANDE(abs(Bm.y - (V0.y + V1.y) * 0.5), (V1.y - V0.y) * 0.5 - 0.05, 9.0, PxI.y));
                M = max(M, BANDE(abs(Xf - La3 * 0.5), -1.0, 0.03, PxI.x));
                float Lame = frac((B.y - 1.0) / 0.15);
                M = max(M, Naco * 0.75 * (1.0 - BANDE(Lame, -1.0, 0.30, PxI.y / 0.15)) * saturate(1.0 - PxI.y / 0.07) * lerp(0.8, 1.0, Lame));
                // Appui saillant, et son ombre
                float Ap = BANDE(Xf, -0.06, La3 + 0.06, PxI.x);
                Mural *= 1.0 + 0.25 * Ap * BANDE(B.y, 0.95, 1.0, PxI.y) - 0.45 * Ap * BANDE(B.y, 0.90, 0.95, PxI.y);
                // Porte pleine de 83 x 204 cm : dormant, deux panneaux, poignée ; une applique au-dessus
                const float3 Portes3[4] = {float3(.22, .13, .07), float3(.55, .54, .51), float3(.12, .22, .18), float3(.14, .20, .32)};
                float Xp = Bm.x - 0.22, Hp3 = min(2.04, Haut - 0.15);
                float3 Bois = Portes3[int(R3 * 3.99)];
                [branch] if (Net45 > 0.0)
                {
                    float2 Pn = float2(abs(Xp - 0.465) - 0.28, abs(frac((B.y - 0.02) / (Hp3 - 0.02) * 2.0) - 0.5) - 0.37);      // moulure : un filet d'ombre autour de chaque panneau
                    Bois *= 1.0 - 0.45 * Net45 * BANDE(max(Pn.x, Pn.y * 1.0), -0.018, 0.0, PxI.x);
                    Bois = lerp(Bois, float3(0.55, 0.54, 0.50), Net45 * BANDE(abs(Xp - 0.80), -1.0, 0.014, PxI.x) * BANDE(abs(B.y - 1.02), -1.0, 0.07, PxI.y));
                    float2 Ap2 = (Bm - float2(0.68, 2.24)) / float2(0.075, 0.055);
                    Mural = lerp(Mural, float3(0.78, 0.77, 0.73), Net45 * step(2.38, Haut) * saturate((1.0 - length(Ap2)) * 0.075 / PxI.x + 0.5));
                }
                Mural = lerp(lerp(Mural, float3(0.50, 0.49, 0.46), BANDE(Xp, 0.0, 0.93, PxI.x) * BANDE(B.y, -1.0, Hp3 + 0.05, PxI.y)), Bois, BANDE(Xp, 0.05, 0.88, PxI.x) * BANDE(B.y, 0.02, Hp3, PxI.y));
                if (Tourne) { float X9 = V0.x; V0.x = Large - V1.x; V1.x = Large - X9; }
            }
            Ci = lerp(Mural, lerp(float3(0.10, 0.10, 0.09), Alu, M), Baie);
            // Le noir des angles : ce que le ciel n'atteint pas
            float Ao = (1.0 - 0.40 * exp(-min(B.x, Large - B.x) / 0.16)) * (1.0 - 0.38 * exp(-B.y / 0.10)) * (1.0 - 0.42 * exp(-(Haut - B.y) / 0.22));
            Ci *= Ao;
            Salle = Style == 0 || Style == 2 || Style == 3 ? int(H3 * 7.99) : 8 + int(H3 * 3.99);
            Voile = H4 < 0.72 ? int(H4 / 0.72 * 7.99) : -1;
            Glace = Baie * (1.0 - M); Allure = (0.05 + 0.10 * Sale.a * Age) * (1.0 - Ouvert); Entree = 0.6; Soir = Chaud;
            RugI = lerp(0.85, lerp(0.08, 0.42, M), Baie); RefI = lerp(0.35, lerp(0.62 * (1.0 - Ouvert), 0.45, M), Baie);
            LumI = Porche * Ci * (1.0 - Glace);
        }
        else
        {
            B -= V0;
            float Cadre4 = BANDE(B.x, 0.0, La, PxI.x) * BANDE(B.y, -1.0, Ha, PxI.y);          // le trumeau et le linteau d'une galerie, hors de l'ouverture
            float Modules = max(1.0, round(La / 1.5)), Module = La / Modules, Mb = 1.0;
            bool Grille = Paroi == 5 && Genre == 1 && frac(H1 * 29.0) > 0.80;
            [branch] if (Paroi == 4)
            {
                float M = max(BANDE(abs(frac(B.x / Module + 0.5) - 0.5) * Module, -1.0, 0.03, PxI.x), BANDE(abs(B.y - Ha * 0.5), Ha * 0.5 - 0.06, 9.0, PxI.y));
                M = max(M, BANDE(abs(B.y - 2.15), -1.0, 0.03, PxI.y));
                // Une porte par vitrine : montants plus larges, plinthe et barre de tirage
                float Vm = B.x / Module, Xm = abs(frac(Vm) - 0.5) * Module, Acces = floor(Vm) == floor(H5 * Modules) ? step(B.y, 2.15) : 0.0;
                M = max(M, Acces * max(max(BANDE(Xm, Module * 0.5 - 0.11, 9.0, PxI.x), BANDE(B.y, -1.0, 0.24, PxI.y)), BANDE(B.y, 2.04, 9.0, PxI.y)));
                float Barre = Acces * BANDE(abs(frac(Vm) * Module - 0.20), -1.0, 0.016, PxI.x) * BANDE(B.y, 0.75, 1.45, PxI.y);
                float3 Alu = R3 < 0.55 ? float3(0.28, 0.28, 0.28) : R3 < 0.8 ? float3(0.045, 0.045, 0.045) : float3(0.55, 0.55, 0.53);
                // Devanture, tirée par bâtiment : vitrée jusqu'au sol, ou posée sur un muret carrelé ; en haut, du verre, des lames d'aération ou un panneau peint
                float Dv = frac(Teinte * 177.1 + 0.37), Hm = Dv < 0.45 ? 0.0 : Dv < 0.80 ? 0.42 : 0.78, Dh = frac(Teinte * 89.9 + 0.17);
                float Muret = Hm > 0.0 ? BANDE(B.y, -1.0, Hm, PxI.y) * (1.0 - Acces) : 0.0, Impo = Dh < 0.42 ? BANDE(B.y, 2.18, Ha - 0.06, PxI.y) : 0.0;
                float3 Pose = (Ct < 0.5 ? float3(0.40, 0.37, 0.32) : Ton) * (1.0 - 0.45 * BANDE(B.y, Hm - 0.035, Hm, PxI.y));
                [branch] if (Muret * Net45 > 0.0)
                {
                    float2 Ck = B / 0.20 + 0.5, Cx = abs(frac(Ck) - 0.5) * 0.20;
                    Pose *= lerp(1.0, (0.92 + 0.14 * HASARD(floor(Ck) + 0.5)) * (1.0 - 0.35 * max(BANDE(Cx.x, -1.0, 0.002, PxI.x), BANDE(Cx.y, -1.0, 0.002, PxI.y))), Net45 * saturate(1.0 - PxI.x / 0.025));
                }
                float Lames = saturate(1.0 - PxI.y / 0.04), Lm = frac(B.y / 0.075);
                float3 Haut4 = Dh < 0.20 ? Alu * lerp(0.7, 0.45 + 0.75 * Lm, Lames) : Second * 0.85;
                Ci = lerp(lerp(float3(0.09, 0.09, 0.085), Alu, M), float3(0.52, 0.52, 0.50), Barre);
                Ci = lerp(lerp(Ci, Haut4, Impo * (1.0 - M)), Pose, Muret);
                M = max(max(M, Barre), max(Muret, Impo));
                RugI = lerp(0.05 + 0.06 * Sale.a, 0.4, M); RefI = lerp(0.65, 0.5, M);
                // La poussière du trottoir remonte sur le bas des vitres et du muret
                Ci = lerp(Ci, Boue * 1.2, M * smoothstep(0.0, 0.3, Sale.g - B.y / 0.35) * (0.15 + 0.35 * Age));
                Glace = 1.0 - M;
            }
            else
            {
                // Rideau de fer : lames de 85 mm, lames fines de 45 mm, ou grille à tubes qui laisse voir la boutique
                float Hl = frac(H1 * 29.0) < 0.45 ? 0.085 : 0.045, Net = saturate(1.0 - PxI.y / (Hl * 0.6));
                float S = B.y / Hl * 6.2831853;
                Ci = (H2 < 0.45 ? float3(0.42, 0.43, 0.43) : H2 < 0.62 ? float3(0.60, 0.59, 0.56) : Toles[int(H1 * 3.99)]) * (1.0 + 0.16 * sin(S) * Net) * (1.0 - 0.45 * Net * BANDE(frac(B.y / Hl), 0.90, 1.0, PxI.y / Hl)) * Coulure;
                Ni = normalize(float3(0.0, 0.40 * cos(S) * Net, -1.0)); RugI = 0.48; RefI = 0.5;
                // Coulisses, barre de seuil et sa serrure, coffre où la tôle s'enroule, et la crasse qui remonte du trottoir
                float Rail = max(BANDE(abs(B.x - La * 0.5), La * 0.5 - 0.06, 9.0, PxI.x), BANDE(B.y, -1.0, 0.09, PxI.y)), Coffre = BANDE(B.y, Ha - 0.20, 9.0, PxI.y);
                float Serrure = BANDE(abs(B.x - La * 0.5), -1.0, 0.05, PxI.x) * BANDE(abs(B.y - 0.15), -1.0, 0.035, PxI.y);
                [branch] if (Grille)
                {
                    float Yt = abs(frac(B.y / 0.11 + 0.5) - 0.5) * 0.11, Xt = abs(frac(B.x / 0.24 + 0.5 * fmod(floor(B.y / 0.11), 2.0) + 0.5) - 0.5) * 0.24;
                    Mb = max(BANDE(Yt, -1.0, 0.009, PxI.y), BANDE(Xt, -1.0, 0.007, PxI.x)); Ci = float3(0.36, 0.36, 0.35) * lerp(1.0, 1.15 - 0.4 * Yt / 0.009, saturate(1.0 - PxI.y / 0.012)); Ni = float3(0.0, 0.0, -1.0);
                }
                Ci = lerp(Ci, float3(0.20, 0.20, 0.195), Rail * 0.8);
                Ci = lerp(Ci, float3(0.05, 0.05, 0.048), Serrure * 0.9);
                Ci = lerp(Ci, (H2 < 0.45 ? float3(0.36, 0.36, 0.355) : Peinture * 0.8) * (1.0 - 0.55 * BANDE(B.y, Ha - 0.225, Ha - 0.19, PxI.y)), Coffre);
                if (Coffre > 0.5) { Ni = float3(0.0, 0.0, -1.0); }
                Mb = max(Mb, max(max(Rail, Coffre), Serrure));
                Ci = lerp(Ci, Boue, saturate(1.0 - B.y / (0.15 + 0.5 * Sale.g)) * (0.25 + 0.45 * Age));
                Ci = lerp(Ci, float3(0.21, 0.11, 0.06), FILETS(0.004 + 0.07 * Age * saturate(1.3 - B.y / Ha), 0.05) * 0.65);
                Glace = Grille ? 1.0 - Mb : 0.0;
            }
            [branch] if (Paroi == 4 || Grille)
            {
                // Le commerce : profond de 7 m, éclairé même de jour quand il est ouvert
                float Carreau = floor(B.x / max(La / max(1.0, round(La / Ha)), 0.1)), Hv = HASARD(Id * 1.1 + float2(5.0, 71.0));
                Salle = 12 + int(H3 * 3.99); Prof = 7.0; Allure = Grille ? 0.0 : 0.05;
                // Des affichettes sur un carreau d'une vitrine sur trois, un étalage sur une sur huit
                Voile = Grille ? -1 : H1 < 0.10 ? 15 : Hv < 0.33 && Carreau == floor(Hv / 0.3301 * max(1.0, round(La / Ha))) ? 12 + int(frac(Hv * 97.0) * 1.99) : Hv > 0.875 ? 14 : -1;
                Soir = step(1.0 - Vitrines, H1) * ECLATS[int(frac(H1 * 37.0) * 2.99)] * lerp(1.1, 2.3, frac(H1 * 11.0)) * (Grille ? 0.25 : 1.0);
                Lueur = Grille ? 0.0 : step(0.18, H1) * float3(1.0, 0.93, 0.82) * lerp(50.0, 150.0, H4);
            }
            if (Galerie)
            {
                float3 Mural = lerp(Second * Coulure, float3(0.24, 0.225, 0.20), 0.8 * BANDE(B.y, -1.0, 0.10, PxI.y));
                Ci = lerp(Mural, Ci, Cadre4) * (1.0 - 0.40 * exp(-min(T.x, Large - T.x) / 0.16)) * (1.0 - 0.42 * exp(-(Haut - T.y) / 0.22)); Glace *= Cadre4;
                RugI = lerp(0.85, RugI, Cadre4); LumI = Porche * Ci * (1.0 - Glace);
                if (Cadre4 < 0.5) { Ni = float3(0.0, 0.0, -1.0); }
            }
        }
    }
    // Le soleil entre-t-il jusque-là ? Les cartes d'ombre ne connaissent pas ce retrait.
    float Face = dot(Soleil, NM), Plein_soleil = saturate(Face * 6.0);
    float2 Fuite = float2(dot(Soleil, Long), Soleil.z) / max(Face, 0.05);
#define ENTRE(p, z) (BANDE((p).x + Fuite.x * (z), 0.0, Large, 0.06 + PxI.x) * BANDE((p).y + Fuite.y * (z), 0.0, Haut, 0.06 + PxI.y))
    float3 Dehors = Ci * lerp(1.0, lerp(0.30, 1.0, ENTRE(T.xy, T.z)), Plein_soleil) * lerp(1.0, 0.55, saturate(T.z / 1.4));       // moins de ciel visible au fond
    float3 Jour = 0.0;
    [branch] if (Salle >= 0 && Glace > 0.001 && Trou > 0.001)
    {
        // Une pièce peinte sur un cube, vue de RECUL profondeurs devant la vitre (93_bati_images.py) : RVB la couleur, alpha la profondeur. Le regard y avance jusqu'à la toucher.
        float3 Dim = float3(Wb, max(Hf - 0.20 - Ecart, 2.0), Prof), R = D / Dim;
        float3 A = float3(clamp((T.xy + float2(X0, Allege - Ecart)) / Dim.xy, 0.003, 0.997), 0.0);
        float2 Coin = float2(Salle & 3, Salle >> 2);
        bool Miroir = frac(H3 * 61.0) > 0.5;
        float3 Butee = float3(R.x > 0.0 ? 1.0 - A.x : A.x, R.y > 0.0 ? 1.0 - A.y : A.y, 1.0) / (abs(R) + 1e-4);
        float Fin = min(Butee.x, min(Butee.y, Butee.z)), Lod = clamp(log2(max(PxI.x / Dim.x, PxI.y / Dim.y) * 380.0), 0.0, 5.0), Mg = exp2(Lod) / 1024.0;
#define CASE(q) ((Coin + float2(Miroir ? 1.0 - (q).x : (q).x, 1.0 - (q).y)) * 0.25)
#define VERS(h) clamp(((h).xy - 0.5) / (1.0 + (h).z / RECUL) + 0.5, Mg, 1.0 - Mg)
        // Le regard bute sur un meuble s'il entre dedans sans en être ressorti par derrière : 13 % de la profondeur de la pièce. Au-delà, on voit la pièce vide.
        // Trop de biais, plus de relief : la vitre renvoie alors surtout la rue.
#define DANS(h) ((h).z - Texture2DSampleLevel(Interieurs, InterieursSampler, CASE(VERS(h)), Lod).a)
        float3 Hit = A + R * Fin;
        bool Relief = Metres < 70.0 && D.z > 0.30, Touche = false;
        [branch] if (Relief)
        {
            int Nt = Metres < 25.0 ? 16 : 8;
            float Avant = 0.0, Apres = Fin, Decale = InterleavedGradientNoise(Parameters.SvPosition.xy, View.StateFrameIndexMod8);
            [loop] for (int i = 0; i < Nt; i++)
            {
                float t = Fin * (i + Decale) / Nt, e = DANS(A + R * t);
                if (e > 0.012 && e < 0.13) { Apres = t; Touche = true; break; }
                Avant = t;
            }
            [branch] if (Touche)
            {
                [loop] for (int j = 0; j < 4; j++)
                {
                    float Mi = (Avant + Apres) * 0.5;
                    if (DANS(A + R * Mi) > 0.012) { Apres = Mi; } else { Avant = Mi; }
                }
                Hit = A + R * Apres;
            }
        }
        float4 Vu = Texture2DSampleLevel(Interieurs, InterieursSampler, CASE(VERS(Hit)), Lod);
        float Derriere = Hit.z - Vu.a;
        float3 Mobilier = Vu.rgb * lerp(1.0, 0.62, saturate(Derriere * 14.0 - 0.3));                                       // le flanc d'un meuble, qu'aucune image ne montre
        [branch] if (!Touche && Derriere > 0.03 && Metres < 70.0) { Mobilier = Texture2DSampleLevel(Fonds, FondsSampler, CASE(VERS(Hit)), max(Lod - 1.0, 0.0)).rgb; }
        float Zm = Hit.z * Prof, Aire = (V1.x - V0.x) * (V1.y - V0.y);
        float Ciel = Entree * (0.015 + 0.42 * Aire / (Aire + 2.4 * Zm * Zm));                                               // le jour faiblit avec la profondeur
        float Tache = ENTRE(Hit.xy * Dim.xy - float2(X0, Allege - Ecart), Fond + Zm) * Plein_soleil;                       // le soleil entre et se pose
        float3 Dedans = Mobilier * lerp(Ciel * lerp(1.0, 0.30, Plein_soleil), 0.45, Tache);
        [branch] if (Nuit > 0.0)
        {
            // La lampe est au plafond : elle creuse la pièce, claire dessous, sombre dans les coins. Un globe chez soi, des rampes de tubes au bureau et à la boutique.
            float3 Au = Hit * Dim - float3(Dim.x * 0.5, Dim.y - 0.25, Prof * 0.42);
            float Zt = abs(frac(Zm / 2.3) - 0.5) * 2.3, Chute = Dim.y * (1.0 - Hit.y), Plafond = step(0.99, Hit.y), Pl = 0.02 + PxI.y * 2.0;
            float Halo = Plateau || Paroi >= 4 ? 0.55 + 0.5 / (0.25 + Zt * Zt + Chute * Chute) : 0.12 + 1.5 / (0.45 + 0.55 * dot(Au, Au));
            float Source = Plafond * (Plateau || Paroi >= 4 ? BANDE(Zt, -1.0, 0.07, Pl) * BANDE(abs(frac(Hit.x * Dim.x / 1.5) - 0.5) * 1.5, -1.0, 0.58, Pl) : 1.0 - smoothstep(0.13, 0.17 + Pl, length(Au.xz)));
            LumI = (Paroi >= 4 ? Nuit : Allume) * Soir * (Mobilier * Halo * (Paroi >= 4 ? 3.0 : 2.2) + Source * 5.0);
        }
        if (Paroi >= 4) { Jour = Lueur * Mobilier * saturate(1.0 - Nuit); }
        // Rideau, store ou étalage, à 8 cm derrière la vitre
        [branch] if (Voile >= 0)
        {
            float2 Ouv = V1 - V0, Vp = (T.xy + D.xy * (0.08 / D.z) - V0) / Ouv;
            float Nu = Loge && Ouv.x > 1.9 ? Nv3 : max(1.0, round(Ouv.x / Ouv.y)), Pan = floor(saturate(Vp.x) * 0.9999 * Nu);
            Vp.x = frac(saturate(Vp.x) * 0.9999 * Nu);
            if (H5 > 0.5 && Paroi < 4) { Vp.x = 1.0 - Vp.x; }
            float LodV = clamp(log2(max(PxI.x / Ouv.x * Nu, PxI.y / Ouv.y) * 512.0), 0.0, 5.0), Mv = exp2(LodV) / 1024.0;
            float4 Tissu = Texture2DSampleLevel(Voiles, VoilesSampler, (float2(Voile & 3, Voile >> 2) + float2(clamp(Vp.x, Mv, 1.0 - Mv), clamp(1.0 - Vp.y, Mv, 1.0 - Mv))) * 0.25, LodV);
            if (Loge) { Tissu.a *= step(HASARD(Id + float2(Pan * 3.0 + 0.5, 113.0)), 0.70); }            // un rideau par vantail, pas toujours tiré
            Tissu.rgb *= Voile < 8 ? lerp(float3(1.0, 1.0, 1.0), float3(0.92, 0.86, 0.74), frac(H3 * 17.0)) : 1.0;
            // Affichettes : une moitié du jeu seulement, soit une ou deux feuilles, pâlies par le soleil
            [flatten] if (Voile == 12 || Voile == 13) { Tissu.a *= step(abs(Vp.x - (H5 > 0.5 ? 0.80 : 0.25)), 0.27); Tissu.rgb = lerp(dot(Tissu.rgb, float3(0.3, 0.6, 0.1)), Tissu.rgb, 0.62) * 0.9 + 0.02; }
            Dedans = lerp(Dedans, Tissu.rgb * 0.62 * lerp(Entree, lerp(0.28, 0.95, ENTRE(T.xy, T.z + 0.08)), Plein_soleil), Tissu.a);
            LumI = lerp(LumI, (Paroi >= 4 ? Nuit : Allume) * Soir * Tissu.rgb * (0.45 + 0.75 * exp(-3.0 * dot(Vp - float2(0.5, 0.7), Vp - float2(0.5, 0.7)))), Tissu.a);
            Jour = lerp(Jour, Lueur * Tissu.rgb * 0.35 * saturate(1.0 - Nuit), Tissu.a);
        }
        Ci = lerp(Dehors, lerp(Dedans, Dehors, Allure), Glace);
        LumI *= Glace * (1.0 - 0.5 * Allure);
        LumI += Porche * Dehors * (1.0 - Glace);
        Creuse += 1.3 * Glace;
        Jour *= Glace * (1.0 - Allure);
    }
    else { Ci = Dehors; }
    // Ce qui est posé dans la loggia ou sous la galerie : des silhouettes découpées, dressées devant le mur du fond (93c_facades.py), avec leur ombre au sol
    [branch] if (Nature == 3 && Net45 > 0.0 && Trou > 0.001)
    {
        [loop] for (int i = 0; i < 2; i++)
        {
            float Hk = HASARD(Id + float2(0.5, 131.0 + 9.0 * i)), Part3 = Galerie ? 0.26 : 0.50;
            if (Hk < Part3)
            {
                int Objet = min(int(Hk / Part3 * 5.0), 4) + (Galerie ? 3 : 0);
                float Zc = Fond - 0.42 - 0.34 * i, Xc = lerp(0.62, Large - 0.62, frac(Hk * 331.0)), Sens = frac(Hk * 613.0) < 0.5 ? -1.0 : 1.0;
                float3 Pc = float3(O2, 0.0) + D * (Zc * Inv.z);
                if (D.y < 0.0 && Tt == Ty) { float2 Ec = (T.xz - float2(Xc, Zc)) / float2(0.42, 0.24); float Om = 1.0 - 0.55 * exp(-dot(Ec, Ec)); Ci *= Om; LumI *= Om; }
                float2 Uc = float2((Pc.x - Xc) * Sens / 1.4 + 0.5, 1.0 - Pc.y / 1.4);
                [branch] if (Zc < T.z && all(abs(Uc - 0.5) < 0.5))
                {
                    float LodC = clamp(log2(max(PxI.x, PxI.y) * 366.0), 0.0, 5.0), Mc = exp2(LodC) / 1024.0;
                    float4 Cv = Texture2DSampleLevel(Loggias, InterieursSampler, (float2(Objet & 3, Objet >> 2) + clamp(Uc, Mc, 1.0 - Mc)) * float2(0.25, 0.5), LodC);
                    float Ac = smoothstep(0.35, 0.65, Cv.a) * Net45;
                    float3 Vue3 = Cv.rgb * lerp(1.0, lerp(0.30, 1.0, ENTRE(Pc.xy, Zc)), Plein_soleil) * 0.72;
                    Ci = lerp(Ci, Vue3, Ac); LumI = lerp(LumI, Porche * Vue3, Ac); Jour *= 1.0 - Ac;
                    Ni = lerp(Ni, float3(0.0, 0.0, -1.0), Ac); RugI = lerp(RugI, 0.7, Ac); RefI = lerp(RefI, 0.3, Ac); Creuse = lerp(Creuse, Zc, Ac);
                }
            }
        }
    }

    if (Nature == 3 && !(Bas == 4 && Seuil) && !((Reste & 2) != 0 && Id.y > ceil((max(Uv2.x, Uv2.y) - 0.6) / Hf)))      // un vrai balcon a déjà le sien
    {
        // Garde-corps, au nu de la façade : muret, ou barreaux
        float Rampe = BANDE(O.y, 1.0, 1.06, Px.y);
        float Barreaux = R3 < 0.45 ? 1.0 : lerp(0.22, BANDE(abs(frac(O.x / 0.12) - 0.5), 0.40, 1.0, max(Px.x / 0.12, 0.01)), saturate(1.0 - Px.x / 0.05));
        float Garde = max(Rampe, Barreaux * BANDE(O.y, -1.0, 1.0, Px.y));
        Trou *= 1.0 - Garde;
        C = lerp(C, R3 < 0.45 || Fiche > 0 ? Peinture * Grain * Coulure : float3(0.40, 0.40, 0.39), Garde * BANDE(O.x, 0.0, Large, Px.x) * step(O.y, 1.06));
    }
    C = lerp(C, Ci, Trou);
    N = lerp(N, Ni, Trou);
    Rug = lerp(Rug, RugI, Trou);
    Ref = lerp(Ref, RefI, Trou);
    Lum = LumI * Trou;
    Abri = lerp(1.0, 0.20, saturate(Creuse / 1.3) * Trou);
    Plus = Jour * Trou;
}
Normale = lerp(normalize(Long * N.x + float3(0.0, 0.0, 1.0) * N.y - NM * N.z), NM, Provenance);
Rugosite = lerp(Rug, 0.9, Provenance);
Reflet = lerp(Ref, 0.2, Provenance);
Lumiere = (Plus + Lum + C * Lampes * 0.55 * Abri * (1.0 - smoothstep(4.5, 10.5, Sol))) * (1.0 - Provenance);          // une lanterne n'éclaire pas au-dessus d'elle
return lerp(C, Origine, Provenance);
"""




def image(m, nom, genre, y):
    """Image de 93_bati_images.py, lue dans le code de la matière."""
    t = texture(TRAVAIL_UE / "matieres" / f"T_Bati_{nom}.png", f"{DOSSIER}/Matieres", genre)
    q = unreal.MaterialSamplerType
    return noeud(m, unreal.MaterialExpressionTextureObject, -1200, y, texture=t, sampler_type=q.SAMPLERTYPE_COLOR if genre == "couleur" else q.SAMPLERTYPE_LINEAR_COLOR), ""


def fiches():
    """Les fiches de façade, en tables de la matière."""
    lues, murs = PRODUITS / "facades.json", PRODUITS / "gltf" / "batiments.json"
    assert murs.stat().st_mtime >= lues.stat().st_mtime, "murs plus vieux que facades.json, les numéros de fiche ne suivent plus : relancer 33_batiments.py, puis 87 et 93"
    f = [{"murs": [0, 0, 0], "second": [0, 0, 0], "style": 0}] + json.loads(lues.read_text(encoding="utf-8"))
    pieds = [[0, 0, 0, -1]] + json.loads((PRODUITS / "facades_pieds.json").read_text(encoding="utf-8"))
    assert len(pieds) == len(f), "facades_pieds.json ne suit plus facades.json : relancer 45_facades.py"
    t = lambda k: ", ".join(k)
    return (f"const float4 FICHES[{len(f)}] = {{{t('float4({}, {}, {}, {})'.format(*x['murs'], x['style'] + .125 * x.get('rdc', 0)) for x in f)}}};\n"
            f"const float3 SECONDS[{len(f)}] = {{{t('float3({}, {}, {})'.format(*x['second']) for x in f)}}};\n"
            f"const float4 SOCLES[{len(f)}] = {{{t('float4({}, {}, {}, {})'.format(*x) for x in pieds)}}};\n"
            f"const float AGES[{len(f)}] = {{{t(str(-1. if x.get('age') is None else x['age']) for x in f)}}};\n")


def matiere_mur(mpc, g):
    m = refaire_matiere("M_Mur")
    m.set_editor_property("tangent_space_normal", False)
    c = communs(m, mpc)
    e = {k: c[k] for k in ("P", "Provenance", "NM", "Teinte")} | {"Code": c["Sommet"]}
    s = noeud(m, unreal.MaterialExpressionVertexColor, -1200, -300)
    e["Sommet"], e["Type"] = (s, ""), (s, "A")       # la première broche ne porte que rouge, vert, bleu
    e["Cam"] = (noeud(m, unreal.MaterialExpressionCameraPositionWS, -1200, -200), "")
    e["Distance"] = (noeud(m, unreal.MaterialExpressionPixelDepth, -1200, -100), "")
    e["Soleil"] = (noeud(m, unreal.MaterialExpressionSkyAtmosphereLightDirection, -1200, 0), "")
    for i, nom in enumerate(("Nuit", "Foyers", "Bureaux", "Vitrines")):
        e[nom] = (noeud(m, unreal.MaterialExpressionCollectionParameter, -1500, 100 + 100 * i, collection=mpc, parameter_name=nom), "")
    for i in range(3):
        e[f"Uv{i}"] = (noeud(m, unreal.MaterialExpressionTextureCoordinate, -1200, 200 + 100 * i, coordinate_index=i), "")
    f2 = unreal.CustomMaterialOutputType.CMOT_FLOAT2
    u = hlsl(m, "return Uv / 1.7;", {"Uv": e["Uv0"]}, rend=f2, x=-1700, y=700, nom="UV enduit")
    e["Enduit"] = (lire_texture(m, "Enduit", (u, ""), g["Enduit"][0], "detail", y=700, parametre=False), "RGBA")
    e["NEnduit"] = (lire_texture(m, "EnduitN", (u, ""), g["Enduit"][1], "normale", y=950, parametre=False), "RGB")
    salete = texture(TRAVAIL_UE / "matieres" / "T_Bati_Salete.png", f"{DOSSIER}/Matieres", "detail")
    for i, (nom, pas, y) in enumerate((("Sale", 4.1, 1200), ("Vaste", 19., 1450))):
        u = hlsl(m, f"return Uv / {pas} + frac(Teinte * float2({7.31 + i}, {3.77 + i}));", {"Uv": e["Uv0"], "Teinte": c["Teinte"]}, rend=f2, x=-1700, y=y, nom=f"UV {nom}")
        e[nom] = (lire_texture(m, nom, (u, ""), salete, "detail", y=y, parametre=False), "RGBA")
    for i, nom in enumerate(("Interieurs", "Fonds", "Voiles", "Loggias")):
        e[nom] = image(m, nom, "couleur", 1700 + 250 * i)
    e["Taches"], e["Parements"] = image(m, "Salete", "detail", 2700), image(m, "Parements", "detail", 2950)
    e["Lampes"] = lampes(m)
    k = hlsl(m, palette(PAL_BATI, 60) + fiches() + "#define RECUL 1.25\n" + FACADE, e, {"Rugosite": F1, "Reflet": F1, "Normale": F3, "Lumiere": F3}, nom="Façade")
    for a, p in (("return", MP.MP_BASE_COLOR), ("Rugosite", MP.MP_ROUGHNESS), ("Reflet", MP.MP_SPECULAR), ("Normale", MP.MP_NORMAL),
                 ("Lumiere", MP.MP_EMISSIVE_COLOR)):
        sortir(k, a, p)
    return terminer(m)


def matieres():
    return {"Toit": unreal.load_asset(f"{DOSSIER}/MI_Toit"), "Mur": matiere_mur(collection(), grains())}


def version(f):
    return f"{f.stat().st_size} {f.stat().st_mtime_ns}"


def refaire(genre, m, champ, pipe, tuiles, regler, lot=12):
    """Réimporte les tuiles d'un genre qui ont changé. Les acteurs de la carte gardent leur maillage, au même endroit."""
    faits = []
    liste = [t for t, g, _ in tuiles if g == genre]
    for k in range(0, len(liste), lot):
        en_cours = []
        for t in liste[k:k + lot]:
            f = PRODUITS / "gltf" / t["fichier"]
            chemin, marque = f"{DOSSIER}/{genre}/{f.stem}", version(f) + ("" if genre == "terrain" else "-r")          # r : gardé en mémoire (regler)
            s = unreal.load_asset(chemin) if eal.does_asset_exist(chemin) else None
            if s and eal.get_metadata_tag(s, "Source") == marque:
                continue
            importer(f, f"{DOSSIER}/{genre}", pipe)
            s = unreal.load_asset(chemin)
            assert isinstance(s, unreal.StaticMesh), f"{f.stem} : maillage absent"
            regler(s, m, champ)
            eal.set_metadata_tag(s, "Source", marque)
            en_cours.append(s)
        for s in en_cours:
            enregistrer(s)
        faits += [s.get_name() for s in en_cours]
        en_cours.clear()
        unreal.SystemLibrary.collect_garbage()
        if faits:
            dire(f"{genre} : {k + lot} / {len(liste)}")
    dire(f"{genre} : {len(faits)} tuiles refaites sur {len(liste)}")
