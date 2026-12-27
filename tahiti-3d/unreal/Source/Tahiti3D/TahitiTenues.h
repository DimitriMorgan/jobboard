#pragma once

#include <cstdint>
#include <random>

// Tenue d'un passant, tirée au sort : couleurs des habits, de la peau et des cheveux, étoffe, corpulence, objets portés (scripts/tenues.py ; matière M_Passant). Rien d'Unreal, rien de mesuré.
namespace Trafic
{
	// Même ordre que CHAPEAU... de scripts/tenues.py. FLEURI, dans ce que peut porter un personnage : son haut va avec une étoffe à fleurs
	enum EObjet : uint32_t { CHAPEAU = 1, CASQUETTE = 2, LUNETTES = 4, TELEPHONE = 8, PANIER = 16, FLEUR = 32, PAREO = 64, FLEURI = 128 };

	struct FTon { float R, V, B; };                       // couleur linéaire
	struct FTenue
	{
		uint32_t Objets = 0;
		float Corpulence = .3f;                             // de 0, mince, à 1 ; .3 : le modèle tel qu'il est
		FTon Haut{}, Bas{}, Peau{}, Cheveux{}, Dessin{};
		int32_t MotifHaut = 0, MotifBas = 0;                // 0 uni, 1 grandes fleurs et feuillage, 2 carreaux, 3 petites fleurs

		/** Une couleur (sept bits par teinte, en racine) et son dessin dans un seul nombre, exact en simple précision. */
		static float Serrer(const FTon& C, int32_t Motif = 0);
	};

	/** bSoleil : dehors en plein jour, chapeaux et lunettes. */
	FTenue Tirer(std::mt19937& Hasard, uint32_t Porte, bool bSoleil);
	/** De 0, la même personne, à 1 environ : rien de commun. */
	float Difference(const FTenue& A, const FTenue& B);
}
