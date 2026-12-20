"""REFramework non-VR pour les profils RE Engine pris en charge."""
import re
import json
import shutil
import subprocess
import tempfile
import zipfile
from pathlib import Path

from . import fsr4lite as amd

BUILD = "nightly-01480-d8f215acbb7c69edfe959a8c60730f6910b12e52"
URL = f"https://github.com/praydog/REFramework-nightly/releases/download/{BUILD}/REFramework.zip"
ARCHIVE = "0256d8a31f9a8fc6b31ee295ce12a3f348288d316084dd3a2e9c32cee3de9155"
DLL = "02fbd5fd044106e3bd95449d753f59682976c5173ee257f5a96314a9f9bf865b"
CONFIG = "re2_fw_config.txt"
RISE = "1446780"
GAMES = {
    RISE:"monsterhunterrise.exe", "2246340":"monsterhunterwilds.exe",
    "2054970":"dd2.exe", "601150":"devilmaycry5.exe", "3357650":"pragmata.exe",
    "883710":"re2.exe", "952060":"re3.exe", "2050650":"re4.exe",
    "418370":"re7.exe", "1196590":"re8.exe", "3764200":"re9.exe",
}


def plan(app, exe=""):
    app = str(app)
    if app == RISE or exe.casefold()=="monsterhunterrise.exe":
        return "rise"
    if app in GAMES or exe.casefold() in GAMES.values():
        return "standard"
    return ""


def filename(mode):
    return {"standard":"dinput8.dll","rise":"ReShade64.dll"}.get(mode)


TAG = r"nightly-([0-9]{4,8})-[a-f0-9]{40}"


def version(build):
    match = re.fullmatch(TAG,build or "")
    return "r"+str(int(match[1])) if match else ""


def active(cache):
    try:
        meta = json.loads((cache/"current.json").read_text())
        if version(meta["build"]) and re.fullmatch("[a-f0-9]{64}",meta["sha"]):
            return meta["build"],meta["sha"]
    except (OSError,ValueError,TypeError,KeyError):
        pass
    return BUILD,DLL


def installed(cache):
    build,_ = active(cache)
    dll = cache/(build+".dll")
    return version(build) if dll.is_file() and not dll.is_symlink() and dll.stat().st_size>=1_000_000 else ""


def install(archive, cache, asset):
    build = asset["build"]
    if not version(build) or version(build)!=asset["version"] or amd.sha256_file(archive)!=asset["sha"]:
        raise ValueError("Archive REFramework invalide.")
    cache.mkdir(parents=True,exist_ok=True)
    with tempfile.TemporaryDirectory(dir=cache) as tmp:
        out = Path(tmp)/"dinput8.dll"
        with zipfile.ZipFile(archive) as z:
            files = [f for f in z.infolist() if f.filename=="dinput8.dll"]
            if len(files)!=1 or not 1_000_000 <= files[0].file_size <= 96*1024*1024:
                raise ValueError("DLL REFramework inattendue.")
            with z.open(files[0]) as src, out.open("wb") as dst:
                shutil.copyfileobj(src,dst)
        with out.open("rb") as f:
            header = f.read(64)
            f.seek(int.from_bytes(header[60:64],"little"))
            if header[:2]!=b"MZ" or f.read(6)!=b"PE\0\0\x64\x86":
                raise ValueError("REFramework 64 bits attendu.")
        sha = amd.sha256_file(out)
        if build==BUILD and sha!=DLL:
            raise ValueError("Empreinte REFramework incorrecte.")
        meta = Path(tmp)/"current.json"
        meta.write_text(json.dumps(dict(build=build,sha=sha)))
        previous,_ = active(cache)
        out.replace(cache/(build+".dll"))
        meta.replace(cache/"current.json")
        if previous!=build:
            try:
                (cache/(previous+".dll")).unlink(missing_ok=True)
            except OSError:
                pass


def download(cache):
    cache.mkdir(parents=True,exist_ok=True)
    build,sha = active(cache)
    dll = cache/(build+".dll")
    if dll.is_file() and not dll.is_symlink() and amd.sha256_file(dll)==sha:
        return dll
    if build!=BUILD:
        raise ValueError("Cache REFramework endommagé. Réinstalle le composant.")
    try:
        with tempfile.TemporaryDirectory(dir=cache) as tmp:
            archive = Path(tmp)/"REFramework.zip"
            subprocess.run(["curl","-q","-fsSL","--proto","=https","--max-filesize","33554432",
                            "--max-time","60","-o",str(archive),URL],check=True,env=amd._env(),timeout=65)
            if amd.sha256_file(archive)!=ARCHIVE:
                raise ValueError("Empreinte de l’archive REFramework incorrecte.")
            out = Path(tmp)/"dinput8.dll"
            with zipfile.ZipFile(archive) as z:
                if z.getinfo("dinput8.dll").file_size != 22507008:
                    raise ValueError("Version de REFramework inattendue.")
                with z.open("dinput8.dll") as src, out.open("wb") as dst:
                    shutil.copyfileobj(src,dst)
            if amd.sha256_file(out)!=DLL:
                raise ValueError("Empreinte de REFramework incorrecte.")
            out.replace(dll)
    except (OSError,subprocess.SubprocessError,zipfile.BadZipFile,KeyError) as exc:
        raise ValueError("Téléchargement de REFramework impossible. Réessaie avec une connexion Internet.") from exc
    return dll


def check(folder, old, mode):
    """Only take back the exact DLL we installed. Never replace a user's mod."""
    previous = (old or {}).get("reframework") or {}
    owned = filename(previous.get("mode"))
    entries = {p.name.casefold():p for p in folder.iterdir()}
    managed = []
    if owned:
        path = folder/owned
        if path.is_symlink() or (path.exists() and
                (not path.is_file() or amd.sha256_file(path)!=previous.get("sha"))):
            raise ValueError(f"{owned} a été modifié. Retrait automatique annulé.")
        if path.is_file():
            managed.append(owned)
        cfg = folder/CONFIG
        if (previous.get("config") and cfg.is_file() and not cfg.is_symlink()
                and amd.sha256_file(cfg)==previous["config"]):
            managed.append(CONFIG)
    if mode:
        for name in (["dinput8.dll","reshade64.dll"] if mode=="rise" else ["dinput8.dll"]):
            if name in entries and entries[name].name not in managed:
                raise ValueError(f"{entries[name].name} existe déjà. Aucun mod n’a été remplacé.")
    return tuple(managed)


RISE_KEYS = {"LoadReshade":"true","RestoreComputeSignature":"true","Dxgi":"auto"}


def stage(cache, folder, staged, mode, managed):
    name = filename(mode)
    shutil.copyfile(download(cache),staged/name)
    build,sha = active(cache)
    if amd.sha256_file(staged/name)!=sha:
        raise ValueError("REFramework invalide.")
    info = dict(mode=mode,sha=sha,build=build)
    if mode=="rise":
        if not (staged/"OptiScaler/fakenvapi.dll").is_file():
            raise ValueError("Rise requiert fakenvapi.dll dans OptiScaler.")
        ini = staged/"OptiScaler.ini"
        text = ini.read_text(encoding="utf-8-sig")
        for key,value in RISE_KEYS.items():
            text,n = re.subn(rf"(?mi)^{key}[ \t]*=.*$",f"{key}={value}",text)
            if n!=1:
                raise ValueError(f"OptiScaler incompatible avec Rise ({key}).")
        ini.write_text(text,encoding="utf-8")
    if CONFIG in managed or not any(p.name.casefold()==CONFIG for p in folder.iterdir()):
        text = "REFrameworkConfig_RememberMenuState=true\nREFrameworkConfig_MenuOpen=false\nREFrameworkConfig_MenuKey_V2=121\n"
        if mode=="rise":
            text += "Graphics_UltrawideFix=true\nGraphics_Ultrawide16x10Mode=false\n"
        (staged/CONFIG).write_text(text,encoding="utf-8")
        info["config"] = amd.sha256_file(staged/CONFIG)
    return info


def _replace_key(path, match, value):
    with tempfile.NamedTemporaryFile(dir=path.parent,delete=False) as out:
        out.write(match.string[:match.start(1)]+value+match.string[match.end(1):])
    temp = Path(out.name)
    try:
        shutil.copymode(path,temp)
        temp.replace(path)
    finally:
        temp.unlink(missing_ok=True)


def separate_keys(folder, *, mark=None):
    """Migrate the former F10/Insert pair without changing custom bindings."""
    ini, cfg = folder/"OptiScaler.ini", folder/CONFIG
    if not cfg.is_file() or cfg.is_symlink() or ini.is_symlink():
        return False
    data = cfg.read_bytes()
    key = re.search(rb"(?mi)^REFrameworkConfig_MenuKey_V2[ \t]*=[ \t]*(\d+)[ \t]*(?=\r?$)",data)
    if key and int(key[1]) not in (45,121):
        return False
    shortcut = re.search(rb"(?mi)^ShortcutKey[ \t]*=[ \t]*(auto|0x[0-9a-f]+|\d+)[ \t]*(?=\r?$)",ini.read_bytes())
    if not key:
        if b"REFrameworkConfig_MenuOpen=" not in data:
            return False
        newline = b"\r\n" if b"\r\n" in data else b"\n"
        end = re.search(rb"()\Z",data)
        _replace_key(cfg,end,(b"" if data.endswith(b"\n") else newline)+b"REFrameworkConfig_MenuKey_V2=121"+newline)
    elif int(key[1])==45:
        _replace_key(cfg,key,b"121")
    if mark and (not key or int(key[1])==45):
        mark(cfg)
    if shortcut and shortcut[1].lower() in (b"0x79",b"121"):
        _replace_key(ini,shortcut,b"0x2D")
        if mark:
            mark(ini)
        return True
    return False
