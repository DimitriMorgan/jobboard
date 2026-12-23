#pragma once

#include "CoreMinimal.h"
#include "Widgets/SCompoundWidget.h"

class ATahitiControleur;

/** Commandes, fiche du bâtiment choisi, légende de provenance et sources, par-dessus la vue. */
class STahitiInterface : public SCompoundWidget
{
public:
	SLATE_BEGIN_ARGS(STahitiInterface) {}
	SLATE_END_ARGS()

	void Construct(const FArguments& Args, ATahitiControleur* InControleur);

private:
	TSharedRef<SWidget> Commandes();
	TSharedRef<SWidget> Fiche();
	TSharedRef<SWidget> Legende();
	TSharedRef<SWidget> Sources();
	TSharedRef<SWidget> MenuVues();

	TWeakObjectPtr<ATahitiControleur> Controleur;
	TSharedPtr<class SMenuAnchor> Vues;
	bool bSources = false;
};
