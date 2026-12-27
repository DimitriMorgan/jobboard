#pragma once

#include "CoreMinimal.h"
#include "Async/Future.h"
#include "GameFramework/Actor.h"
#include "Tasks/Task.h"
#include "TahitiPietons.h"
#include "TahitiTrafic.h"
#include "TahitiVie.generated.h"

/**
 * La vie dans les rues : voitures qui roulent et passants, autour de la caméra (88_vie.py, 90_personnages.py, 91_trottoirs.py ; Content/Donnees/vie*.bin).
 * Le calcul des déplacements se fait sur un autre fil pendant qu'une image se dessine ; le fil du jeu ne fait que poser le résultat, en instances.
 * Les feux tricolores (96_feux.py) : la couleur vient du calcul, et chaque mât est une instance qui la reçoit quand elle change.
 * Tout est déduit : rien ne reste dans la vue Provenance, et rien n'arrête un clic ni un pas. -SansVie, ou un contrôle, l'enlève ; console : Tahiti.Vie 0.
 */
UCLASS()
class ATahitiVie : public AActor
{
	GENERATED_BODY()

public:
	ATahitiVie();
	virtual void BeginPlay() override;
	virtual void EndPlay(const EEndPlayReason::Type Raison) override;
	virtual void Tick(float Duree) override;

	/** Sans la vie, les voitures relevées au milieu des rues restent posées là (instances_circulation.bin, TahitiHabillage). */
	static bool EnMarche();

private:
	/** Des instances posées chaque image : la place de l'image d'avant est donnée, pour des mouvements nets. */
	struct FPaquet
	{
		TObjectPtr<class UInstancedStaticMeshComponent> Composant;
		TArray<FTransform> Places, Avant;
		TArray<float> Donnees, Posees;								// Composant->NumCustomDataFloats par instance
		int32 Montrees = 0;
		void Vider();
		void Ajouter(const FTransform& Place, const FTransform& Avant_, TConstArrayView<float> Valeurs);
		void Poser();
	};
	struct FModele
	{
		FPaquet Loin, Corps, Roues;									// entière au loin ; de près, la caisse et ses quatre roues
		TObjectPtr<class UInstancedStaticMeshComponent> Arretees;	// là où le laser les a vues en 2015, hors du rayon qui bouge
	};

	bool Ouvrir(const TArray<uint8>& Octets);
	bool OuvrirGens(const TArray<uint8>& Lignes, const TArray<uint8>& Poses, const TArray<uint8>& Assis);
	class UInstancedStaticMeshComponent* Instances(const FString& Actif, bool bBouge, int32 Donnees = 1);
	void PoserVoitures(const FVector& Oeil);
	void PoserGens();
	void OuvrirFeux(const TArray<uint8>& Octets);
	void PoserFeux();

	TWeakObjectPtr<class ATahitiNuit> Nuit;							// phares et ombres sous les voitures
	TFuture<TArray<TArray<uint8>>> Lecture;
	TUniquePtr<Trafic::FCirculation> Circulation;
	TUniquePtr<Trafic::FPietons> Pietons;
	UE::Tasks::FTask Calcul;
	UPROPERTY()
	TArray<TObjectPtr<UObject>> Gardes;								// composants, matières et images des poses
	TArray<FModele> Modeles;
	TArray<FPaquet> Foule;											// un paquet par personnage
	TArray<int32> Rangs;											// d'une place relevée à son instance
	struct FMat { float X, Y, Z, Lacet; uint32 Modele; int32 Groupe; };	// Groupe : -1 pour un feu sans carrefour, à l'orange clignotant
	TArray<FMat> Mats;
	TArray<int32> RangsFeux;										// d'un mât à son instance
	TArray<uint8> Allumes;											// couleur montrée par chaque mât
	TArray<TObjectPtr<class UInstancedStaticMeshComponent>> Feux;	// un par modèle
	FVector Vu = FVector(MAX_flt);
	float Part = 1;													// de l'activité de la mi-journée
	bool bPeuplee = false;
};
