#pragma once

#include <cstdint>
#include <random>
#include <vector>

// Circulation des voitures sur les voies de Donnees/vie.bin (scripts/88_vie.py). Rien d'Unreal ici : le calcul se fait hors du fil du jeu, et s'essaie seul.
// Mètres et secondes ; X vers l'est, Y vers le sud, comme Unreal.
namespace Trafic
{
	struct FPoint { float X, Y, Z, V, Devers; };                                      // V : vitesse admise ; Devers : montée vers la gauche, par mètre
	struct FSuite { uint32_t Element; float Poids; };
	struct FConflit { uint32_t Autre; float S0, S1, T0, T1; uint32_t Soeurs; };       // de S0 à S1 ici, de T0 à T1 sur l'autre
	enum : uint8_t { ETROITE = 1, ROND = 2, SANS_ISSUE = 4, DEHORS = 8, TUNNEL = 16, EN_CHAINE = 32 };

	struct FElement
	{
		uint32_t Point, NPoints, Suite, NSuites, Conflit, NConflits;
		float Long;
		int32_t Oppose;                                                                // rue étroite : la même voie dans l'autre sens
		uint8_t Raccord, Rang, Drapeaux, Classe;
	};

	// Une voiture relevée en 2015 au milieu d'une voie : elle roule quand la caméra approche, et reprend sa place quand elle s'éloigne
	struct FPlace { uint32_t Element; float S; uint32_t Modele; float Teinte, X, Y, Z, Lacet, VersEst, VersSud; };

	// Feux tricolores de Donnees/vie_feux.bin (scripts/96_feux.py). La couleur ne dépend que de l'heure du calcul : toutes les lampes d'un carrefour, les voitures et les passants lisent la même
	enum ECouleur : uint8_t { ETEINT, VERT, ORANGE, ROUGE, CLIGNOTANT };
	struct FCarrefour { float Cycle, Decalage; };                                      // s
	struct FGroupe { uint32_t Carrefour; float Debut, Vert; uint32_t Genre; };         // début et durée du vert dans le cycle ; Genre : 0 voitures, avec 3 s d'orange, 1 passants
	struct FLigne { uint32_t Element; float S; uint32_t Groupe; };                     // ligne d'arrêt
	struct FReglee { uint32_t Arete, Groupe; };                                        // traversée de vie_trottoirs.bin qui a son feu

	struct FModele { float Long, Avant, Arriere, Large, Rayon, Voie; };                // essieux depuis le milieu ; Voie : du milieu à l'axe d'une roue

	struct FPose { float X, Y, Z, Cap, Tangage, Roulis; };                             // radians ; Cap compté vers le sud

	// Ce qui retient une voiture : une autre devant, un croisement qu'une autre finit de passer, un passage promis, une priorité, une sortie pleine, un rond-point plein, une voiture en travers, un passant, un feu
	enum EMotif : char { RIEN = '-', SUIT_ = 'S', CROISE = 'C', PROMIS = '1', PRIORITE = '3', PLEIN = 'G', COMPLET = 'P', EN_TRAVERS = 'T', PASSANT = 'H', FEU = 'F' };

	struct FVoiture
	{
		int32_t Place = -1;                                                              // -1 : libre
		int32_t Modele = 0;
		float S = 0, V = 0, A = 0, Attente = 0, Cote = 0, Allure = 1, Roue = 0, RoueAvant = 0;
		int32_t Chemin[24], N = 0, Ici = 0, Accord = 0;
		uint32_t Ordre[24] = {};                                                         // tour de passage promis à chaque élément : le plus petit passe d'abord
		FPose Pose, Avant;                                                               // maintenant, et à l'image d'avant
		float Braquage = 0;
		bool Garee = false;
		int32_t Feu = -1;                                                                // rang, dans son chemin, de la voie où un feu l'arrête
		bool bAuFeu = false;                                                             // arrêtée par un feu, ou derrière une autre qui l'est : ce n'est pas un blocage
		int32_t Par = -1, ParRefus = -1;                                                 // la voiture qui la retient ; celle qui lui a fait refuser le passage
		EMotif Motif = RIEN, Refus = RIEN;
	};

	struct FCamera { float X = 0, Y = 0, Z = 0, Dx = 1, Dy = 0, Dz = 0, Cos = -1; };     // Cos : du demi-angle du champ, -1 s'il voit tout

	struct FObstacle { float X, Y, Rayon; bool bDessus; };                             // un passant ; bDessus : il est sur la chaussée. Sinon il attend au bord, et seules les voitures qui le peuvent s'arrêtent

	class FCirculation
	{
	public:
		std::vector<FElement> Elements;
		std::vector<FPoint> Points;
		std::vector<FSuite> Suites;
		std::vector<FConflit> Conflits;
		std::vector<FPlace> Places;
		std::vector<FModele> Modeles;
		std::vector<FVoiture> Voitures;
		std::vector<uint8_t> Etats;                                                      // par place : ARRETEE, ROULE, CACHEE
		std::vector<int32_t> Changees;                                                   // places dont l'état vient de changer
		std::vector<FObstacle> Obstacles;
		std::vector<FCarrefour> Carrefours;
		std::vector<FGroupe> Groupes;
		std::vector<FLigne> Lignes;
		std::vector<FReglee> Reglees;
		std::vector<uint8_t> Couleurs;                                                   // par groupe, à l'instant
		enum : uint8_t { ARRETEE, ROULE, CACHEE };
		float Rayon = 600, Part = 1;                                                     // m autour de la caméra ; part des places occupées (la nuit, moins)
		int32_t Maximum = 320, Nombre = 0;

		void Preparer();
		void Peupler(const FCamera& C, bool bToutDeSuite);
		void Image();                                                                    // retient où chacune se trouve : le mouvement d'une image à l'autre
		void Avancer(float Dt, const FCamera& C);
		bool Lire(int32_t Element, float S, FPoint& P, float& Tx, float& Ty) const;
		bool SurChemin(const FVoiture& W, float S, FPoint& P, float& Tx, float& Ty) const;
		int32_t ReglePar(int32_t Arete) const;                                           // groupe de la traversée, -1 si elle n'a pas de feu
		float Temps = 0;

		struct FPresent { int32_t Voiture; float Avant; int32_t Rang; };                 // Rang : place de cet élément dans son chemin
		const std::vector<FPresent>& Sur_(int32_t Element) const { return Sur[Element]; }    // qui s'y trouve ou s'en approche
		float Arrivee(const FPresent& P, float S) const;                                 // s avant que son avant n'atteigne S, au plus tôt ; 1e6 si un feu l'arrête avant

	private:
		std::vector<std::vector<FPresent>> Sur;
		std::vector<int32_t> Touches;
		std::mt19937 Hasard{ 7 };
		std::vector<float> Patience;                                                     // par rond-point : la plus longue attente à l'entrée
		std::vector<int32_t> Anneau, Dedans, Tenir;                                      // rond-point de chaque élément (-1 : aucun) ; voitures dans chacun, et combien y tiennent sans le figer
		std::vector<int32_t> LigneDe;                                                    // par élément : rang dans Lignes, -1
		std::vector<float> Restes;                                                       // par groupe : s avant le prochain changement
		int32_t Tour = 0;
		float Tournee = 0;                                                               // places à revoir
		uint32_t Promis = 0;

		float Alea() { return (Hasard() >> 8) * (1.f / 16777216.f); }
		bool Voulue(int32_t Place) const { return (Place * 2654435761u >> 8) % 1000 < Part * 1000; }
		int32_t Choisir(int32_t Element, bool bGros, int32_t Sauf = -1);
		bool Tient(const FPresent& P) const { return P.Rang <= Voitures[P.Voiture].Accord; }          // le passage lui est promis
		bool SaRoute(const FVoiture& W, int32_t k, uint32_t Element) const;
		bool Boucle(int32_t i, int32_t j) const;
		int32_t Rond(const FVoiture& W, int32_t k) const { return k >= 0 && k < W.N ? Anneau[W.Chemin[k]] : -1; }
		float Allant(uint32_t Element) const { const FElement& E = Elements[Element]; return Points[E.Point + E.NPoints / 2].V; }
		bool Dessus(const FPresent& P) const { return P.Rang <= Voitures[P.Voiture].Ici; }            // elle y est, ou l'arrière y est encore
		void Allumer();
		void Regarder(FVoiture& W);
		bool Retenue(const FPresent& P, uint32_t Element, float S) const;
		void Prolonger(FVoiture& W);
		void Recenser();
		void Inscrire(int32_t i);
		bool Engager(int32_t i, int32_t k, float Distance, bool bPose);
		bool Libre(int32_t i, int32_t k, float Distance, bool bPose);
		bool Naitre(int32_t Place);
		void Retirer(int32_t i, const FCamera& C);
		void Poser(FVoiture& W, bool bNeuve);
		bool Vu(const FCamera& C, float X, float Y, float Z) const;
		bool Demande(int32_t k, const FVoiture& W) const { const FElement& E = Elements[W.Chemin[k]]; return E.NConflits || (E.Drapeaux & ETROITE); }
	};
}
