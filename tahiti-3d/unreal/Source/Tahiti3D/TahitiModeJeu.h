#pragma once

#include "CoreMinimal.h"
#include "GameFramework/Character.h"
#include "GameFramework/GameModeBase.h"
#include "TahitiModeJeu.generated.h"

/** Canal de trace « Sol » (DefaultEngine.ini) : seuls le terrain et l'horizon y répondent. */
#define TAHITI_SOL ECC_GameTraceChannel1

UCLASS()
class ATahitiModeJeu : public AGameModeBase
{
	GENERATED_BODY()

public:
	ATahitiModeJeu();
	virtual void StartPlay() override;
};

/** Le corps du visiteur : une capsule de 1,76 m, les yeux à 1,65 m. Les commandes sont dans ATahitiControleur. */
UCLASS()
class ATahitiPersonnage : public ACharacter
{
	GENERATED_BODY()

public:
	static constexpr double DemiHauteur = 88, Rayon = 30, Yeux = 165;	// cm

	ATahitiPersonnage();
	FVector Oeil() const;
	void PlacerOeil(const FVector& Position);

private:
	UPROPERTY()
	TObjectPtr<class UCameraComponent> Camera;
};
