#pragma once

#include "CoreMinimal.h"
#include "GameFramework/Actor.h"
#include "TahitiControle.generated.h"

/**
 * Contrôles rejouables dans l'application livrée, sans interface. Préparés et relus par scripts/62_controle_unreal.py.
 *   Tahiti3D.exe -Controle=<dossier>   lit points.json, écrit controle.json : altitudes, clic, marche
 *   Tahiti3D.exe -Mesure=<dossier>     parcourt les vues, écrit mesure.json, une image par vue et une par écran de l'interface
 *     -Vues=<fichier.json>             seulement ces vues : [{"nom", "oeil": [est, nord, altitude], "cible": [...], "au_sol": hauteurs au-dessus du sol, "heure": 0 à 24}]
 */
UCLASS()
class ATahitiControle : public AActor
{
	GENERATED_BODY()

public:
	ATahitiControle();
	/** Faux si la ligne de commande ne demande aucun contrôle. */
	static bool Lancer(class ATahitiControleur* Controleur);
	virtual void Tick(float Duree) override;

private:
	void Geometrie();
	void Marche(float Duree);
	FString Obstacle() const;
	void Prises();
	void Images(float Duree);
	void Ecrans();
	void Survol();
	void Finir(const TCHAR* Fichier);

	struct FPrise
	{
		FString Nom;
		FVector Oeil;
		FRotator Regard;
		double Heure;
	};

	UPROPERTY()
	TObjectPtr<ATahitiControleur> Controleur;
	TArray<FPrise> Vues;
	bool bEcrans = true;

	FString Dossier;
	bool bImages = false, bPlace = false, bSaute = false;
	int32 Etape = -1;
	double Temps = 0;
	TSharedPtr<class FJsonObject> Entree, Sortie;
	TArray<TSharedPtr<class FJsonValue>> Lignes;
	TArray<float> Total, GPU, Jeu, Rendu;		// ms
	FVector Depart = FVector::ZeroVector;
	double PlusBas = 0, Immobile = 0;
	int32 ChutesAvant = 0;
};
