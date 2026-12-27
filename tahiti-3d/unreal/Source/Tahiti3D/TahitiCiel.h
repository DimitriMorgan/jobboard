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
	/** Force de l'éclairage de la ville : 0 de jour, 1 la nuit, davantage entre chien et loup. */
	float Allumage() const { return Lampes; }
	/** Hauteur de l'œil au-dessus du terrain, en m : elle décide du plancher d'exposition. */
	void Elever(double Metres, float Secondes);
	/** Ce que l'œil a devant lui, à chaque image : si tout est à l'ombre, la balance des blancs retire le bleu du ciel, comme sur un appareil photo. */
	void Regarder(const FVector& Oeil, const FRotator& Regard, float Secondes);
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
	/** Vitesse à laquelle l’image s’éclaircit ou s’assombrit, en crans par seconde. */
	void Adapter(float Montee, float Descente);
	/** Recalcule le ciel et la lumière que les murs se renvoient en entier à chaque image, ou par morceaux : moins cher, mais la clarté du jour y traîne une fois la nuit tombée. */
	static void CielEntier(bool bEntier);
	/** L'heure ne change plus : l'œil et le ciel reprennent leur allure. */
	void Reposer();
	/** EV100 sous lequel l'exposition automatique ne descend pas. */
	float Plancher() const;
	void Doser();
	void Blanchir();
	static constexpr int32 Visees = 15;		// cinq de front sur trois rangs, une par image
	float Vues[Visees];						// 1 : à l'ombre ; 0 : au soleil ; -1 : le ciel
	float Ciels[Visees];					// là où c'est l'ombre : 1 si le ciel est dégagé de ce côté, 0 si un mur le cache ; -1 ailleurs
	int32 Visee = 0;
	float ALOmbre = 0;						// part de la vue qui est à l'ombre, adoucie dans le temps
	float SousLeCiel = 1;					// part du ciel que voit cette ombre
	double EnVol = 0;		// 0 : dans la rue ; 1 : au-dessus des toits
	FTimerHandle Repos;
	UPROPERTY()
	TObjectPtr<class AActor> Etoiles;
	float ExpositionMin = 10.5f, ExpositionBiais = 0, Ozone = 0, Lampes = 0;
	FLinearColor Absorption = FLinearColor::Black;
	double Saturation = 1;
	float Ombres = 1.f;		// contraste local des ombres, en plein jour
};
