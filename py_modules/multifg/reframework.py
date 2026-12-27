"""REFramework non-VR pour les profils RE Engine pris en charge."""
import re
import json
import os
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
# Offline copy of tests/run/games.json at BUILD.
BUNDLED = {
    "883710": "re2.exe",
    "952060": "re3.exe",
    "2050650": "re4.exe",
    "418370": "re7.exe",
    "1196590": "re8.exe",
    "3764200": "re9.exe",
    "601150": "devilmaycry5.exe",
    "1364780": "streetfighter6.exe",
    "1446780": "monsterhunterrise.exe",
    "2246340": "monsterhunterwilds.exe",
    "2852190": "monster_hunter_stories_3_twisted_reflection.exe",
    "2054970": "dd2.exe",
    "3357650": "pragmata.exe",
    "2510710": "kunitsugami.exe",
    "1375400": "makaimura_gg_re.exe",
    "2187220": "gs456.exe",
    "3046600": "onimusha2.exe",
    "2527390": "drdr.exe",
    "2638890": "onimushawots.exe",
    "3500390": "megaman_starforce_legacy_collection.exe"
}
# These entries guard against upstream identity changes during validation only.
PROTECTED_IDS = frozenset((RISE,"2246340","2054970","601150","3357650",
                       "883710","952060","2050650","418370","1196590","3764200"))


def validate(rows, previous=BUNDLED):
    if not isinstance(rows,list) or not 1<=len(rows)<=1024:
        raise ValueError("Format du catalogue REFramework invalide.")
    games = {}
    seen = set()
    for row in rows:
        app = row.get("appid") if isinstance(row,dict) else None
        exe = row.get("exe") if isinstance(row,dict) else None
        if (type(app) is not int or not 0<app<2**31 or not isinstance(exe,str)
                or not re.fullmatch(r"[a-zA-Z0-9_][a-zA-Z0-9_ .&'()-]{0,150}\.exe",exe,re.I)
                or ".." in exe or exe.casefold() in {"game.exe","launcher.exe","setup.exe"}
                or str(app) in games or exe.casefold() in seen):
            raise ValueError("Identifiant ou exécutable REFramework invalide ou ambigu.")
        games[str(app)] = exe.casefold()
        seen.add(exe.casefold())
    if (any(games.get(app)!=BUNDLED[app] for app in PROTECTED_IDS) or
            any(len(games.keys() & known.keys())*10 < len(known)*9 for known in (previous,BUNDLED))):
        raise ValueError("Catalogue REFramework incomplet ou incompatible avec les profils automatiques.")
    return games


def fetch_catalog(build, previous):
    if not version(build):
        raise ValueError("Révision REFramework invalide.")
    commit = build.rsplit("-",1)[1]
    url = f"https://raw.githubusercontent.com/praydog/REFramework/{commit}/tests/run/games.json"
    try:
        raw = subprocess.check_output(["curl","-q","-fsSL","--proto","=https","--max-filesize","524288",
                                       "--max-time","25",url],env=amd._env(),timeout=30)
        rows = json.loads(raw)["games"]
    except (OSError,ValueError,TypeError,KeyError,subprocess.SubprocessError) as exc:
        raise ValueError("Catalogue REFramework indisponible. Version précédente conservée.") from exc
    return validate(rows,previous)


def catalogue(cache):
    if cache is not None:
        try:
            meta = metadata(cache)
            if meta and (cache/(meta["build"]+".dll")).is_file():
                return validate(meta["games"])
        except (ValueError,KeyError,OSError):
            pass
    return BUNDLED


def plan(app, exe="", cache=None):
    games = catalogue(cache)
    key = str(app)
    if key not in games and exe:
        key = next((k for k,v in games.items() if v==exe.casefold()),"")
    if key not in games:
        return ""
    return "rise" if key==RISE else "standard"


def incompatible_branch(app, branch):
    return str(app) in ("883710","952060","418370") and "non-rt" in branch.casefold()


def filename(mode):
    return {"standard":"dinput8.dll","rise":"ReShade64.dll"}.get(mode)


TAG = r"nightly-([0-9]{4,8})-[a-f0-9]{40}"


def version(build):
    match = re.fullmatch(TAG,build or "")
    return "r"+str(int(match[1])) if match else ""


def metadata(cache):
    try:
        path = cache/"current.json"
        if path.is_symlink() or path.stat().st_size>524288:
            return None
        meta = json.loads(path.read_text(encoding="utf8"))
        if version(meta["build"]) and re.fullmatch("[a-f0-9]{64}",meta["sha"]):
            return meta
    except (OSError,ValueError,TypeError,KeyError):
        pass
    return None


def active(cache):
    meta = metadata(cache)
    return (meta["build"],meta["sha"]) if meta else (BUILD,DLL)


def write_metadata(path,build,sha,games):
    rows = [dict(appid=int(app),exe=exe) for app,exe in games.items()]
    path.write_text(json.dumps(dict(build=build,sha=sha,games=rows)),encoding="utf8")


def bootstrap(cache):
    # The legacy pinned download had no manifest. Migrate it locally once.
    dest = cache/"current.json"
    dll = cache/(BUILD+".dll")
    if cache.is_symlink() or dest.is_symlink() or not dll.is_file() or dll.is_symlink():
        return
    if dest.exists():
        meta = metadata(cache)
        if not meta or meta["build"]!=BUILD or "games" in meta or meta["sha"]!=DLL:
            return
    if amd.sha256_file(dll)!=DLL:
        return
    with tempfile.TemporaryDirectory(dir=cache) as tmp:
        path = Path(tmp)/"current.json"
        write_metadata(path,BUILD,DLL,BUNDLED)
        path.replace(dest)


def installed(cache):
    if cache.is_symlink():
        return ""
    build,sha = active(cache)
    dll = cache/(build+".dll")
    try:
        if (not dll.is_symlink() and dll.is_file() and 1_000_000 <= dll.stat().st_size <= 96*1024*1024
                and amd.digest(dll)==sha):
            return version(build)
    except OSError:
        pass
    return ""


def damaged_version(cache):
    """Called only when no usable installation was found."""
    if cache.is_symlink():
        return ""
    meta = metadata(cache)
    if meta:
        return version(meta["build"])
    return version(BUILD) if (cache/(BUILD+".dll")).is_file() else ""


def publish_new(source,dest):
    # Windows rename refuses an existing target. POSIX rename would overwrite it.
    if os.name=="nt":
        source.rename(dest)
    else:
        os.link(source,dest)
        source.unlink()


def install(archive, cache, asset, *, pinned=False):
    build = asset["build"]
    if not version(build) or version(build)!=asset["version"] or amd.sha256_file(archive)!=asset["sha"]:
        raise ValueError("Archive REFramework invalide.")
    if cache.is_symlink() or (cache/"current.json").is_symlink():
        raise ValueError("Cache REFramework redirigé. Installation annulée.")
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
        games = BUNDLED if pinned and build==BUILD else fetch_catalog(build,catalogue(cache))
        meta = Path(tmp)/"current.json"
        write_metadata(meta,build,sha,games)
        previous,old_sha = active(cache)
        dest = cache/(build+".dll")
        if (dest.is_symlink() or (dest.exists() and not dest.is_file())
                or (previous==build and sha!=old_sha)):
            raise ValueError("Conflit de version REFramework. Installation annulée.")
        # Only repair the active build when the verified archive matches its manifest.
        backup = None
        if dest.exists() and amd.sha256_file(dest)!=sha:
            if previous!=build:
                raise ValueError("Conflit de version REFramework. Installation annulée.")
            backup = Path(tempfile.mkdtemp(prefix="recovery-",dir=cache))/dest.name
            dest.rename(backup)
        created = None
        try:
            if backup or not dest.exists():
                identity = out.stat()
                publish_new(out,dest)
                created = identity
            if dest.is_symlink() or amd.sha256_file(dest)!=sha:
                raise ValueError("DLL REFramework modifiée pendant l’installation.")
            meta.replace(cache/"current.json")
        except (OSError,ValueError):
            if created and not dest.is_symlink() and dest.is_file() and os.path.samestat(created,dest.stat()) and amd.sha256_file(dest)==sha:
                dest.unlink(missing_ok=True)
            if backup and not dest.exists() and not dest.is_symlink():
                publish_new(backup,dest)
                backup.parent.rmdir()
            raise
        if previous!=build:
            try:
                old = cache/(previous+".dll")
                if not old.is_symlink() and old.is_file() and amd.sha256_file(old)==old_sha:
                    old.unlink()
            except OSError:
                pass


def download(cache):
    if cache.is_symlink():
        raise ValueError("Cache REFramework redirigé.")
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
            install(archive,cache,dict(build=BUILD,version=version(BUILD),sha=ARCHIVE),pinned=True)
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
        ini = staged/"OptiScaler.ini"
        text = ini.read_text(encoding="utf-8-sig")
        integrated = re.search(r"(?mi)^UseFakenvapi=true$",text) and re.search(r"(?mi)^Fsr4GpuSupport=4$",text)
        if not integrated and not (staged/"OptiScaler/fakenvapi.dll").is_file():
            raise ValueError("Rise requiert fakenvapi.dll dans OptiScaler.")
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
