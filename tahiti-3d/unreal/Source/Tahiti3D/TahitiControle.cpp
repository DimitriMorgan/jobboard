#include "TahitiControle.h"

#include "Components/CapsuleComponent.h"
#include "DynamicRHI.h"
#include "Engine/GameViewportClient.h"
#include "Engine/World.h"
#include "EngineUtils.h"
#include "GameFramework/CharacterMovementComponent.h"
#include "HAL/IConsoleManager.h"
#include "Misc/CommandLine.h"
#include "Misc/FileHelper.h"
#include "Misc/Parse.h"
#include "Misc/Paths.h"
#include "ProfilingDebugging/CsvProfiler.h"
#include "RenderingThread.h"
#include "RenderTimer.h"
#include "Serialization/JsonReader.h"
#include "Serialization/JsonSerializer.h"
#include "STahitiInterface.h"
#include "TahitiCiel.h"
#include "TahitiControleur.h"
#include "TahitiHabillage.h"
#include "TahitiModeJeu.h"
#include "UnrealClient.h"
#if WITH_EDITOR
#include "ShaderCompiler.h"
#endif
#if PLATFORM_WINDOWS
#include "Windows/WindowsHWrapper.h"
#include <intrin.h>
#endif

namespace
{
	constexpr double Chauffe = 6, Releve = 8;	// s par vue : le temps que les textures et l'éclairage se posent, puis la mesure
	constexpr double Promenade = 12;			// s par départ de marche
	constexpr double Arret = 1.5;				// s sans avancer : la marche est finie

	TSharedPtr<FJsonValue> Nombre(double V)
	{
		return MakeShared<FJsonValueNumber>(V);
	}

	double Centile(TArray<float> V, double P)
	{
		if (V.IsEmpty())
		{
			return 0;
		}
		V.Sort();
		return V[FMath::Clamp(FMath::RoundToInt32(P * (V.Num() - 1)), 0, V.Num() - 1)];
	}

	/** -Reglages=nom=valeur,nom=valeur : pose les variables console et les relit. Un réglage inconnu ou refusé se voit, au journal comme dans le résultat. */
	TArray<TSharedPtr<FJsonValue>> Regler()
	{
		TArray<TSharedPtr<FJsonValue>> R;
		FString Liste;
		FParse::Value(FCommandLine::Get(), TEXT("-Reglages="), Liste, false);		// false : sinon la lecture s'arrête à la première virgule
		TArray<FString> Reglages;
		Liste.ParseIntoArray(Reglages, TEXT(","));
		for (const FString& Reglage : Reglages)
		{
			FString Nom, Demande, Lu;
			if (!Reglage.Split(TEXT("="), &Nom, &Demande))
			{
				Nom = Reglage;
			}
			bool bAccepte = false;
			if (IConsoleVariable* V = IConsoleManager::Get().FindConsoleVariable(*Nom))
			{
				if (!Demande.IsEmpty() && !V->TestFlags(ECVF_ReadOnly))
				{
					V->Set(*Demande, ECVF_SetByConsole);
				}
				Lu = V->GetString();
				bAccepte = !Demande.IsEmpty() && (Lu.Equals(Demande, ESearchCase::IgnoreCase)
					|| (Lu.IsNumeric() && Demande.IsNumeric() && FMath::IsNearlyEqual(FCString::Atod(*Lu), FCString::Atod(*Demande), 1e-4)));
			}
			UE_CLOG(bAccepte, LogTemp, Display, TEXT("Réglage %s = %s"), *Nom, *Lu);
			UE_CLOG(!bAccepte, LogTemp, Error, TEXT("Réglage refusé : %s, demandé « %s », lu « %s »"), *Nom, *Demande, *Lu);
			const TSharedRef<FJsonObject> O = MakeShared<FJsonObject>();
			O->SetStringField(TEXT("nom"), Nom);
			O->SetStringField(TEXT("demande"), Demande);
			O->SetStringField(TEXT("lu"), Lu);
			O->SetBoolField(TEXT("accepte"), bAccepte);
			R.Add(MakeShared<FJsonValueObject>(O));
		}
		return R;
	}

	/** Note, sur le fil de rendu, le temps de processeur qu'il a pris depuis son départ : attendre, de quelque façon que ce soit, n'en prend pas. */
	void Relever(ATahitiControle::FHorloge& H)
	{
#if PLATFORM_WINDOWS
		ENQUEUE_RENDER_COMMAND(TahitiHorloge)([&H](FRHICommandListImmediate&)
		{
			ULONG64 Fil = 0;
			QueryThreadCycleTime(GetCurrentThread(), &Fil);
			H = {double(Fil), double(__rdtsc()), FPlatformTime::Seconds()};		// les deux derniers donnent la durée d'un cycle
		});
#endif
	}
}

ATahitiControle::ATahitiControle()
{
	PrimaryActorTick.bCanEverTick = true;
	PrimaryActorTick.TickGroup = TG_PostPhysics;
}

bool ATahitiControle::Lancer(ATahitiControleur* Controleur)
{
	FString Dossier;
	const bool bImages = FParse::Value(FCommandLine::Get(), TEXT("-Mesure="), Dossier);
	if (!bImages && !FParse::Value(FCommandLine::Get(), TEXT("-Controle="), Dossier))
	{
		return false;
	}
	ATahitiControle* A = Controleur->GetWorld()->SpawnActor<ATahitiControle>();
	A->Controleur = Controleur;
	A->Dossier = Dossier;
	A->bImages = bImages;
	A->Sortie = MakeShared<FJsonObject>();
	if (bImages)
	{
		// La limite d'images de l'application reste : -Reglages=t.MaxFPS=0 mesure sans elle
		if (IConsoleVariable* V = IConsoleManager::Get().FindConsoleVariable(TEXT("r.VSync")))
		{
			V->Set(0, ECVF_SetByConsole);
		}
	}
	A->Sortie->SetArrayField(TEXT("reglages"), Regler());		// après la ligne ci-dessus : -Reglages a le dernier mot
	return true;
}

void ATahitiControle::Tick(float Duree)
{
	Super::Tick(Duree);
	Temps += Duree;
	if (Etape < 0)
	{
		if (Temps < 3)
		{
			return;		// le monde finit de se charger
		}
		bImages ? Prises() : Geometrie();
		Etape = 0;
		Temps = 0;
		return;
	}
	bImages ? Images(Duree) : Marche(Duree);
}

void ATahitiControle::Geometrie()
{
	FString Texte;
	if (!FFileHelper::LoadFileToString(Texte, *(Dossier / TEXT("points.json"))) || !FJsonSerializer::Deserialize(TJsonReaderFactory<>::Create(Texte), Entree))
	{
		Entree = MakeShared<FJsonObject>();
	}
	const TArray<TSharedPtr<FJsonValue>>* Points;

	// Altitude du terrain, par un rayon vertical : [est, nord] -> altitude ou nul
	if (Entree->TryGetArrayField(TEXT("sol"), Points))
	{
		TArray<TSharedPtr<FJsonValue>> R;
		for (const TSharedPtr<FJsonValue>& V : *Points)
		{
			const TArray<TSharedPtr<FJsonValue>>& P = V->AsArray();
			double Altitude;
			const bool bTouche = Controleur->Sol(Tahiti::Position(P[0]->AsNumber(), P[1]->AsNumber(), 0), Altitude);
			R.Add(bTouche ? Nombre(Altitude / 100) : MakeShared<FJsonValueNull>());
		}
		Sortie->SetArrayField(TEXT("sol"), R);
	}
	// Clic au milieu de chaque toit : [est, nord] -> [identifiant retrouvé, altitude touchée, terrain touché avant le toit]
	if (Entree->TryGetArrayField(TEXT("toits"), Points))
	{
		TArray<TSharedPtr<FJsonValue>> R;
		for (const TSharedPtr<FJsonValue>& V : *Points)
		{
			const TArray<TSharedPtr<FJsonValue>>& P = V->AsArray();
			FHitResult Impact;
			TArray<TSharedPtr<FJsonValue>> L;
			if (Controleur->Toucher(Tahiti::Position(P[0]->AsNumber(), P[1]->AsNumber(), 10000), FVector::DownVector, Impact))
			{
				const bool bSol = Impact.GetActor() && Impact.GetActor()->ActorHasTag(TEXT("Sol"));
				const FTahitiBatiment* B = Controleur->Batiment(Impact, FVector::DownVector);
				L = {MakeShared<FJsonValueString>(B ? B->Id : FString()), Nombre(Impact.ImpactPoint.Z / 100), MakeShared<FJsonValueBoolean>(bSol)};
			}
			R.Add(MakeShared<FJsonValueArray>(L));
		}
		Sortie->SetArrayField(TEXT("toits"), R);
	}
}

/** Ce qui arrête le marcheur devant lui. « inconnu » serait un défaut du terrain ou de la collision. */
FString ATahitiControle::Obstacle() const
{
	const ATahitiPersonnage* C = Controleur->GetPawn<ATahitiPersonnage>();
	const FVector Sens = FRotator(0, Controleur->GetControlRotation().Yaw, 0).Vector();
	if (!Controleur->AuSec(Sens))
	{
		return TEXT("eau");
	}
	// Au-dessus de ce qui s'enjambe
	const FVector P = C->GetActorLocation() + FVector(0, 0, C->GetCharacterMovement()->MaxStepHeight);
	FCollisionQueryParams Reglages(SCENE_QUERY_STAT(TahitiObstacle), false, C);
	FHitResult Impact;
	if (GetWorld()->SweepSingleByChannel(Impact, P, P + Sens * 60, FQuat::Identity, ECC_Pawn, C->GetCapsuleComponent()->GetCollisionShape(), Reglages) && Impact.GetActor())
	{
		return Impact.GetActor()->ActorHasTag(TEXT("Bati")) ? TEXT("batiment") : TEXT("pente");
	}
	const UCharacterMovementComponent* M = C->GetCharacterMovement();
	const FFindFloorResult& F = M->CurrentFloor;
	FHitResult Pres;
	const FVector A = C->GetActorLocation();
	GetWorld()->SweepSingleByChannel(Pres, A, A + Sens * 10, FQuat::Identity, ECC_Pawn, C->GetCapsuleComponent()->GetCollisionShape(), Reglages);
	return FString::Printf(TEXT("inconnu : mode %d, sol %d praticable %d ecart %.2f normale %.3f, devant %d penetre %d profondeur %.2f normale (%.2f %.2f %.2f) hauteur %.1f, acceleration %.0f"),
		int32(M->MovementMode), int32(F.bBlockingHit), int32(F.bWalkableFloor), F.FloorDist, F.HitResult.ImpactNormal.Z, int32(Pres.bBlockingHit),
		int32(Pres.bStartPenetrating), Pres.PenetrationDepth, Pres.ImpactNormal.X, Pres.ImpactNormal.Y, Pres.ImpactNormal.Z,
		Pres.ImpactPoint.Z - A.Z + ATahitiPersonnage::DemiHauteur, M->GetCurrentAcceleration().Size());
}

/** Pour chaque départ [est, nord, cap] : se poser, courir tout droit en sautant une fois, noter [distance, pire écart au sol, chutes, fin, est, nord]. */
void ATahitiControle::Marche(float Duree)
{
	const TArray<TSharedPtr<FJsonValue>>* Departs;
	if (!Entree->TryGetArrayField(TEXT("marches"), Departs) || Etape >= Departs->Num())
	{
		Sortie->SetArrayField(TEXT("marches"), Lignes);
		Finir(TEXT("controle.json"));
		return;
	}
	const TArray<TSharedPtr<FJsonValue>>& D = (*Departs)[Etape]->AsArray();
	ATahitiPersonnage* C = Controleur->GetPawn<ATahitiPersonnage>();
	if (!bPlace)
	{
		FVector Oeil;
		if (!Controleur->Trottoir(Tahiti::Position(D[0]->AsNumber(), D[1]->AsNumber(), 0), Oeil))
		{
			Lignes.Add(MakeShared<FJsonValueNull>());
			++Etape;
			Temps = 0;
			return;
		}
		C->GetCharacterMovement()->StopMovementImmediately();
		C->PlacerOeil(Oeil);
		C->GetCharacterMovement()->SetMovementMode(MOVE_Walking);
		Controleur->SetControlRotation(FRotator(0, D[2]->AsNumber(), 0));
		Depart = Oeil;
		PlusBas = Immobile = 0;
		ChutesAvant = Controleur->Chutes;
		bPlace = true;
		bSaute = false;
	}
	double Altitude;
	if (Controleur->Sol(C->Oeil(), Altitude))
	{
		PlusBas = FMath::Min(PlusBas, C->Oeil().Z - ATahitiPersonnage::Yeux - Altitude);
		if (PlusBas < -200)
		{
			++Controleur->Chutes;
		}
	}
	else
	{
		++Controleur->Chutes;
	}
	Controleur->Marcher(1, 0, true);
	if (!bSaute && Temps > 1)
	{
		C->Jump();
		bSaute = true;
	}
	Immobile = C->GetVelocity().Size2D() < 5 ? Immobile + Duree : 0;
	if (Temps >= Promenade || Immobile >= Arret || Controleur->Chutes > ChutesAvant)
	{
		const FVector P = C->Oeil() / 100;
		Lignes.Add(MakeShared<FJsonValueArray>(TArray<TSharedPtr<FJsonValue>>{
			Nombre(FVector::Dist2D(Depart, C->Oeil()) / 100), Nombre(PlusBas / 100), Nombre(Controleur->Chutes - ChutesAvant),
			MakeShared<FJsonValueString>(Immobile >= Arret ? Obstacle() : TEXT("libre")), Nombre(Tahiti::OrigineEst + P.X), Nombre(Tahiti::OrigineNord - P.Y)}));
		++Etape;
		Temps = 0;
		bPlace = false;
	}
}

/** Vues à photographier : celles de l'application, ou celles du fichier donné par -Vues=. */
void ATahitiControle::Prises()
{
	FString Fichier, Texte;
	if (!FParse::Value(FCommandLine::Get(), TEXT("-Vues="), Fichier))
	{
		for (const FTahitiVue& V : ATahitiControleur::Vues())
		{
			Vues.Add({V.Nom, V.Depuis(), V.Regard(), ATahitiCiel::HeureInitiale});
		}
		return;
	}
	bEcrans = false;
	TArray<TSharedPtr<FJsonValue>> Liste;
	FFileHelper::LoadFileToString(Texte, *Fichier);
	FJsonSerializer::Deserialize(TJsonReaderFactory<>::Create(Texte), Liste);
	for (const TSharedPtr<FJsonValue>& L : Liste)
	{
		const TSharedPtr<FJsonObject>& O = L->AsObject();
		bool bAuSol = false;
		O->TryGetBoolField(TEXT("au_sol"), bAuSol);
		const auto Point = [&](const TCHAR* Champ)
		{
			const TArray<TSharedPtr<FJsonValue>>& P = O->GetArrayField(Champ);
			FVector R = Tahiti::Position(P[0]->AsNumber(), P[1]->AsNumber(), P[2]->AsNumber());
			double Altitude;
			if (bAuSol && Controleur->Sol(R, Altitude))
			{
				R.Z += Altitude;
			}
			return R;
		};
		const FVector Oeil = Point(TEXT("oeil"));
		double Heure = ATahitiCiel::HeureInitiale;
		O->TryGetNumberField(TEXT("heure"), Heure);
		Vues.Add({O->GetStringField(TEXT("nom")), Oeil, (Point(TEXT("cible")) - Oeil).Rotation(), Heure});
	}
}

void ATahitiControle::Images(float Duree)
{
	if (Temps < 0)
	{
		return;		// l'image demandée part avant le changement de vue
	}
	if (Etape >= Vues.Num())
	{
		Ecrans();
		return;
	}
	if (!bPlace)
	{
		Controleur->Aller(Vues[Etape].Oeil, Vues[Etape].Regard, 0);
		if (ATahitiCiel* Ciel = Controleur->Ciel())
		{
			Ciel->Regler(Vues[Etape].Heure);
		}
		bPlace = true;
	}
#if WITH_EDITOR
	// Dans l'éditeur, une matière pas encore compilée s'affiche en gris, et les nuages pas du tout
	if (Temps > 1 && GShaderCompilingManager && GShaderCompilingManager->IsCompiling())
	{
		Temps = 1;
	}
#endif
	const double Debut = bEcrans ? Chauffe : 4, Fin = Debut + (bEcrans || FParse::Param(FCommandLine::Get(), TEXT("Long")) ? Releve : 2);
	if (Temps < Debut)
	{
		return;
	}
	if (Temps < Fin)
	{
#if CSV_PROFILER
		if (Total.IsEmpty() && FParse::Param(FCommandLine::Get(), TEXT("Profil")))
		{
			FCsvProfiler::Get()->BeginCapture(-1, FString(), Vues[Etape].Nom + TEXT(".csv"));
		}
#endif
		if (Total.IsEmpty())
		{
			Relever(HorlogeDebut);
		}
		// D'où viennent ces temps (source de l'UE 5.9). rendu_ms (SlateRHIRenderer.cpp) et jeu_ms (UnrealClient.cpp) : durée du fil d'une image à l'autre,
		// MOINS les attentes qu'il déclare (FEvent : autre fil, carte, présentation). Celles des tâches UE::Tasks (TaskPrivate.cpp) n'en sont pas, ni le
		// temps où Windows donne le processeur à un autre : les deux restent comptés. rendu_calcul_ms ne compte que ce que le fil a réellement calculé,
		// en moyenne par image. gpu_ms : durée de travail relevée par la carte.
		Total.Add(Duree * 1000);
		GPU.Add(FPlatformTime::ToMilliseconds(RHIGetGPUFrameCycles()));
		Jeu.Add(FPlatformTime::ToMilliseconds(GGameThreadTime));
		Rendu.Add(FPlatformTime::ToMilliseconds(GRenderThreadTime));
		RHI.Add(FPlatformTime::ToMilliseconds(GRHIThreadTime));
		return;
	}
#if CSV_PROFILER
	if (FParse::Param(FCommandLine::Get(), TEXT("Profil")))
	{
		FCsvProfiler::Get()->EndCapture();
	}
#endif
	TSharedRef<FJsonObject> L = MakeShared<FJsonObject>();
	TArray<TSharedPtr<FJsonValue>> Serie;
	for (int32 I = 0; I < Total.Num(); ++I)
	{
		Serie.Add(Nombre(FMath::RoundToDouble(Total[I] * 100) / 100));
	}
	L->SetArrayField(TEXT("serie_ms"), Serie);
	double Somme = 0;
	for (const float V : Total)
	{
		Somme += V;
	}
	L->SetStringField(TEXT("vue"), Vues[Etape].Nom);
	L->SetNumberField(TEXT("images"), Total.Num());
	L->SetNumberField(TEXT("ips_moyen"), Somme > 0 ? 1000 * Total.Num() / Somme : 0);
	L->SetNumberField(TEXT("ms_p99"), Centile(Total, 0.99));
	L->SetNumberField(TEXT("gpu_ms"), Centile(GPU, 0.5));
	L->SetNumberField(TEXT("jeu_ms"), Centile(Jeu, 0.5));
	L->SetNumberField(TEXT("rendu_ms"), Centile(Rendu, 0.5));
	FHorloge HorlogeFin;
	Relever(HorlogeFin);
	FlushRenderingCommands();		// les deux relevés sont faits
	const double ParSeconde = (HorlogeFin.Compteur - HorlogeDebut.Compteur) / FMath::Max(HorlogeFin.Secondes - HorlogeDebut.Secondes, 1e-6);
	L->SetNumberField(TEXT("rendu_calcul_ms"), Total.Num() && ParSeconde > 0 ? 1000 * (HorlogeFin.Fil - HorlogeDebut.Fil) / ParSeconde / Total.Num() : 0);
	L->SetNumberField(TEXT("rhi_ms"), Centile(RHI, 0.5));
	Lignes.Add(MakeShared<FJsonValueObject>(L));
	FScreenshotRequest::RequestScreenshot(Dossier / FString::Printf(TEXT("vue_%d.png"), Etape), false, false);
	Total.Reset();
	GPU.Reset();
	Jeu.Reset();
	Rendu.Reset();
	RHI.Reset();
	++Etape;
	Temps = -0.5;
	bPlace = false;
}

/** Après les vues : l'interface, la fiche d'un bâtiment survolé, la provenance, puis la vue à pied. */
void ATahitiControle::Ecrans()
{
	const int32 Ecran = Etape - Vues.Num();
	if (!bEcrans || Ecran >= 4)
	{
		int32 X = 0, Y = 0;
		Controleur->GetViewportSize(X, Y);
		Sortie->SetNumberField(TEXT("largeur"), X);
		Sortie->SetNumberField(TEXT("hauteur"), Y);
		Sortie->SetStringField(TEXT("carte"), GRHIAdapterName);
		const IConsoleVariable* Echelle = IConsoleManager::Get().FindConsoleVariable(TEXT("r.ScreenPercentage"));
		Sortie->SetNumberField(TEXT("pourcentage_interne"), Echelle ? Echelle->GetFloat() : 0);
		Sortie->SetArrayField(TEXT("vues"), Lignes);
		const TSharedRef<FJsonObject> H = MakeShared<FJsonObject>();		// tout à zéro avec -SansHabillage
		const TActorIterator<ATahitiHabillage> Habillage(GetWorld());
		H->SetNumberField(TEXT("composants"), Habillage ? Habillage->Composants : 0);
		H->SetNumberField(TEXT("instances"), Habillage ? Habillage->Nombre : 0);
		H->SetNumberField(TEXT("chargement_s"), Habillage ? Habillage->Chargement : 0);
		Sortie->SetObjectField(TEXT("habillage"), H);
		Finir(TEXT("mesure.json"));
		return;
	}
	if (!bPlace)
	{
		bPlace = true;
		switch (Ecran)
		{
		case 0:
			GetWorld()->GetGameViewport()->AddViewportWidgetContent(SNew(STahitiInterface, Controleur));
			Controleur->Aller(ATahitiControleur::Vues()[1], 0);
			break;
		case 1:
			Survol();
			break;
		case 2:
			Controleur->FermerFiche();
			Controleur->MontrerProvenance(true);
			break;
		default:
			Controleur->MontrerProvenance(false);
			Controleur->Basculer();
		}
	}
	if (Temps < Chauffe)
	{
		return;
	}
	FScreenshotRequest::RequestScreenshot(Dossier / FString::Printf(TEXT("ecran_%d.png"), Ecran), true, false);
	++Etape;
	Temps = -0.5;
	bPlace = false;
}

/** Ouvre la fiche du premier bâtiment connu, en balayant l'image depuis le centre, comme le ferait le curseur. */
void ATahitiControle::Survol()
{
	int32 X = 0, Y = 0;
	Controleur->GetViewportSize(X, Y);
	for (int32 I = 0; I < 2000; ++I)
	{
		const double Angle = 2.4 * I, Distance = 8 * FMath::Sqrt(double(I));
		FVector Origine, Rayon;
		if (Controleur->DeprojectScreenPositionToWorld(X * .5 + FMath::Cos(Angle) * Distance, Y * .5 + FMath::Sin(Angle) * Distance, Origine, Rayon))
		{
			Controleur->Survoler(Origine, Rayon);
			if (Controleur->Survole())
			{
				Controleur->BatimentChoisi = Controleur->Survole();
				return;
			}
		}
	}
}

void ATahitiControle::Finir(const TCHAR* Fichier)
{
	FString Texte;
	FJsonSerializer::Serialize(Sortie.ToSharedRef(), TJsonWriterFactory<>::Create(&Texte));
	FFileHelper::SaveStringToFile(Texte, *(Dossier / Fichier), FFileHelper::EEncodingOptions::ForceUTF8WithoutBOM);
	SetActorTickEnabled(false);
	FPlatformMisc::RequestExit(false);
}
