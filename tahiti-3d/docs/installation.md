# Installation sur le PC Windows

## État du PC, relevé le 23/12/2026

Windows 10 Famille 22H2, i7-7700, 32 Go de RAM, RTX 4080 Super. `G:` est un SSD NVMe local en NTFS. Étapes 1 à 4 faites.
Le rapport détaillé (`docs/rapports/pc.md`) reste hors du dépôt, qui est public.

## Tout sur `G:`

| Quoi | Où | Place à prévoir |
|---|---|---|
| Dépôt et scripts | `G:\Tahiti3D\depot` | < 1 Go |
| Données brutes et calculées | `G:\Tahiti3D\data` (réglé d'avance dans les scripts) | 9,5 Go pour le pilote (mesuré), environ 35 Go pour toute l'île (estimé) |
| Moteur Unreal | `G:\Epic Games\UE_5.9` | 31 Go (mesuré, sans Android, iOS, Linux ni symboles) |
| Outils C++ de Microsoft | `G:\Tahiti3D\VS2022` | 4,4 Go, plus 3,8 Go imposés sur `C:` (catalogue de Microsoft) |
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
| **Unreal Engine** | **5.9** | Dossier `G:\Epic Games`. Options : décocher Android, iOS, Linux et les symboles de débogage |
| **Visual Studio Build Tools 2022** | 17.14 | Commande ci-dessous. MSVC 14.44 et SDK Windows 10.0.26100, demandés par la 5.9 |
| Pilote NVIDIA | dernier, « Studio » de préférence | |
| Git et Git LFS | dernières | puis `git lfs install` |
| Python | 3.12 | pour les scripts de données, séparé de celui d'Unreal |

Les outils C++ s'installent à côté d'un Visual Studio existant, sans le modifier. Télécharger `vs_BuildTools.exe` (version 17) chez Microsoft, puis :

```powershell
Start-Process 'G:\Tahiti3D\outils\vs\vs_BuildTools.exe' '--installPath G:\Tahiti3D\VS2022 --nocache --add Microsoft.VisualStudio.Workload.VCTools --add Microsoft.VisualStudio.Component.VC.Tools.x86.x64 --add Microsoft.VisualStudio.Component.VC.14.44.17.14.x86.x64 --add Microsoft.VisualStudio.Component.Windows11SDK.26100 --add Microsoft.Net.Component.4.8.SDK --add Microsoft.Net.Component.4.8.TargetingPack'
```

**Pourquoi la 5.9 et pas la 5.8, prévue au départ ?** C'est elle qui a été installée. La phase 1 n'utilise ni DLSS ni Cesium, les deux raisons
d'attendre. Tout le contenu Unreal se refait par script : revenir à la 5.8 resterait simple.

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
qui étaient déjà là. 10 Go de mémoire et 15 Go de disque au plus fort.

Sur le PC, le même jour : 21 minutes de téléchargement (7,2 Go) puis 24 minutes de calcul, dont 18 pour le relief. Résultats identiques.

### 5. Construire l'application

```powershell
G:\Tahiti3D\venv\Scripts\python scripts\60_preparer_unreal.py
```

```powershell
G:\Tahiti3D\venv\Scripts\python scripts\63_construire.py compiler
```

```powershell
G:\Tahiti3D\venv\Scripts\python scripts\63_construire.py importer
```

```powershell
G:\Tahiti3D\venv\Scripts\python scripts\63_construire.py exe
```

Durées sur le PC, le 23/12/2026 : 2 minutes pour compiler, 26 pour importer les 529 tuiles, 40 pour le premier .exe, dont l'essentiel à préparer
les shaders, gardés ensuite dans le cache : 2 à 10 minutes pour les suivants (3,5 minutes et 1,6 Go pour celui de la phase 2). Pour ne refaire que la photo du sol, la mer et la lumière, en quelques minutes : `63_construire.py importer --etapes=sol,mer,ciel`.

**Avant chaque publication**, vérifier que `unreal/Config/DefaultEngine.ini` ne contient pas de ligne `SecurityToken` : le module Android d'Unreal
en écrit une tout seul. Il est désactivé dans le projet.

Le .exe sort dans `G:\Tahiti3D\ue\phase2`, les journaux dans `G:\Tahiti3D\ue\journaux`.

### 6. Continuer avec Claude Code sur le PC

Le projet a besoin de l'éditeur Unreal, donc d'une session de Claude Code **sous Windows** : dans l'application Claude pour ordinateur, ouvrir
le dossier `G:\Tahiti3D\depot\tahiti-3d`, puis demander « Reprends et continue ». Elle relira `CLAUDE.md` et le journal, et pourra lancer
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
