#pragma once

#include "CoreMinimal.h"
#include "GameFramework/Actor.h"
#include "TahitiNuit.generated.h"

/**
 * Les seules vraies lumières de la nuit, autour de l'œil : six paires de phares et huit reflets de lampadaires, sans ombre portée. Le reste de l'éclairage
 * est calculé d'avance (96_nuit.py) et lu par les matières. Pose aussi l'ombre sous les voitures, que cette lumière-là ne donne pas.
 * Rien ne reste de jour, ni dans la vue Provenance.
 */
UCLASS()
class ATahitiNuit : public AActor
{
	GENERATED_BODY()

public:
	static constexpr int32 Phares = 6, Reflets = 8;		// au plus à l'écran

	/** Une voiture qui roule, phares allumés. */
	struct FRoulante
	{
		FTransform Place;
		float Long, Large, Teinte;						// cm
	};

	ATahitiNuit();
	virtual void BeginPlay() override;
	virtual void Tick(float Duree) override;
	/** Les voitures de cette image, avant qu'elle se dessine. */
	void Suivre(const FVector& Oeil, TArray<FRoulante>& Voitures);
	bool Allumee() const { return !IsHidden(); }

private:
	struct FLampe { float X, Y, Z, R, V, B, Lux, Portee; };
	struct FReflet { int32 Lampe = INDEX_NONE; float Vue = 0; bool bVue = false; };
	class UInstancedStaticMeshComponent* Ombres(class UStaticMesh* Maillage, EComponentMobility::Type Mobilite);
	void Refleter(const FVector& Oeil, float Duree);

	TArray<FLampe> Lampes;
	FReflet Places[Reflets];
	int32 Tour = 0;
	UPROPERTY()
	TArray<TObjectPtr<class USpotLightComponent>> Faisceaux;
	UPROPERTY()
	TArray<TObjectPtr<class UPointLightComponent>> Eclats;
	UPROPERTY()
	TObjectPtr<class UInstancedStaticMeshComponent> SousRoulantes;
};
