"""Compile l'application Unreal, importe les données et produit le .exe. À lancer hors d'Unreal.

Usage : python scripts/63_construire.py compiler            le code C++
        python scripts/63_construire.py importer [--essai]  tout (--essai : 1 km²), une demi-heure
        python scripts/63_construire.py importer --etapes=sol,mer,ciel    seulement ces étapes (terrain et bati : seulement les tuiles qui ont changé)
        python scripts/63_construire.py exe [dossier]       le .exe, dans G:\\Tahiti3D\\ue par défaut
        python scripts/63_construire.py exe [dossier] --mesure   en plus, un .exe Development qui tient un journal, pour mesurer : dans G:\\Tahiti3D\\ue\\mesure
Le détail s'enregistre dans G:\\Tahiti3D\\ue\\journaux.
"""
import json
import os
import shutil
import struct
import subprocess
import sys
import time
import winreg
from pathlib import Path

from commun import PROJET_UE, RACINE

PROJET = PROJET_UE / "Tahiti3D.uproject"
UE = Path(os.environ.get("TAHITI_UE") or r"G:\Tahiti3D\ue")
VERSION = "5.9"
# Sinon Unreal et son compilateur (jusqu'à 40 Go) remplissent C:
CACHE = {"UE-LocalDataCachePath": os.environ.get("UE-LocalDataCachePath") or r"G:\Tahiti3D\DDC", "UBA_ROOT": r"G:\Tahiti3D\DDC\compilateur"}


def moteur():
    """Dossier Engine. Le nouveau lanceur Epic l'inscrit dans le registre, l'ancien dans une liste."""
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, r"SOFTWARE\Epic Games\Unreal Engine\Builds") as c:
            return Path(winreg.QueryValueEx(c, VERSION)[0]) / "Engine"
    except OSError:
        pass
    liste = Path(os.environ["PROGRAMDATA"]) / "Epic" / "UnrealEngineLauncher" / "LauncherInstalled.dat"
    if liste.exists():
        for i in json.loads(liste.read_text(encoding="utf-8"))["InstallationList"]:
            if i["AppName"] == f"UE_{VERSION}":
                return Path(i["InstallLocation"]) / "Engine"
    sys.exit(f"Unreal {VERSION} n'est pas installé.")


def lancer(nom, commande, env=None):
    journal = UE / "journaux" / f"{nom}.log"
    journal.parent.mkdir(parents=True, exist_ok=True)
    t = time.time()
    with open(journal, "w", encoding="utf-8") as j:
        code = subprocess.run([str(c) for c in commande], stdout=j, stderr=subprocess.STDOUT, env=os.environ | CACHE | (env or {})).returncode
    print(f"{nom} : {'fait' if code == 0 else f'code {code}'} en {(time.time() - t) / 60:.1f} min. Détail : {journal}", flush=True)
    return code, journal.read_text(encoding="utf-8", errors="replace").splitlines()


def erreurs(lignes, mots):
    r = list(dict.fromkeys(l.strip() for l in lignes if any(m in l for m in mots)))
    print("\n".join(r[:40]))


def compiler():
    code, l = lancer("compiler", [moteur() / "Build" / "BatchFiles" / "Build.bat", "Tahiti3DEditor", "Win64", "Development",
                                  f"-Project={PROJET}", "-WaitMutex", "-NoHotReload"])
    if code:
        erreurs(l, (": error", "error:", "fatal error", "ERROR:", "Unable to"))
    return code


def importer(essai, etapes):
    # Effacé avant de lancer Unreal, qui sinon recharge et recompile tout l'ancien contenu pour le supprimer.
    if not etapes:
        shutil.rmtree(PROJET_UE / "Content" / "Tahiti", ignore_errors=True)
    _, l = lancer("importer", [moteur() / "Binaries" / "Win64" / "UnrealEditor-Cmd.exe", PROJET, "-run=pythonscript",
                               f"-script={(RACINE / 'scripts' / '61_importer_unreal.py').as_posix()}", "-unattended", "-nosplash", "-stdout",
                               "-FullStdOutLogOutput", "-AllowCommandletRendering"], {"TAHITI_ESSAI": str(int(essai)), "TAHITI_ETAPES": etapes, "PYTHONUTF8": "1"})
    # Le code de retour d'Unreal n'est pas fiable : seule la ligne finale du script fait foi.
    print("\n".join(x[x.index("TAHITI "):] for x in l if "TAHITI " in x))
    if any("TAHITI TERMINE" in x for x in l) and not any("Failed to compile Material" in x for x in l):
        return 0
    erreurs(l, ("LogPython: Error", "Error:", "Fatal", "Failed to compile Material"))
    return 1


def modeles_oublies():
    """Modèles que les tables instances_*.bin demandent, absents du projet ou d'un dossier que rien ne fait entrer dans le .exe : l'application ne dirait rien."""
    ini = (PROJET_UE / "Config" / "DefaultGame.ini").read_text(encoding="utf-8").lower()
    r = set()
    for f in (PROJET_UE / "Content" / "Donnees").glob("instances_*.bin"):
        d = f.read_bytes()
        for k in range(struct.unpack_from("<I", d, 8)[0]):
            m = d[12 + 68 * k:76 + 68 * k].split(b"\0")[0].decode("ascii")
            if f'directoriestoalwayscook=(path="/game/tahiti/{m.split("/")[0].lower()}")' not in ini:
                r.add(f"{f.name} : dossier {m.split('/')[0]} absent de DirectoriesToAlwaysCook (unreal/Config/DefaultGame.ini)")
            elif not (PROJET_UE / "Content" / "Tahiti" / f"{m}.uasset").exists():
                r.add(f"{f.name} : {m} pas importé")
    return sorted(r)


def exe(dossier, mesure=False):
    """mesure : le .exe de mesure, à côté du vrai et sans y toucher (dossier, dossier d'étape, journal et binaire à lui)."""
    if oublis := modeles_oublies():
        sys.exit("Construction refusée, des modèles manqueraient dans le .exe :\n" + "\n".join(oublis))
    code, l = lancer("exe_mesure" if mesure else "exe", [moteur() / "Build" / "BatchFiles" / "RunUAT.bat", "BuildCookRun", f"-project={PROJET}", "-noP4", "-utf8output",
                             "-platform=Win64", f"-clientconfig={'Development' if mesure else 'Shipping'}", "-build", "-cook", "-stage", "-pak", "-iostore", "-compressed", "-prereqs",
                             "-archive", f"-archivedirectory={dossier}", f"-stagingdirectory={UE / ('etape_mesure' if mesure else 'etape')}", "-unattended", "-nodebuginfo"])
    if code:
        erreurs(l, (": error", "Error:", "ERROR:", "AutomationTool exiting"))
        return code
    for f in Path(dossier).rglob("*.exe"):
        print(f, f"{f.stat().st_size / 1e6:.0f} Mo")
    print(f"Total : {sum(f.stat().st_size for f in Path(dossier).rglob('*') if f.is_file()) / 1e9:.2f} Go")
    return 0


if __name__ == "__main__":
    a = [x for x in sys.argv[1:] if not x.startswith("--")]
    if not a or a[0] not in ("compiler", "importer", "exe"):
        sys.exit(__doc__)
    sys.exit(compiler() if a[0] == "compiler" else importer("--essai" in sys.argv, next((x[9:] for x in sys.argv if x.startswith("--etapes=")), "")) if a[0] == "importer" else exe(a[1] if len(a) > 1 else UE / ("mesure" if "--mesure" in sys.argv else "phase2"), "--mesure" in sys.argv))
