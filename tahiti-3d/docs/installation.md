# Installation sur le PC Windows

## État du PC : à relever

Cette session a tourné dans le cloud, sans accès à ton PC. **Je ne sais donc pas ce qui y est installé.** Un script de lecture seule le
relève en quelques secondes (étape 1). Son résultat dira quelles étapes ci-dessous sont déjà faites.

Seul état connu, d'après ton brief : RTX 4080 Super, 32 Go de RAM, WSL2 Ubuntu. C'est le niveau recommandé par Epic ; ferme les autres
logiciels pendant les grosses constructions.

## Tout sur `G:`

| Quoi | Où | Place à prévoir |
|---|---|---|
| Dépôt et scripts | `G:\Tahiti3D\depot` | < 1 Go |
| Données brutes et calculées | `G:\Tahiti3D\data` (réglé d'avance dans les scripts) | 9 Go pour le pilote (mesuré), environ 35 Go pour toute l'île (estimé) |
| Moteur Unreal | `G:\Epic\UE_5.8` | 60 à 115 Go (retours d'utilisateurs) |
| Projet Unreal et .exe | `G:\Tahiti3D\ue` | 50 à 100 Go (estimé) |
| Cache de calcul d'Unreal (DDC) | `G:\Tahiti3D\DDC` | 20 à 60 Go (estimé) |
| Cache Fab / Vault | `G:\Epic\Vault` | selon les achats |

**Il faut 300 Go libres sur `G:`, 500 pour être à l'aise.** Une partie de Visual Studio et du SDK Windows va sur `C:` quoi qu'on fasse : c'est imposé
par Microsoft.

**Attention, `G:` est souvent la lettre de Google Drive pour ordinateur.** Dans ce cas il ne convient pas : Unreal y serait inutilisable. Le script
de l'étape 1 le vérifie, et contrôle aussi le format (NTFS), le type de disque (SSD conseillé) et la place libre.

## Étapes

Commandes à lancer dans PowerShell.

### 1. Récupérer le projet et lancer le diagnostic

Si `git --version` ne répond pas, l'installer puis rouvrir PowerShell :

```powershell
winget install --id Git.Git -e
```

```powershell
git clone -b claude/confident-hawking-b7ww49 https://github.com/DimitriMorgan/jobboard.git G:\Tahiti3D\depot
```

```powershell
cd G:\Tahiti3D\depot\tahiti-3d
```

```powershell
powershell -ExecutionPolicy Bypass -File scripts\verifier-pc.ps1
```

Le script ne fait que lire. Le résultat s'affiche et s'enregistre dans `docs\rapports\pc.md`. **Envoie-le-moi avant d'installer la suite** :
si `G:` ne convient pas, tout le reste change.

### 2. Placer le cache d'Unreal sur `G:`

À faire **avant** la première ouverture du moteur, qui sinon remplit `C:`.

```powershell
[Environment]::SetEnvironmentVariable('UE-LocalDataCachePath', 'G:\Tahiti3D\DDC', 'User')
```

### 3. Installer les outils

| Outil | Version | Réglage important |
|---|---|---|
| Epic Games Launcher | dernière | Paramètres : dossier du Vault sur `G:\Epic\Vault` |
| **Unreal Engine** | **5.8, dernier correctif** | Dossier `G:\Epic`. Options : décocher Android, iOS, Linux et les symboles de débogage |
| **Visual Studio 2022 Community** | 17.14 | Charges « Développement Desktop en C++ » et « Développement de jeux en C++ » ; MSVC 14.44 ; SDK Windows 10.0.22621 ou plus. Choisir `G:` partout où c'est proposé |
| Pilote NVIDIA | dernier, « Studio » de préférence | |
| Git et Git LFS | dernières | puis `git lfs install` |
| Python | 3.12 | pour les scripts de données, séparé de celui d'Unreal |

**Pourquoi la 5.8 et pas la 5.9 ?** La 5.9 est sortie le 10 décembre 2026. D'après les annonces lues, DLSS n'y est qu'en bêta et Cesium ne l'annonce pas encore.
Nos données ne dépendent pas du moteur : on pourra changer de version à la fin de la phase 1.

### 4. Calculer les données

À lancer pendant que le moteur se télécharge. Depuis `G:\Tahiti3D\depot\tahiti-3d` :

```powershell
python -m venv G:\Tahiti3D\venv
```

```powershell
G:\Tahiti3D\venv\Scripts\python -m pip install --no-cache-dir -r requirements.txt
```

```powershell
G:\Tahiti3D\venv\Scripts\python scripts\tout.py
```

La dernière commande fait tout : téléchargement (environ 7 Go), relief, bâtiments, mesure de la précision, aperçu. Tout s'écrit dans
`G:\Tahiti3D\data`. Si une étape échoue, elle affiche l'erreur et la commande pour reprendre. Ni Docker ni GDAL ne sont nécessaires.

Essai complet du 23/12/2026 dans un dossier neuf, sous Linux avec Python 3.12 : 19 minutes, plus le téléchargement des 7 Go de fichiers bruts,
qui étaient déjà là. 10 Go de mémoire et 15 Go de disque au plus fort. Jamais essayé sous Windows.

### 5. Vérifier la chaîne avec un projet vide

1. Epic Games Launcher > Unreal Engine 5.8 > Lancer.
2. *Games* > *Blank* > **C++**, *Desktop*, *Maximum*, sans *Starter Content*. Dossier `G:\Tahiti3D\ue`, nom `Tahiti3D`.
3. Laisser compiler les shaders (plusieurs minutes la première fois).
4. *Platforms* > *Windows* > *Package Project*. Un .exe doit sortir et s'ouvrir.

Si cette étape échoue, on la répare avant d'ajouter la moindre donnée. Je te guiderai pour les plugins en phase 1.

### 6. Continuer avec Claude Code sur le PC

La phase 1 a besoin de l'éditeur Unreal, donc d'une session de Claude Code **sous Windows** : dans l'application Claude pour ordinateur, ouvrir
le dossier `G:\Tahiti3D\depot\tahiti-3d`, puis demander « Continue la phase 1 ». Elle relira `CLAUDE.md` et le journal, et pourra lancer
elle-même les étapes 2 et 4. Le branchement direct à l'éditeur (serveur MCP d'Epic) est décrit dans [`recherche/unreal.md`](recherche/unreal.md), section 3.3.

## Clés et comptes

| Compte | Gratuit | Pour quoi | Où |
|---|---|---|---|
| Epic Games | oui | Moteur, Fab | epicgames.com |
| **Mapillary** | oui | Photos de rue de l'intérieur de la ville | mapillary.com, puis `mapillary.com/dashboard/developers` > *Register application* > copier le *Client token* |
| Google Maps Platform | payant à l'usage | Facultatif : comparaison visuelle seulement | console.cloud.google.com |
| SHOM | **inutile** | Le LiDAR est en accès direct | – |

**Ne colle jamais une clé dans le dépôt ni dans une conversation.** Range-la dans une variable d'environnement de Windows :

```powershell
[Environment]::SetEnvironmentVariable('MAPILLARY_TOKEN', (Read-Host 'Jeton Mapillary'), 'User')
```
