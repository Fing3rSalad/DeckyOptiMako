"""Profils MAKO et déploiement réversible d’OptiScaler."""
import re
import json
import shutil
import subprocess
import tempfile
from pathlib import Path
from . import fsr4lite as amd
from .target import Target
from .releases import enable_dx11

FILES = ("dxgi.dll", "OptiScaler.ini", "OptiScaler")
MODES = ("quality", "balanced", "performance", "extra-performance")
RUN = re.compile(r"""(?:MAKO_PROFILE=legion-\d+ +)?(?:'[^']*/mako-(?:run|launch)'|"[^"]*/mako-(?:run|launch)"|\S*?mako-(?:run|launch)) +(?=%command%)""")
OPTI = "WINEDLLOVERRIDES=dxgi=n,b SteamDeck=0 "


def legacy_options(app, current):
    # Restore the known pre-patch options only for the two verified installations.
    if app in ("292030", "1128920"):
        clean = RUN.sub("", current).strip()
        original = "--launcher-skip" if app == "292030" else ""
        if clean == (OPTI + "%command% " + original).strip():
            return original
    return current


def launcher_config(home, app, hdr):
    """Override only HDR in a game-specific copy of MAKO's launcher settings."""
    if not re.fullmatch(r"[0-9]{1,10}",app):
        raise ValueError("Jeu invalide.")
    folder = home / ".config/mako-render"
    folder.mkdir(parents=True,exist_ok=True)
    source = folder / "launcher.conf"
    lines = source.read_text().splitlines() if source.exists() else []
    lines = [line for line in lines if not re.match(r"^\s*disable_hdr_exposure\s*=",line)]
    if not any(re.match(r"^\s*version\s*=",line) for line in lines):
        lines.insert(0,"version=1")
    lines.append("disable_hdr_exposure=" + ("0" if hdr else "1"))
    target = folder / f"legion-{app}.conf"
    with tempfile.NamedTemporaryFile("w",dir=folder,delete=False) as tmp:
        tmp.write("\n".join(lines)+"\n")
    Path(tmp.name).replace(target)
    return target


def options(current, app, runner, opti, mako, config=None):
    import shlex
    base = RUN.sub("", current).strip()
    if opti and "WINEDLLOVERRIDES=" in base:
        raise ValueError("Conflit avec les options DLL existantes. Vérifie les propriétés Steam.")
    if not (opti or mako):
        return current
    if "%command%" not in base:
        base = ("%command% " + base).strip()
    if mako:
        prefix = f"MAKO_PROFILE=legion-{app} "
        if config:
            prefix += "MAKO_LAUNCH_CONFIG=" + shlex.quote(str(config)) + " "
        base = prefix + base.replace("%command%", shlex.quote(str(runner)) + " %command%", 1)
    return (OPTI if opti else "") + base


def live_session(home, app, proc=Path("/proc")):
    folder = home / ".config/mako-render/runtime-state"
    for path in folder.glob("*-frame-generation-*.json"):
        try:
            state = json.loads(path.read_text())
            pid = int(state["pid"])
            if pid <= 0 or state["applied"]["name"] != f"legion-{app}":
                continue
            stat = (proc / str(pid) / "stat").read_text().rsplit(")",1)[1].split()
            if stat[0] != "Z" and int(stat[19]) == state["process_start_ticks"]:
                return state
        except (OSError, ValueError, KeyError, TypeError, IndexError):
            continue
    return {}


def profile(home, app, factor, mode):
    if mode not in MODES or type(factor) is not int or factor not in (0,2,3,4,5):
        raise ValueError("Profil MAKO invalide.")
    path = home / ".config/mako-render/conf.toml"
    path.parent.mkdir(parents=True, exist_ok=True)
    name = f"legion-{app}"
    before = path.read_text() if path.exists() else 'version = 2\ncurrent_profile = "mako"\n[global]\nallow_fp16 = true\n[[profile]]\nname = "mako"\n'
    section = f'''[[profile]]
name = "{name}"
frame_generation_model = "mako-fg"
mako_fg_mode = "{mode}"
frame_generation_enabled = {"true" if factor else "false"}
frame_generation_provisioned = true
scaling_enabled = false
multiplier = {factor or 2}
adaptive = false
'''
    parts = re.split(r"(?m)(?=^\[\[profile\]\])", before)
    parts = [s for s in parts if not re.search(rf'(?m)^name\s*=\s*"{name}"\s*$',s)]
    content = "".join(parts).rstrip()+"\n\n"+section
    cli = next((p for p in (home/".local/bin/mako-cli", home/".local/share/mako-render/bin/mako-cli") if p.is_file()),None)
    if not cli:
        raise ValueError("Réinstalle MAKO pour valider les profils.")
    with tempfile.NamedTemporaryFile("w", dir=path.parent, suffix=".toml", delete=False) as f:
        f.write(content)
    tmp = Path(f.name)
    try:
        if subprocess.run([str(cli),"validate","-c",str(tmp)], env=amd._env(), capture_output=True, timeout=15).returncode:
            raise ValueError("MAKO a refusé le profil. Configuration inchangée.")
        if path.exists():
            if before != path.read_text():
                raise ValueError("Le profil a changé. Réessaie.")
            shutil.copy2(path,path.with_suffix(".toml.legion.bak"))
        tmp.replace(path)
    finally:
        tmp.unlink(missing_ok=True)


def deploy(game, bundle, old, enable):
    root = Path(game["install_path"]).resolve()
    target = Target()
    bg3 = str(game.get("appid")) == "1086940"
    if not game["install_found"] or not root.is_dir() or target._is_game_running(game):
        raise ValueError("Ferme le jeu et vérifie son dossier.")
    if old:
        folder = Path(old["folder"]).resolve()
        if not folder.is_relative_to(root) or not folder.is_dir():
            raise ValueError("Le jeu a changé de dossier.")
        if any((folder/n).is_symlink() for n in FILES):
            raise ValueError("Lien symbolique inattendu.")
        proxy = folder / "dxgi.dll"
        if proxy.exists() and amd.sha256_file(proxy) != old["proxy"]:
            raise ValueError("Le fichier dxgi.dll a changé. Vérifie le dossier du jeu.")
        if (folder/"OptiScaler").exists() and not (folder/"OptiScaler/.legion-owned").is_file():
            raise ValueError("Le dossier OptiScaler a changé.")
        support = folder / "OptiScaler"
        # A MAKO-only change must leave a healthy OptiScaler installation intact.
        if (enable and proxy.is_file() and (folder/"OptiScaler.ini").is_file()
                and old["version"] == (bundle/"version").read_text().strip()
                and old["proxy"] == amd.sha256_file(bundle/"dxgi.dll")
                and all((support/n).is_file() for n in old["files"])):
            ini = folder / "OptiScaler.ini"
            unchanged = amd.sha256_file(ini) == old["ini"]
            if enable_dx11(folder, bg3) and unchanged:
                return {**old, "ini": amd.sha256_file(ini)}
            return old
        for path in support.rglob("*"):
            if not path.is_symlink() and path.parent == support and path.name.lower() in (
                    "fakenvapi.log", "optiscaler.log"):
                continue
            if path.is_symlink() or (path.is_file() and str(path.relative_to(support)) not in old["files"]):
                raise ValueError("Fichier ajouté dans OptiScaler. Déplace-le avant de continuer.")
        if (folder / "OptiScaler.ini").is_file():
            backup = folder / "OptiScaler.ini.legion.bak"
            if amd.sha256_file(folder / "OptiScaler.ini") != old["ini"]:
                if backup.exists() or backup.is_symlink():
                    raise ValueError("Déplace la sauvegarde OptiScaler.ini.legion.bak avant de continuer.")
                shutil.copyfile(folder / "OptiScaler.ini", backup)
    else:
        folder, exe = target._guess_patch_target(game)
        folder = folder.resolve()
        if not exe or not folder.is_relative_to(root):
            raise ValueError("Exécutable Windows introuvable.")
        names = {n.casefold() for n in FILES + ("FRAMEGEN_PATCH","OptiScaler.dll","amdxcffx64.dll")}
        if any(p.name.casefold() in names for p in folder.iterdir()):
            raise ValueError("Installation existante détectée. Retire le patch précédent avant de continuer.")
    with tempfile.TemporaryDirectory(dir=folder,prefix=".legion-") as work:
        work = Path(work)
        staged = work/"new"
        staged.mkdir()
        if enable:
            shutil.copytree(bundle/"OptiScaler",staged/"OptiScaler")
            (staged/"OptiScaler/.legion-owned").touch()
            for n in FILES[:2]:
                shutil.copy2(bundle/n,staged/n)
            enable_dx11(staged, bg3)
            info = dict(folder=str(folder),files=[str(p.relative_to(staged/"OptiScaler"))
                        for p in (staged/"OptiScaler").rglob("*") if p.is_file()],
                        ini=amd.sha256_file(staged/"OptiScaler.ini"),proxy=amd.sha256_file(staged/"dxgi.dll"),
                        version=(bundle/"version").read_text().strip())
        moved, created = [], []
        try:
            for n in FILES:
                if (folder/n).exists():
                    (folder/n).rename(work/n)
                    moved.append(n)
            if enable:
                for n in FILES:
                    (staged/n).rename(folder/n)
                    created.append(n)
        except Exception:
            for n in created:
                (folder/n).rename(staged/n)
            for n in moved:
                (work/n).rename(folder/n)
            raise
    return info if enable else None
