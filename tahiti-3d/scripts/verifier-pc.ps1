# Diagnostic du PC pour Tahiti 3D. Lecture seule : n'installe et ne modifie rien.
# Usage, dans PowerShell, depuis le dossier du projet :
#   powershell -ExecutionPolicy Bypass -File scripts\verifier-pc.ps1
# Le resultat s'affiche et s'enregistre dans docs\rapports\pc.md
# (ASCII volontaire : Windows PowerShell 5.1 lit mal l'UTF-8 sans BOM)

$ErrorActionPreference = 'SilentlyContinue'
$l = New-Object System.Collections.Generic.List[string]
function Ligne($nom, $valeur) { if (-not $valeur) { $valeur = 'ABSENT' }; $l.Add("| $nom | $valeur |") }
function Version($cmd, $arg = '--version') {
  if (Get-Command $cmd) { (& $cmd $arg 2>&1 | Select-Object -First 1).ToString().Trim() }
}

$l.Add('# Etat du PC'); $l.Add(''); $l.Add("Releve du $(Get-Date -Format 'yyyy-MM-dd HH:mm')"); $l.Add('')
$l.Add('| Element | Constat |'); $l.Add('|---|---|')

$os = Get-CimInstance Win32_OperatingSystem
Ligne 'Windows' "$($os.Caption) build $($os.BuildNumber)"
Ligne 'Processeur' "$((Get-CimInstance Win32_Processor | Select-Object -First 1).Name)"
Ligne 'Memoire' "$([math]::Round((Get-CimInstance Win32_ComputerSystem).TotalPhysicalMemory/1GB)) Go"
if (Get-Command nvidia-smi) {
  Ligne 'Carte graphique' "$(nvidia-smi --query-gpu=name,driver_version,memory.total --format=csv,noheader | Select-Object -First 1)"
} else { Ligne 'Carte graphique' "$((Get-CimInstance Win32_VideoController).Name -join ', ') (nvidia-smi absent)" }

foreach ($d in Get-Volume | Where-Object { $_.DriveLetter -and $_.DriveType -eq 'Fixed' }) {
  $type = (Get-Partition -DriveLetter $d.DriveLetter | Get-Disk | Get-PhysicalDisk).MediaType
  Ligne "Disque $($d.DriveLetter):" "$([math]::Round($d.SizeRemaining/1GB)) Go libres sur $([math]::Round($d.Size/1GB)) ($type)"
}

# Unreal : le lanceur Epic declare ses moteurs dans ce fichier.
$dat = "$env:ProgramData\Epic\UnrealEngineLauncher\LauncherInstalled.dat"
$ue = @()
if (Test-Path $dat) {
  $ue = (Get-Content $dat -Raw | ConvertFrom-Json).InstallationList |
    Where-Object { $_.AppName -like 'UE_*' } | ForEach-Object { "$($_.AppName) dans $($_.InstallLocation)" }
}
Ligne 'Unreal Engine' ($ue -join '<br>')
Ligne 'Lanceur Epic' "$(if (Test-Path $dat) { 'installe' })"

# Visual Studio et les composants C++ necessaires a la compilation.
$vsw = "${env:ProgramFiles(x86)}\Microsoft Visual Studio\Installer\vswhere.exe"
if (Test-Path $vsw) {
  Ligne 'Visual Studio' ((& $vsw -all -products * -format json | ConvertFrom-Json | ForEach-Object { "$($_.displayName) $($_.installationVersion)" }) -join '<br>')
  Ligne 'Outils C++ x64' "$(& $vsw -latest -products * -requires Microsoft.VisualStudio.Component.VC.Tools.x86.x64 -property installationPath)"
  $msvc = & $vsw -all -products * -property installationPath | ForEach-Object { Get-ChildItem "$_\VC\Tools\MSVC" -Directory } | ForEach-Object Name
  Ligne 'Versions MSVC' ($msvc -join ', ')
} else { Ligne 'Visual Studio' $null }
Ligne 'SDK Windows' ((Get-ChildItem "${env:ProgramFiles(x86)}\Windows Kits\10\Include" -Directory | ForEach-Object Name) -join ', ')

Ligne 'Git' (Version git)
Ligne 'Git LFS' (Version 'git-lfs')
Ligne 'Python (Windows)' (Version python)
Ligne 'Node' (Version node)
# wsl.exe repond en UTF-16 : on retire les caracteres nuls.
if (Get-Command wsl) { Ligne 'WSL' (((wsl -l -v 2>&1) -join ' ; ') -replace "`0", '' -replace '\s+', ' ') } else { Ligne 'WSL' $null }
Ligne 'Chemins longs' "$(if ((Get-ItemProperty 'HKLM:\SYSTEM\CurrentControlSet\Control\FileSystem').LongPathsEnabled -eq 1) { 'actives' } else { 'desactives (a activer)' })"

$sortie = Join-Path $PSScriptRoot '..\docs\rapports\pc.md'
New-Item -ItemType Directory -Force (Split-Path $sortie) | Out-Null
$l | Set-Content -Encoding UTF8 $sortie
$l
