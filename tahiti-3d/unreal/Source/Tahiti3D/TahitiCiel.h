#pragma once

#include "CoreMinimal.h"
#include "GameFramework/Actor.h"
#include "TahitiCiel.generated.h"

/**
 * Place le soleil selon l'heure de Papeete, le 21 juin, et allume la ville quand il se couche.
 * La lune est toujours pleine, à l'opposé du soleil : c'est un choix d'éclairage, pas l'éphéméride.
 */
UCLASS()
class ATahitiCiel : public AActor
{
	GENERATED_BODY()

public:
	static constexpr double HeureInitiale = 15;

	ATahitiCiel();
	virtual void BeginPlay() override;
	/** Heure locale, de 0 à 24. */
	void Regler(double Nouvelle);
	double Heure() const { return Actuelle; }
	/** Hauteur au-dessus de l'horizon et azimut depuis le nord géographique, en degrés. Même calcul que scripts/ue/ciel.py. */
	static FVector2D Soleil(double Heure);

private:
	double Actuelle = HeureInitiale;
	UPROPERTY()
	TObjectPtr<class UDirectionalLightComponent> Jour;
	UPROPERTY()
	TObjectPtr<class UDirectionalLightComponent> Lune;
	UPROPERTY()
	TObjectPtr<class APostProcessVolume> Exposition;
	UPROPERTY()
	TObjectPtr<class USkyAtmosphereComponent> Atmosphere;
	float ExpositionMin = 10.5f, ExpositionBiais = 0, Ozone = 0;
	double Saturation = 1;
};
