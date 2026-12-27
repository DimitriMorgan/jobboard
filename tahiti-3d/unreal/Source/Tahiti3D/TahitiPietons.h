#pragma once

#include <cstdint>
#include <random>
#include <vector>

#include "TahitiTenues.h"
#include "TahitiTrafic.h"

// Passants sur les lignes de Donnees/vie_trottoirs.bin (scripts/91_trottoirs.py). Comme TahitiTrafic : rien d'Unreal, hors du fil du jeu. Mètres, X vers l'est, Y vers le sud.
namespace Trafic
{
	struct FArete { uint32_t Point, NPoints, A, B, Traversee; float Long, Foule; };        // Foule : passants pour 100 m
	struct FLieu { float X, Y, Z, Gauche, Droite; };                                       // de combien on peut s'écarter, de A vers B
	struct FNoeud { uint32_t Lien, NLiens; };
	struct FHalte { float X, Y, Z, Cap; uint32_t Geste; float Seuil; };                    // Geste : rang du mouvement ; Seuil : la part de foule à partir de laquelle quelqu'un s'y tient
	// Même ordre que GESTES de scripts/gestes.py. Les trois marches ont la même durée : les jambes sont les mêmes
	enum EGeste : int32_t { MARCHE, ATTEND, PARLE, TELEPHONER, ECRAN, HANCHE, ETAL, ASSIS, ASSIS_PARLE, ASSIS_ECRAN, ATTABLE, MARCHE_ECRAN, MARCHE_PANIER, GESTES };

	struct FBande { uint32_t Ligne, Duree; float Vitesse; };                               // un mouvement dans l'image des poses ; Vitesse en m/s, s'il avance
	struct FPersonnage { FBande Bandes[GESTES]; bool bFemme = false; float Cadence[GESTES] = { 30, 10, 10, 10, 10, 10, 10, 10, 10, 10, 10, 30, 30 }; uint32_t Porte = 0; };   // Porte : les objets qu'il peut avoir (EObjet)

	struct FPieton
	{
		int32_t Qui = -1, Arete = -1, Suivante = -1, Halte = -1, Rang = 0;                    // Qui : le personnage, -1 si la place est libre
		bool bVersB = true, bEngage = false;                                                  // bEngage : la voie est libre, il traverse
		float S = 0, V = 0, Allure = 1.2f, Taille = 1, Cote = 0, Decale = 0, Attente = 0, Demi = 0;
		float X = 0, Y = 0, Z = 0, Cap = 0, Vise = 0;
		int32_t Geste = MARCHE, Dernier = ATTEND;
		float Pas = 0, Debout = 0, Fondu = 0;                                                 // lignes de l'image, et part du mouvement debout
		float X0 = 0, Y0 = 0, Z0 = 0, Cap0 = 0, Pas0 = 0, Debout0 = 0, Fondu0 = 0;               // à l'image d'avant
		int32_t Demarche = MARCHE;                                                            // sa façon de marcher
		float Rythme = 1;                                                                     // de ses gestes, debout ou assis
		FTenue Tenue;
	};

	class FPietons
	{
	public:
		std::vector<FArete> Aretes;
		std::vector<FLieu> Points;
		std::vector<FNoeud> Noeuds;
		std::vector<uint32_t> Liens;
		std::vector<FHalte> Haltes;
		std::vector<FPersonnage> Personnages;
		std::vector<FPieton> Gens;
		float Rayon = 170, Part = 1;
		int32_t Maximum = 90, Nombre = 0;
		bool bSoleil = true;                                                                    // en plein jour : chapeaux et lunettes

		void Preparer();
		void Croiser(const FCirculation& C);                                                    // où les voies coupent les traversées ; une fois, après la lecture
		void Peupler(const FCamera& C, bool bToutDeSuite);
		void Image();
		void Avancer(float Dt, const FCamera& C, const FCirculation& Voitures, bool bJoueur);
		void Gener(std::vector<FObstacle>& O, const FCirculation& C) const;                                            // ceux que les voitures laissent passer
		bool Lire(const FArete& E, float S, FLieu& P, float& Tx, float& Ty) const;

	private:
		std::mt19937 Hasard{ 11 };
		std::vector<uint8_t> Prises;                                                            // haltes occupées
		std::vector<uint32_t> Pres;                                                             // arêtes du rayon
		float Voulus = 0, Rappel = 0, Tournee = 0, Venues = 0;                                  // Tournee : haltes à revoir ; Venues : arrivées à tenter
		int32_t Tour = 0;
		struct FCoupe { uint32_t Element; float S, U; };                                        // une voie coupe la traversée : abscisse sur la voie, puis sur la traversée
		std::vector<uint32_t> Coupes;                                                           // par arête : rang de sa première coupe
		std::vector<FCoupe> Croisees;

		float Alea() { return (Hasard() >> 8) * (1.f / 16777216.f); }
		void Choisir(FPieton& W);
		bool Naitre(const FCamera& C, bool bToutDeSuite);
		void Habiller(FPieton& W, int32_t Geste);
		void Poser(FPieton& W, float Dt);
		bool Passe(const FPieton& W, const FCirculation& C) const;
		bool Barre(const FPieton& W, const FCirculation& C) const;
		static bool Vu(const FCamera& C, float X, float Y, float Z);
	};
}
