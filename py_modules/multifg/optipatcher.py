"""OptiPatcher for OptiScaler 0.9.x. Local, versioned executable catalogue."""
import json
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


def matches(game, exe):
    if not exe or game.get("native") or game.get("ref_mode"):
        return False
    name = exe.name.casefold()
    if name in ("palworld-win64-shipping.exe","palworld-wingdk-shipping.exe"):
        return bool(game.get("non_steam")) or str(game.get("appid")) == PALWORLD
    return name in NAMES


def detect(game, candidates):
    if not candidates or game.get("native") or game.get("ref_mode"):
        return ""
    from .target import Target
    root = Path(game["install_path"])
    score = Target()._exe_score
    exe = max(candidates, key=lambda p: score(p, root, game["name"]))
    return str(exe) if matches(game,exe) else ""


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


def prepare(archive, folder, asset):
    folder.mkdir()
    shutil.copyfile(archive,folder/FILE)
    (folder/"version").write_text(asset["version"]+"\n"+asset["sha"]+"\n")


def enabled(ini):
    return bool(re.search(rb"(?mi)^LoadAsiPlugins[ \t]*=[ \t]*true[ \t]*\r?$",ini.read_bytes()))


def stage(cache, staged):
    version,sha = active(cache)
    if not version:
        from . import releases
        asset = releases.latest("patcher")
        releases.install("patcher",asset,None,cache)
        version,sha = active(cache)
    dest = staged/"OptiScaler"/REL
    dest.parent.mkdir(exist_ok=True)
    if not version or dest.exists() or dest.is_symlink():
        raise ValueError("Installation OptiPatcher incompatible.")
    shutil.copyfile(cache/"patcher"/FILE,dest)
    if amd.sha256_file(dest)!=sha:
        raise ValueError("Empreinte OptiPatcher incorrecte. Vérifie le cache.")
    ini = staged/"OptiScaler.ini"
    text = ini.read_text(encoding="utf-8-sig")
    text,count = re.subn(r"(?mi)^LoadAsiPlugins[ \t]*=.*$", "LoadAsiPlugins=true",text)
    if count!=1:
        raise ValueError("Modèle OptiScaler incompatible avec OptiPatcher.")
    ini.write_text(text,encoding="utf-8")
    return version
