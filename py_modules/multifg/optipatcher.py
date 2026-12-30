"""OptiPatcher for OptiScaler 0.9.x. Local, versioned executable catalogue."""
import json
import os
import tempfile
from functools import lru_cache
import re
import shutil
from pathlib import Path

from . import fsr4lite as amd

CATALOG = json.loads(Path(__file__).with_suffix(".json").read_text(encoding="utf8"))
NAMES = frozenset(CATALOG["executables"]) | {
    f"{key}-{platform}-shipping.exe"
    for key in CATALOG["unreal"] for platform in ("win64","wingdk")
}
FILE = "OptiPatcher.asi"
REL = "plugins/" + FILE
PALWORLD = "1623730"
STAMP = r"\d{4}-\d\d-\d\d \d\d:\d\d:\d\d"


BUNDLED_SHA = "c8fc02b5d0a43cb1c7701d207127b8d303d802b8a3e0c0b4e8e12158233dbd90"
CAT_FILE = "catalog.json"
REVISION = r"[0-9a-f]{40}"
# Skip macro parameters, ambiguous names and games with known restrictions.
SKIP_UE = {"name","game","conansandbox"}
SKIP_EXE = {"goweday-steam.exe","goweday.exe","mafiatheoldcountry.exe","suicidesquad_ktjl.exe",
            "not-crimsondesert.exe","game.exe","launcher.exe","setup.exe"}
SKIP_EXE.update(f"{key}-{platform}-shipping.exe" for key in SKIP_UE for platform in ("win64","wingdk"))


def revision(body):
    matches = re.findall(r"(?m)^\*\*Build commit:\*\*[ \t]*("+REVISION+r")[ \t]*\r?$",body or "")
    if len(matches)!=1:
        raise ValueError("Révision de compilation OptiPatcher introuvable ou ambiguë.")
    return matches[0]


def validate(data, sha, previous=CATALOG):
    if (not isinstance(data,dict) or not isinstance(data.get("commit"),str) or not re.fullmatch(REVISION,data["commit"])
            or data.get("sha256")!=sha):
        raise ValueError("Catalogue OptiPatcher incompatible.")
    for key,pattern,excluded in (("unreal",r"[a-z0-9_][a-z0-9_-]{0,95}",SKIP_UE),
                                 ("executables",r"[a-z0-9_][a-z0-9_ .&'()-]{0,115}\.exe",SKIP_EXE)):
        items = data.get(key)
        if (not isinstance(items,list) or len(items)>4096 or
                any(not isinstance(n,str) or not re.fullmatch(pattern,n) or n in excluded for n in items)):
            raise ValueError("Identifiant OptiPatcher invalide.")
        # Detect a new upstream syntax or a truncated source in either family.
        for reference in (CATALOG,previous):
            if len(set(items).intersection(reference[key]))*10 < len(reference[key])*9:
                raise ValueError("Catalogue OptiPatcher incomplet. Version précédente conservée.")
    return data


def extract(source, commit, sha, previous=CATALOG):
    # Read identifiers as plain data only. Never compile or execute downloaded source.
    text = re.sub(r"(?s)/\*.*?\*/|//[^\n]*","",source)
    keys = {key.casefold() for key in re.findall(r"\bCHECK_UE\(\s*([\w-]+)\s*\)",text)}
    names = {name.casefold() for name in re.findall(r'\bexeName\s*==\s*L?"([^"\n]+\.exe)"',text,re.I)}
    return validate(dict(commit=commit,sha256=sha,unreal=sorted(keys-SKIP_UE),
                         executables=sorted(names-SKIP_EXE)),sha,previous)


@lru_cache(maxsize=3)
def _load(path, sha, identity):
    data = validate(json.loads(path.read_text(encoding="utf8")),sha)
    names = frozenset(data["executables"]) | {
        f"{key}-{platform}-shipping.exe" for key in data["unreal"] for platform in ("win64","wingdk")
    }
    return data,names


def catalogue(cache):
    if cache is not None:
        path = cache/"patcher"/CAT_FILE
        try:
            _,sha = active(cache)
            if sha and not path.is_symlink() and path.is_file():
                stat = path.stat()
                if stat.st_size <= 1024*1024:
                    return _load(path,sha,(stat.st_ino,stat.st_mtime_ns,stat.st_size))
        except (OSError,ValueError,TypeError):
            pass
    return CATALOG,NAMES


def bootstrap(cache):
    # 0.1.41 shipped this exact list separately. No network request on upgrade.
    folder = cache/"patcher"
    dest = folder/CAT_FILE
    if (active(cache)[1]!=BUNDLED_SHA or dest.exists() or dest.is_symlink()
            or amd.sha256_file(folder/FILE)!=BUNDLED_SHA):
        return
    data = dict(CATALOG,commit=CATALOG["source"].rsplit("/",1)[1],sha256=BUNDLED_SHA)
    with tempfile.TemporaryDirectory(dir=folder) as td:
        tmp = Path(td)/CAT_FILE
        tmp.write_text(json.dumps(validate(data,BUNDLED_SHA)),encoding="utf8")
        tmp.replace(dest)


def matches(game, exe, cache=None):
    if not exe or game.get("native") or game.get("ref_mode"):
        return False
    name = exe.name.casefold()
    if name not in catalogue(cache)[1]:
        return False
    if name in ("palworld-win64-shipping.exe","palworld-wingdk-shipping.exe"):
        return bool(game.get("non_steam")) or str(game.get("appid")) == PALWORLD
    return True


def detect(game, candidates, cache=None):
    if not candidates or game.get("native") or game.get("ref_mode"):
        return ""
    from .target import Target
    root = Path(game["install_path"])
    exe = Target().preferred(candidates,root,game["name"])
    return str(exe) if matches(game,exe,cache) else ""


def active(cache):
    root = cache/"patcher"
    try:
        if root.is_symlink() or (root/FILE).is_symlink() or not (root/FILE).is_file():
            return "", ""
        version,sha = (root/"version").read_text().splitlines()
        if re.fullmatch(STAMP,version) and re.fullmatch("[a-f0-9]{64}",sha):
            return version,sha
    except (OSError,ValueError):
        pass
    return "", ""


def prepare(archive, folder, asset, source, previous):
    data = extract(source,asset["commit"],asset["sha"],previous)
    folder.mkdir()
    shutil.copyfile(archive,folder/FILE)
    if amd.sha256_file(folder/FILE)!=asset["sha"]:
        raise ValueError("Empreinte OptiPatcher incorrecte après copie.")
    (folder/CAT_FILE).write_text(json.dumps(data),encoding="utf8")
    (folder/"version").write_text(asset["version"]+"\n"+asset["sha"]+"\n")


def publish(folder, dest):
    if dest.is_symlink():
        raise ValueError("Dossier OptiPatcher inattendu.")
    if not dest.exists():
        folder.rename(dest)
        return
    if not dest.is_dir() or any(p.name not in (FILE,"version",CAT_FILE) or
                                p.is_symlink() or not p.is_file() for p in dest.iterdir()):
        raise ValueError("Cache OptiPatcher invalide.")
    exchange_bundle(folder,dest)


def exchange_bundle(folder,dest):
    # Decky runs on Linux. RENAME_EXCHANGE keeps the old pair live up to the swap.
    import ctypes
    libc = ctypes.CDLL(None)
    swap = getattr(libc,"renameat2",None)
    at_fdcwd, exchange = -100, 2
    if not swap or swap(at_fdcwd,os.fsencode(folder),at_fdcwd,os.fsencode(dest),exchange)!=0:
        raise ValueError("Échange du cache impossible. Version précédente conservée.")


def auto_enabled(text):
    # OptiScaler documents this default immediately above the key. It differs
    # between 0.9.5 and v10, and Save Settings can serialize true as auto.
    return bool(re.search(
        rb"(?mi)^[ \t]*;[^\r\n]*Default[ \t]+\(auto\)[ \t]+is[ \t]+true[ \t]*\r?\n"
        rb"[ \t]*LoadAsiPlugins[ \t]*=", text))


def enabled(ini, patch, bundle):
    text = ini.read_bytes()
    values = re.findall(rb"(?mi)^[ \t]*LoadAsiPlugins[ \t]*=([^\r\n]*)", text)
    if len(values)!=1:
        return False
    value = values[0].strip().lower()
    if value!=b"auto":
        return value==b"true"
    if "asiAuto" in patch:
        return patch["asiAuto"] is True
    # Legacy profiles have no recorded default. Never use a newer build's
    # template to interpret the version still deployed in the game.
    from . import releases
    template = bundle/"OptiScaler.ini"
    if (patch.get("version") and releases.cached_version(bundle)==patch["version"]
            and template.is_file() and not template.is_symlink()):
        return auto_enabled(template.read_bytes())
    return auto_enabled(text)


def stage(cache, staged, game, exe):
    version,sha = active(cache)
    if not version:
        from . import releases
        asset = releases.latest("patcher")
        releases.install("patcher",asset,None,cache)
        version,sha = active(cache)
    if not matches(game,exe,cache):
        raise ValueError("Ce jeu ne figure plus dans le catalogue OptiPatcher. Rouvre son profil.")
    dest = staged/"OptiScaler"/REL
    dest.parent.mkdir(exist_ok=True)
    if not version or dest.exists() or dest.is_symlink():
        raise ValueError("Installation OptiPatcher incompatible.")
    shutil.copyfile(cache/"patcher"/FILE,dest)
    if amd.sha256_file(dest)!=sha:
        raise ValueError("Empreinte OptiPatcher incorrecte. Vérifie le cache.")
    enable_asi(staged, "OptiPatcher")
    return version


def enable_asi(staged, component):
    ini = staged/"OptiScaler.ini"
    text = ini.read_text(encoding="utf-8-sig")
    text,count = re.subn(r"(?mi)^LoadAsiPlugins[ \t]*=.*$", "LoadAsiPlugins=true",text)
    if count!=1:
        raise ValueError(f"Modèle OptiScaler incompatible avec {component}.")
    ini.write_text(text,encoding="utf-8")
