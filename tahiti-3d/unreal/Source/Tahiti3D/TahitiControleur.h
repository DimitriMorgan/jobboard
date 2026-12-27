#pragma once

#include "CoreMinimal.h"
#include "GameFramework/PlayerController.h"
#include "TahitiDonnees.h"
#include "TahitiControleur.generated.h"

/** Point de vue : est, nord, altitude de l'oeil puis du point regardé, en mètres. */
struct FTahitiVue
{
	const TCHAR* Nom;
	FVector Oeil, Cible;

	FVector Depuis() const { return Tahiti::Position(Oeil.X, Oeil.Y, Oeil.Z); }
	FRotator Regard() const { return (Tahiti::Position(Cible.X, Cible.Y, Cible.Z) - Depuis()).Rotation(); }
};

/**
 * Vol : glisser pour déplacer le sol, clic droit pour tourner, molette pour approcher, clavier pour avancer.
 * Marche : glisser pour regarder, clavier pour avancer.
 * Un bâtiment dont on connaît le nom ou l'usage se souligne au survol et ouvre sa fiche au clic. Les autres ne réagissent pas.
 */
UCLASS()
class ATahitiControleur : public APlayerController
{
	GENERATED_BODY()

public:
	ATahitiControleur();
	virtual void BeginPlay() override;
	virtual void PlayerTick(float Duree) override;

	static TConstArrayView<FTahitiVue> Vues();
	void Aller(const FVector& Oeil, const FRotator& Regard, double Secondes = 1.8);
	void Aller(const FTahitiVue& Vue, double Secondes = 1.8);
	void Basculer();
	bool EnMarche() const { return bMarche; }
	bool EnTrajet() const { return Trajet.IsSet(); }

	void MontrerProvenance(bool bMontrer);
	bool ProvenanceVisible() const { return bProvenance; }
	class ATahitiCiel* Ciel() const;

	/** Bâtiment dont la fiche est ouverte, ou nul. */
	const FTahitiBatiment* Choisi() const { return BatimentChoisi; }
	/** Bâtiment connu sous le curseur, ou nul. */
	const FTahitiBatiment* Survole() const { return BatimentSurvole; }
	void FermerFiche() { BatimentChoisi = nullptr; }

	/** Altitude du terrain à la verticale de P, en cm. Les bâtiments ne comptent pas. */
	bool Sol(const FVector& P, double& Altitude) const;
	/** Premier objet touché : terrain, fond marin ou bâtiment. */
	bool Toucher(const FVector& Depart, const FVector& Direction, FHitResult& Impact) const;
	/** Endroit libre le plus proche de P pour se tenir debout, au niveau des yeux. */
	bool Trottoir(const FVector& P, FVector& Oeil) const;
	/** Avance du piéton, de -1 à 1 sur chaque axe. */
	void Marcher(double Avant, double Cote, bool bCourir);
	/** Bâtiment sous le point touché, ou nul. */
	const FTahitiBatiment* Batiment(const FHitResult& Impact, const FVector& Rayon) const;
	/** Faux si un pas dans ce sens mène au bas d'un quai ou en eau profonde. */
	bool AuSec(const FVector& Sens) const;

	/** Chutes sous le terrain rattrapées depuis le départ. Doit rester à zéro. */
	int32 Chutes = 0;

private:
	friend class ATahitiControle;

	struct FTrajet
	{
		FVector De, Vers;
		FQuat RegardDe, RegardVers;
		double Duree, Temps = 0;
		bool bPuisMarcher = false;
	};

	class ATahitiPersonnage* Corps() const;
	void SuivreTrajet(float Duree);
	bool Eclairer(float Duree, double* Altitude = nullptr);
	void Souris(float Duree);
	void Clavier(float Duree);
	void Tourner(double Lacet, double Tangage);
	void Survoler(const FVector& Depart, const FVector& Rayon);

	TOptional<FTrajet> Trajet;
	const FTahitiBatiment* BatimentChoisi = nullptr;	// dans UTahitiDonnees, qui vit aussi longtemps que le jeu
	const FTahitiBatiment* BatimentSurvole = nullptr;
	bool bMarche = false, bProvenance = false;

	FKey Bouton;
	bool bGlisse = false;
	FVector2D Appui, Precedent;
	TOptional<FVector> Ancre;				// point du monde tenu sous le curseur
	FVector Vitesse = FVector::ZeroVector;	// cm/s, en vol
	FVector Elan = FVector::ZeroVector;		// reste à parcourir après un coup de molette
};
