#include "STahitiInterface.h"

#include "Brushes/SlateRoundedBoxBrush.h"
#include "HAL/PlatformMisc.h"
#include "Rendering/DrawElements.h"
#include "Styling/CoreStyle.h"
#include "Styling/SlateTypes.h"
#include "TahitiCiel.h"
#include "TahitiControleur.h"
#include "Widgets/Images/SImage.h"
#include "Widgets/Input/SButton.h"
#include "Widgets/Input/SCheckBox.h"
#include "Widgets/Input/SMenuAnchor.h"
#include "Widgets/Input/SSlider.h"
#include "Widgets/Layout/SBorder.h"
#include "Widgets/Layout/SBox.h"
#include "Widgets/Layout/SScrollBox.h"
#include "Widgets/SBoxPanel.h"
#include "Widgets/SLeafWidget.h"
#include "Widgets/SOverlay.h"
#include "Widgets/Text/STextBlock.h"

namespace
{
	const FLinearColor Fond = FColor(0xff, 0xff, 0xff), Encre = FColor(0x0d, 0x24, 0x30), Doux = FColor(0x4c, 0x63, 0x6d);
	const FLinearColor Survol = FColor(0xe9, 0xf0, 0xf1), Fort = FColor(0x00, 0x70, 0x7c), Contour = FColor(0xff, 0x5a, 0x1f);

	FSlateFontInfo Police(int32 Taille, const char* Graisse = "Regular")
	{
		return FCoreStyle::GetDefaultFontStyle(Graisse, Taille);
	}

	const FSlateBrush* Panneau()
	{
		static const FSlateRoundedBoxBrush B(Fond, 10.f);
		return &B;
	}

	const FButtonStyle* Bouton()
	{
		static const FButtonStyle S = FButtonStyle()
			.SetNormal(FSlateRoundedBoxBrush(Fond, 8.f))
			.SetHovered(FSlateRoundedBoxBrush(Survol, 8.f))
			.SetPressed(FSlateRoundedBoxBrush(Survol, 8.f))
			.SetNormalForeground(Encre).SetHoveredForeground(Encre).SetPressedForeground(Encre)
			.SetNormalPadding(FMargin(0)).SetPressedPadding(FMargin(0));
		return &S;
	}

	const FCheckBoxStyle* Interrupteur()
	{
		static const FCheckBoxStyle S = FCheckBoxStyle()
			.SetCheckBoxType(ESlateCheckBoxType::ToggleButton)
			.SetUncheckedImage(FSlateRoundedBoxBrush(Fond, 8.f))
			.SetUncheckedHoveredImage(FSlateRoundedBoxBrush(Survol, 8.f))
			.SetUncheckedPressedImage(FSlateRoundedBoxBrush(Survol, 8.f))
			.SetCheckedImage(FSlateRoundedBoxBrush(Fort, 8.f))
			.SetCheckedHoveredImage(FSlateRoundedBoxBrush(Fort, 8.f))
			.SetCheckedPressedImage(FSlateRoundedBoxBrush(Fort, 8.f))
			.SetForegroundColor(Encre).SetHoveredForegroundColor(Encre).SetPressedForegroundColor(Encre)
			.SetCheckedForegroundColor(Fond).SetCheckedHoveredForegroundColor(Fond).SetCheckedPressedForegroundColor(Fond);
		return &S;
	}

	const FSliderStyle* Glissiere()
	{
		static const FSliderStyle S = FSliderStyle()
			.SetNormalBarImage(FSlateRoundedBoxBrush(Survol, 2.f)).SetHoveredBarImage(FSlateRoundedBoxBrush(Survol, 2.f))
			.SetNormalThumbImage(FSlateRoundedBoxBrush(Fort, 9.f, FVector2f(18, 18))).SetHoveredThumbImage(FSlateRoundedBoxBrush(Fort, 9.f, FVector2f(18, 18)))
			.SetBarThickness(4.f);
		return &S;
	}

	const FSlateBrush* Pastille()
	{
		static const FSlateRoundedBoxBrush B(FLinearColor::White, 3.f);
		return &B;
	}

	FMargin DansBouton()
	{
		return FMargin(16, 11);
	}

	/** Un panneau garde ses clics pour lui : la carte dessous ne doit pas les recevoir. */
	TSharedRef<SBorder> Boite(const TSharedRef<SWidget>& Contenu, const FMargin& Marge)
	{
		return SNew(SBorder).BorderImage(Panneau()).Padding(Marge)
			.OnMouseButtonDown_Lambda([](const FGeometry&, const FPointerEvent&) { return FReply::Handled(); })
			.OnMouseDoubleClick_Lambda([](const FGeometry&, const FPointerEvent&) { return FReply::Handled(); })
			[Contenu];
	}

	TSharedRef<SWidget> Commande(const TAttribute<FText>& Texte, TFunction<void()> Action)
	{
		return SNew(SButton).ButtonStyle(Bouton()).IsFocusable(false).ContentPadding(DansBouton())
			.OnClicked_Lambda([Action] { Action(); return FReply::Handled(); })
			[SNew(STextBlock).Font(Police(13)).ColorAndOpacity(FSlateColor::UseForeground()).Text(Texte)];
	}

	TSharedRef<SWidget> Ligne(const FTahitiSource& S)
	{
		return SNew(SHorizontalBox)
			+ SHorizontalBox::Slot().AutoWidth().VAlign(VAlign_Center)
			[SNew(SBox).WidthOverride(12).HeightOverride(12)[SNew(SImage).Image(Pastille()).ColorAndOpacity(FLinearColor(S.Couleur))]]
			+ SHorizontalBox::Slot().Padding(9, 0, 0, 0)
			[SNew(STextBlock).Font(Police(11)).ColorAndOpacity(Encre).Text(FText::FromString(S.Texte)).AutoWrapText(true)];
	}
}

/** Contours du bâtiment survolé et du bâtiment choisi, dessinés à l'écran. */
class STahitiContour : public SLeafWidget
{
public:
	SLATE_BEGIN_ARGS(STahitiContour) {}
	SLATE_END_ARGS()

	void Construct(const FArguments&, ATahitiControleur* InControleur)
	{
		Controleur = InControleur;
		SetVisibility(EVisibility::HitTestInvisible);
	}

	virtual FVector2D ComputeDesiredSize(float) const override
	{
		return FVector2D::ZeroVector;
	}

	virtual int32 OnPaint(const FPaintArgs&, const FGeometry& Geometrie, const FSlateRect&, FSlateWindowElementList& Sortie, int32 Couche, const FWidgetStyle&, bool) const override
	{
		const ATahitiControleur* C = Controleur.Get();
		int32 LX = 0, LY = 0;
		if (!C || C->EnTrajet() || (C->GetViewportSize(LX, LY), LX <= 0 || LY <= 0))
		{
			return Couche;
		}
		const FVector2D Echelle = FVector2D(Geometrie.GetLocalSize()) / FVector2D(LX, LY);
		const auto Tracer = [&](const FVector& P, const FVector& Q, float Trait)
		{
			FVector2D A, D;
			if (C->ProjectWorldLocationToScreen(P, A) && C->ProjectWorldLocationToScreen(Q, D))
			{
				FSlateDrawElement::MakeLines(Sortie, Couche, Geometrie.ToPaintGeometry(), TArray<FVector2f>{FVector2f(A * Echelle), FVector2f(D * Echelle)},
					ESlateDrawEffect::None, Contour, true, Trait);
			}
		};
		for (const FTahitiBatiment* B : {C->Choisi(), C->Survole() != C->Choisi() ? C->Survole() : nullptr})
		{
			if (!B)
			{
				continue;
			}
			const float Trait = B == C->Choisi() ? 3.f : 2.f;
			const double Haut = B->Toit * 100 + 20;
			for (int32 I = 0, J = B->Contour.Num() - 1; I < B->Contour.Num(); J = I++)
			{
				const FVector2D &P = B->Contour[I], &Q = B->Contour[J];
				Tracer(FVector(P, Haut), FVector(Q, Haut), Trait);
			}
		}
		return Couche + 1;
	}

private:
	TWeakObjectPtr<ATahitiControleur> Controleur;
};

void STahitiInterface::Construct(const FArguments&, ATahitiControleur* InControleur)
{
	Controleur = InControleur;
	ChildSlot
	[
		SNew(SOverlay)
		+ SOverlay::Slot()[SNew(STahitiContour, InControleur)]
		+ SOverlay::Slot().HAlign(HAlign_Left).VAlign(VAlign_Bottom).Padding(16)[Commandes()]
		+ SOverlay::Slot().HAlign(HAlign_Right).VAlign(VAlign_Top).Padding(16)[Fiche()]
		+ SOverlay::Slot().HAlign(HAlign_Right).VAlign(VAlign_Bottom).Padding(16)[Legende()]
		+ SOverlay::Slot()[Sources()]
	];
}

TSharedRef<SWidget> STahitiInterface::Commandes()
{
	return Boite(SNew(SHorizontalBox)
		+ SHorizontalBox::Slot().AutoWidth()
		[Commande(TAttribute<FText>::CreateLambda([this] { return FText::FromString(Controleur.IsValid() && Controleur->EnMarche() ? TEXT("Voler") : TEXT("Marcher")); }),
			[this] { if (Controleur.IsValid()) { Controleur->Basculer(); } })]
		+ SHorizontalBox::Slot().AutoWidth().Padding(4, 0, 0, 0)
		[SAssignNew(Vues, SMenuAnchor).Placement(MenuPlacement_AboveAnchor).OnGetMenuContent(FOnGetContent::CreateSP(this, &STahitiInterface::MenuVues))
			[Commande(FText::FromString(TEXT("Vues")), [this] { Vues->SetIsOpen(!Vues->IsOpen()); })]]
		+ SHorizontalBox::Slot().AutoWidth().Padding(4, 0, 0, 0)
		[SNew(SCheckBox).Style(Interrupteur()).IsFocusable(false).Padding(DansBouton())
			.IsChecked_Lambda([this] { return Controleur.IsValid() && Controleur->ProvenanceVisible() ? ECheckBoxState::Checked : ECheckBoxState::Unchecked; })
			.OnCheckStateChanged_Lambda([this](ECheckBoxState E) { if (Controleur.IsValid()) { Controleur->MontrerProvenance(E == ECheckBoxState::Checked); } })
			[SNew(STextBlock).Font(Police(13)).ColorAndOpacity(FSlateColor::UseForeground()).Text(FText::FromString(TEXT("Provenance")))]]
		+ SHorizontalBox::Slot().AutoWidth().VAlign(VAlign_Center).Padding(20, 0, 10, 0)
		[SNew(SBox).WidthOverride(52)[SNew(STextBlock).Font(Police(13)).ColorAndOpacity(Encre).Text_Lambda([this]
			{
				const ATahitiCiel* C = Controleur.IsValid() ? Controleur->Ciel() : nullptr;
				const int32 Minutes = C ? FMath::RoundToInt(C->Heure() * 4) * 15 % 1440 : 0;
				return FText::FromString(FString::Printf(TEXT("%d h %02d"), Minutes / 60, Minutes % 60));
			})]]
		+ SHorizontalBox::Slot().AutoWidth().VAlign(VAlign_Center).Padding(0, 0, 16, 0)
		[SNew(SBox).WidthOverride(180).HeightOverride(36)[SNew(SSlider).Style(Glissiere()).IsFocusable(false)
			.Value_Lambda([this] { const ATahitiCiel* C = Controleur.IsValid() ? Controleur->Ciel() : nullptr; return C ? C->Heure() / 24 : 0.; })
			.OnValueChanged_Lambda([this](float V) { if (ATahitiCiel* C = Controleur.IsValid() ? Controleur->Ciel() : nullptr) { C->Regler(V * 24); } })]]
		+ SHorizontalBox::Slot().AutoWidth().Padding(4, 0, 0, 0)
		[Commande(FText::FromString(TEXT("Sources")), [this] { bSources = true; })]
		+ SHorizontalBox::Slot().AutoWidth().Padding(4, 0, 0, 0)
		[Commande(FText::FromString(TEXT("Quitter")), [] { FPlatformMisc::RequestExit(false); })],
		FMargin(6));
}

TSharedRef<SWidget> STahitiInterface::MenuVues()
{
	TSharedRef<SVerticalBox> Liste = SNew(SVerticalBox);
	for (const FTahitiVue& V : ATahitiControleur::Vues())
	{
		Liste->AddSlot().AutoHeight()[Commande(FText::FromString(V.Nom), [this, &V]
		{
			Vues->SetIsOpen(false);
			if (Controleur.IsValid())
			{
				Controleur->FermerFiche();
				Controleur->Aller(V);
			}
		})];
	}
	return SNew(SBox).Padding(FMargin(0, 0, 0, 10))[Boite(Liste, FMargin(6))];
}

TSharedRef<SWidget> STahitiInterface::Fiche()
{
	const auto Choisi = [this] { return Controleur.IsValid() ? Controleur->Choisi() : nullptr; };
	// Le titre : les noms, un par ligne, sinon l'usage.
	const auto Titre = [Choisi]
	{
		const FTahitiBatiment* B = Choisi();
		return FText::FromString(!B ? FString() : B->Noms.IsEmpty() ? B->Usage : FString::Join(B->Noms, TEXT("\n")));
	};
	return SNew(SBox).WidthOverride(320)
		.Visibility_Lambda([Choisi] { return Choisi() ? EVisibility::Visible : EVisibility::Collapsed; })
		[
			Boite(SNew(SHorizontalBox)
				+ SHorizontalBox::Slot().Padding(0, 8, 0, 6)
				[
					SNew(SVerticalBox)
					+ SVerticalBox::Slot().AutoHeight()
					[SNew(STextBlock).Font(Police(15, "Bold")).ColorAndOpacity(Encre).AutoWrapText(true).Text_Lambda(Titre)]
					+ SVerticalBox::Slot().AutoHeight().Padding(0, 5, 0, 0)
					[SNew(STextBlock).Font(Police(12)).ColorAndOpacity(Doux).AutoWrapText(true)
						.Text_Lambda([Choisi] { return Choisi() ? FText::FromString(Choisi()->Usage) : FText::GetEmpty(); })
						.Visibility_Lambda([Choisi] { return Choisi() && !Choisi()->Noms.IsEmpty() && !Choisi()->Usage.IsEmpty() ? EVisibility::Visible : EVisibility::Collapsed; })]
				]
				+ SHorizontalBox::Slot().AutoWidth().VAlign(VAlign_Top)
				[Commande(FText::FromString(TEXT("×")), [this] { if (Controleur.IsValid()) { Controleur->FermerFiche(); } })],
				FMargin(18, 8, 8, 10))
		];
}

TSharedRef<SWidget> STahitiInterface::Legende()
{
	TSharedRef<SVerticalBox> Liste = SNew(SVerticalBox);
	for (const FTahitiSource& S : UTahitiDonnees::SourcesBati())
	{
		Liste->AddSlot().AutoHeight().Padding(0, 3)[Ligne(S)];
	}
	Liste->AddSlot().AutoHeight().Padding(0, 6);
	for (const FTahitiSource& S : UTahitiDonnees::SourcesSol())
	{
		Liste->AddSlot().AutoHeight().Padding(0, 3)[Ligne(S)];
	}
	return SNew(SBox).WidthOverride(320)
		.Visibility_Lambda([this] { return Controleur.IsValid() && Controleur->ProvenanceVisible() ? EVisibility::Visible : EVisibility::Collapsed; })
		[Boite(Liste, FMargin(18, 14))];
}

TSharedRef<SWidget> STahitiInterface::Sources()
{
	static const TCHAR* Credits[] = {
		TEXT("Relief, fond du lagon et toits : LiDAR Shom-SAU, 2015 (doi 10.17183/LIDAR_POLYNESIE_TAHITI_V20160630), Licence Ouverte 2.0, traité et simplifié."),
		TEXT("Montagnes : MNT 2013 de la Polynésie française, CC BY, corrigé sur les points cotés."),
		TEXT("Fonds marins au-delà du laser : MNT du Shom, Licence Ouverte 2.0."),
		TEXT("Intérieur de Moorea : Copernicus GLO-30, © DLR 2010-2014 et © Airbus Defence and Space GmbH 2014-2018, fourni par l’Union européenne et l’ESA dans le cadre de Copernicus ; tous droits réservés."),
		TEXT("Contours, hauteur de gouttière, noms et usages des bâtiments : BD carto de la Polynésie française, édition 2020, CC BY. Un commerce a pu changer depuis."),
		TEXT("Quartiers : mode d’occupation du sol, DCA, 2018, Licence Ouverte 2.0."),
		TEXT("Passants : personnages Microsoft Rocketbox, © 2020 Microsoft, licence MIT, visages effacés."),
		TEXT("Quelques bâtiments, parcs, jeux, allées, corbeilles, bancs, feux, et place des commerces : © contributeurs OpenStreetMap, ODbL, via Overture Maps et Overpass."),
		TEXT("Couleur du sol et des toits : données Copernicus Sentinel modifiées, 20 juillet 2025."),
		TEXT("Façades, arbres, véhicules, bateaux, mobilier et éclairage : modèles faits pour ce projet. Leur place vient du laser de 2015 ou de la BD carto quand elle est connue, le reste est déduit. La vue Provenance les retire."),
		TEXT("Grain du sol et des murs : Poly Haven, CC0."),
		TEXT("Altitudes en mètres, système NGPF. Plan RGPF / UTM 6 Sud."),
		TEXT("Unreal® Engine, © 1998-2026 Epic Games, Inc. Tous droits réservés. Unreal est une marque d’Epic Games, Inc."),
	};
	TSharedRef<SScrollBox> Liste = SNew(SScrollBox);
	for (const TCHAR* C : Credits)
	{
		Liste->AddSlot().Padding(0, 0, 12, 10)[SNew(STextBlock).Font(Police(12)).ColorAndOpacity(Encre).AutoWrapText(true).Text(FText::FromString(C))];
	}
	return SNew(SBorder).BorderImage(FCoreStyle::Get().GetBrush("WhiteBrush")).BorderBackgroundColor(FLinearColor(0, .01f, .02f, .55f))
		.HAlign(HAlign_Center).VAlign(VAlign_Center)
		.Visibility_Lambda([this] { return bSources ? EVisibility::Visible : EVisibility::Collapsed; })
		.OnMouseButtonDown_Lambda([this](const FGeometry&, const FPointerEvent&) { bSources = false; return FReply::Handled(); })
		[
			SNew(SBox).WidthOverride(600).MaxDesiredHeight(700)
			[
				Boite(SNew(SVerticalBox)
					+ SVerticalBox::Slot().AutoHeight().Padding(0, 0, 0, 12)
					[
						SNew(SHorizontalBox)
						+ SHorizontalBox::Slot().VAlign(VAlign_Center)[SNew(STextBlock).Font(Police(18, "Bold")).ColorAndOpacity(Encre).Text(FText::FromString(TEXT("Sources")))]
						+ SHorizontalBox::Slot().AutoWidth()[Commande(FText::FromString(TEXT("×")), [this] { bSources = false; })]
					]
					+ SVerticalBox::Slot()[Liste],
					FMargin(24, 18, 18, 18))
			]
		];
}
