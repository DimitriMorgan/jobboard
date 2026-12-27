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
	/** Faux avec -SansHabillage sur la ligne de commande : pour mesurer ce qu'il coûte. */
	static bool EnMarche();
	virtual void BeginPlay() override;
	/** L'habillage disparaît quand on regarde la provenance des mesures. */
	void Montrer(bool bMontrer);

	/** Vrai si une couronne d'arbre cache le soleil à ce point. Les arbres n'arrêtent aucun rayon : la réponse vient d'une carte de 2 m, remplie à la pose. */
	static bool SousFeuillage(const FVector& P, const FVector& VersSoleil);

	int32 Nombre = 0, Composants = 0;
	double Chargement = 0;		// s, de la lecture des tables au dernier paquet posé

private:
	void Lire(const FString& Fichier);
};
