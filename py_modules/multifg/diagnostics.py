"""One snapshot on opening a profile. No worker, timer or background scan."""
from functools import lru_cache
from pathlib import Path
from . import games, cleanup, reframework as ref, fsr4lite as amd


@lru_cache(maxsize=256)
def _hash(path, identity):
    return amd.sha256_file(path)


def digest(path):
    stat = path.stat()
    return _hash(path,(stat.st_dev,stat.st_ino,stat.st_size,stat.st_mtime_ns,stat.st_ctime_ns))


def health(cache, patch):
    folder = Path(patch["folder"])
    required = {patch.get("hook","dxgi.dll"):patch["proxy"],"OptiScaler.ini":None}
    meta = patch.get("reframework")
    if meta:
        required[ref.filename(meta["mode"])] = meta["sha"]
    hashes = patch.get("hashes",{})
    bundle = cache/"opti"
    same = (bundle/"version").is_file() and (bundle/"version").read_text().strip()==patch["version"]
    for name in patch.get("files",[]):
        expected = None
        if name.lower().endswith(".dll"):
            expected = hashes.get(name)
            if not expected and same and cleanup.regular(bundle/"OptiScaler",name):
                expected = digest(bundle/"OptiScaler"/name)
        required["OptiScaler/"+name] = expected
    missing = []
    for name,expected in required.items():
        path = folder/name
        if not cleanup.safe(folder,name) or (path.exists() and not path.is_file()):
            return f"{name} inattendu. Vérifie le dossier du jeu.",False
        if not path.exists():
            missing.append(name)
        elif expected and digest(path)!=expected:
            return f"{name} remplacé. Fichier conservé, vérifie le dossier du jeu.",False
    support = folder/"OptiScaler"
    if support.exists() and not any(cleanup.regular(support,n) for n in (".optimako-owned",".legion-owned")):
        return "Dossier OptiScaler non reconnu. Vérifie son origine avant de continuer.",False
    if missing:
        return f"{missing[0]} absent. Réapplique le profil, jeu fermé.",True
    return "",False


def mapped(folder, names, proc=Path("/proc")):
    # Wine mappings use the host's canonical paths, including /var/home.
    wanted = {str((folder/n).resolve()):n for n in names}
    found = set()
    executables = {p.name.casefold() for p in folder.iterdir() if p.suffix.lower()==".exe"}
    for pid in proc.iterdir():
        if not pid.name.isdigit():
            continue
        try:
            command = (pid/"cmdline").read_bytes().split(b"\0",1)[0].decode(errors="replace")
            if command.replace("\\","/").rsplit("/",1)[-1].casefold() not in executables:
                continue
            with (pid/"maps").open(errors="replace") as stream:
                for line in stream:
                    start = line.find("/")
                    if start<0:
                        continue
                    name = wanted.get(line[start:].rstrip())
                    if name:
                        found.add(name)
            if len(found)==len(names):
                break
        except (OSError,ValueError):
            continue
    return found


def inspect(home, cache, app, data, running):
    patch = data.get("opti")
    note,repair = "",False
    status, loaded, issues = [], [], []
    if patch:
        try:
            if running:
                hook = patch.get("hook","dxgi.dll")
                meta = patch.get("reframework")
                names = {"OptiScaler":hook}
                if meta:
                    names["REFramework"] = ref.filename(meta["mode"])
                # Include the Lite DLL in the same snapshot. Loading it does not prove which model is rendering.
                lite = "OptiScaler/"+amd.UPSCALER
                seen = mapped(Path(patch["folder"]),[*names.values(),lite])
                if hook in seen:
                    loaded.append("FSR 4 Lite" if lite in seen else "OptiScaler")
                if meta and names["REFramework"] in seen:
                    loaded.append("REFramework")
                issues.extend(label+" non détecté" for label,name in names.items() if name not in seen)
                status.extend(label+(" chargé" if name in seen else " non détecté")
                              for label,name in names.items())
            else:
                note,repair = health(cache,patch)
        except (OSError,ValueError,KeyError,RuntimeError):
            note = "Installation non vérifiable. Vérifie le dossier du jeu."
    if running and data.get("mako"):
        session = games.live_session(home,app)
        applied = session.get("applied",{})
        label = "MAKO non détecté"
        if session:
            label = "MAKO inactif" if session.get("frame_generation_unavailable") else "MAKO en pause"
            if session.get("frame_generation_active") and applied.get("frame_generation_enabled"):
                label = "MAKO actif"
                if not applied.get("adaptive") and applied.get("multiplier"):
                    label = "MAKO ×"+str(applied["multiplier"])
                elif applied.get("adaptive"):
                    label = "MAKO adaptatif"
        if session and not session.get("frame_generation_unavailable"):
            loaded.insert(0,"MAKO")
        else:
            issues.append(label)
        status.append(label)
    return dict(note=note,repair=repair,loaded=loaded,issues=issues,live=" · ".join(status),
                expected=data.get("written") if not running and (patch or data.get("mako")) else None)


def preflight(home, app, current, data, opti, mako, hook, records):
    base = games.original_options(app,current,data,home)
    games.options(base,app,"mako-launch",opti,mako,hook=hook)
    if not opti:
        return ""
    game = records(app).get(app)
    if not game or game.get("native"):
        return "Cible Windows introuvable."
    if not game.get("settled",True):
        return "Attends la fin de la mise à jour Steam."
    if app in ("883710","952060","418370") and "non-rt" in game.get("branch",""):
        return "Branche non-RT incompatible avec REFramework."
    old = data.get("opti")
    root = Path(game["install_path"]).resolve()
    if old:
        folder = Path(old["folder"]).resolve()
        if not folder.is_relative_to(root) or not folder.is_dir():
            return "Le jeu a changé de dossier."
    else:
        folder,exe = games.Target()._guess_patch_target(game)
        if not exe or not folder.resolve().is_relative_to(root):
            return "Exécutable Windows introuvable."
    mode = game.get("ref_mode","")
    if mode:
        ref.check(folder,old,mode)
    conflicts = set()
    if not old:
        conflicts.update((*games.SUPPORT,"OptiScaler.dll","FRAMEGEN_PATCH","amdxcffx64.dll"))
    if not old or old.get("hook","dxgi.dll")!=hook:
        conflicts.add(hook)
    names = {name.casefold() for name in conflicts}
    for path in folder.iterdir():
        if path.name.casefold() in names:
            return f"{path.name} existe déjà. Vérifie le hook et les mods installés."
    return ""
