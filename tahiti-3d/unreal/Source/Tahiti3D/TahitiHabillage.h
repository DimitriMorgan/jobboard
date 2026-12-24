#pragma once

#include "CoreMinimal.h"
#include "GameFramework/Actor.h"
#include "TahitiHabillage.generated.h"

/**
 * Tout ce qui se répète : arbres, mobilier. Posé au lancement depuis les tables Content/Donnees/instances_*.bin (scripts/76_planter.py).
 * Rien n'y répond au clic ni ne porte le marcheur : ce n'est pas mesuré comme le terrain et les bâtiments.
 */
UCLASS()
class ATahitiHabillage : public AActor
{
	GENERATED_BODY()

public:
	ATahitiHabillage();
	virtual void BeginPlay() override;
	/** L'habillage disparaît quand on regarde la provenance des mesures. */
	void Montrer(bool bMontrer);

	int32 Nombre = 0;

private:
	void Lire(const FString& Fichier);
};
