#pragma once

#include "CoreMinimal.h"
#include "Async/Future.h"
#include "GameFramework/Actor.h"
#include "TahitiHerbe.generated.h"

/**
 * Vrais brins d'herbe autour de la caméra, là où le sol affiché est déjà de l'herbe (scripts/85_herbe.py, Content/Donnees/herbe.bin).
 * Des paquets carrés se remplissent et se vident à mesure qu'on avance, quelques-uns par image. Le hasard vient de la case : la même touffe
 * repousse au même endroit. Le bord net d'une pelouse et la disparition au loin se font dans la matière (scripts/ue/herbe.py).
 * C'est de l'habillage déduit : rien ne reste dans la vue Provenance. Console : Tahiti.Herbe 0 l'enlève.
 */
UCLASS()
class ATahitiHerbe : public AActor
{
	GENERATED_BODY()

public:
	ATahitiHerbe();
	virtual void BeginPlay() override;
	virtual void Tick(float Duree) override;

private:
	/** Un modèle de touffe et sa grille de paquets. Une place sert à toutes les cases distantes d'un multiple de Cote : jamais deux à la fois. */
	struct FNappe
	{
		float Portee, Case, Pas, HauteurModele, De, A;		// cm
		int32 Cote = 0;
		TArray<TObjectPtr<class UInstancedStaticMeshComponent>> Paquets;
		TArray<FIntPoint> Cases;							// case posée à chaque place
	};
	struct FTravail
	{
		int32 Nappe, Place;
		FIntPoint Case;
		float Rang;
	};
	struct FMaille
	{
		float Densite, Hauteur;		// 0 à 1, cm
		FVector Sol, Normale;
	};

	void Ouvrir();
	/** Ce qu'il y a à remplir ou à vider quand la caméra est en Oeil, le plus proche d'abord. */
	void Prevoir(const FVector& Oeil);
	void Remplir(const FTravail& Travail);
	const struct FCaseHerbe* Lire(double X, double Y) const;
	double Altitude(double X, double Y, double Sinon) const;
	bool Maille(double X, double Y, FMaille& M) const;

	TFuture<TArray64<uint8>> Lecture;
	TArray64<uint8> Champ;
	const uint32* Index = nullptr;
	const struct FCaseHerbe* Donnees = nullptr;
	FVector2D Coin;
	int32 Rangees = 0;
	TArray<FNappe> Nappes;
	TArray<FTravail> Attente;		// le plus urgent à la fin
	FVector Vu = FVector(MAX_flt);
};
