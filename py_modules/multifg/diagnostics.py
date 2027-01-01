"""One snapshot on opening a profile. No worker, timer or background scan."""
from pathlib import Path
from .defaults import DEFAULT_HOOK
from contextlib import contextmanager
import re, shlex, shutil, tempfile, time
from . import releases, optipatcher as op, games, cleanup, reframework as ref, fsr4lite as amd, unity_bridge


def health(cache, patch):
    folder = Path(patch["folder"])
    required = {patch.get("hook",DEFAULT_HOOK):patch["proxy"],"OptiScaler.ini":None}
    if patch.get("erss"):
        try:
            games.elden.validate(folder,patch["erss"])
        except ValueError as exc:
            return str(exc),False
    meta = patch.get("reframework")
    if meta:
        required[ref.filename(meta["mode"])] = meta["sha"]
    bundle = cache/("nightly" if releases.is_nightly(patch.get("version")) else "opti")
    required.update(games.support_files(bundle,patch))
    missing = []
    for name,expected in required.items():
        path = folder/name
        if not cleanup.safe(folder,name) or (path.exists() and not path.is_file()):
            return f"{name} inattendu. Vérifie le dossier du jeu.",False
        if not path.exists():
            missing.append(name)
        elif expected and amd.digest(path)!=expected:
            return f"{name} remplacé. Fichier conservé, vérifie le dossier du jeu.",False
    support = folder/"OptiScaler"
    if support.exists() and not any(cleanup.regular(support,n) for n in (".optimako-owned",".legion-owned")):
        return "Dossier OptiScaler non reconnu. Vérifie son origine avant de continuer.",False
    if missing:
        return f"{missing[0]} absent. Réapplique le profil, jeu fermé.",True
    if patch.get("erss") and not games.elden.launcher_current(patch["erss"]):
        return "Réapplique le profil pour mettre à jour er-patcher-2.",True
    if patch.get("unityBridge") and not op.enabled(folder/"OptiScaler.ini",patch,bundle):
        return "Chargement UnityUpscalerBridge désactivé. Réapplique le profil, jeu fermé.",True
    if patch.get("patcher") and not op.enabled(folder/"OptiScaler.ini",patch,bundle):
        return "Chargement OptiPatcher désactivé. Réapplique le profil, jeu fermé.",True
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



def rendering(folder):
    # Only use a recent, bounded sample. A loaded DLL or an init line is insufficient.
    for name in ("OptiScaler.log","OptiScaler/OptiScaler.log"):
        try:
            if not cleanup.regular(folder,name):
                continue
            path=folder/name
            st=path.stat()
            # Filesystem timestamps may round up slightly relative to the process clock.
            if not -1<=time.time()-st.st_mtime<=15:
                continue
            with path.open("rb") as stream:
                stream.seek(max(0,st.st_size-131072))
                tail=stream.read(131072)
            frames=0
            for line in tail.splitlines():
                if re.search(rb"FSR31Feature(?:Dx12|Dx11on12|VkOn12)::Evaluate Dispatch!!",line):
                    frames+=1
                elif re.search(rb"(?i)(?:dispatch.*(?:error|failed)|switching (?:to|upscaler)|(?:XeSS|DLSS)\w*::Evaluate)",line):
                    frames=0
            if frames>=2:
                return True
        except OSError:
            continue
    return False


def mako_health(home, app, written):
    # Check only known paths, never execute or follow arbitrary arguments from Steam.
    try:
        args = shlex.split(written)
    except ValueError:
        return "Options MAKO illisibles. Vérifie les propriétés Steam."
    for name in ("mako-launch", "mako-run"):
        binary = home/".local/bin"/name
        if str(binary) in args and not binary.is_file():
            return "Lanceur MAKO absent. Réinstalle MAKO ou désactive-le avant de lancer le jeu."
    for prefix in ("optimako", "legion"):
        config = home/".config/mako-render"/f"{prefix}-{app}.conf"
        if "MAKO_LAUNCH_CONFIG="+str(config) in args and not config.is_file():
            return "Configuration de lancement MAKO absente. Réapplique le profil."
    shader_file = games.shaders.path(home,app)
    if "VKBASALT_CONFIG_FILE="+str(shader_file) in args and not shader_file.is_file():
        return "Configuration de lancement MAKO absente. Réapplique le profil."
    expected = f"legion-{app}" if f"MAKO_PROFILE=legion-{app}" in args else f"optimako-{app}"
    private = games.game_config(home,app)
    conf = private if "MAKO_CONFIG="+str(private) in args else home/".config/mako-render/conf.toml"
    try:
        doc = games.mako_document(conf.read_text(encoding="utf-8"))
    except FileNotFoundError:
        if conf==private:
            return "Fichier MAKO du jeu absent. Réapplique le profil."
        return "Configuration MAKO absente (conf.toml). Réapplique le profil."
    except (OSError,ValueError):
        if conf==private:
            return "Fichier MAKO du jeu invalide."
        return "Configuration MAKO illisible. Vérifie conf.toml."
    count = sum(p["name"] == expected for p in doc.get("profile",[]))
    if conf==private and count!=1:
        return "Fichier MAKO du jeu invalide."
    if not count:
        return "Profil MAKO absent de conf.toml. Réapplique le profil."
    if count > 1:
        return "Profil MAKO en double dans conf.toml. Réapplique le profil."
    return ""


def shader_layer_loaded(session, proc=Path("/proc")):
    # Only inspect the process already matched to this game's live MAKO profile.
    pid, ticks = session.get("pid"), session.get("process_start_ticks")
    if type(pid) is not int or type(ticks) is not int:
        return None
    host = proc/str(pid)
    if games.process_ticks(host) != ticks:
        return None
    try:
        with (host/"maps").open(errors="replace") as stream:
            return any(line.rstrip().endswith("/vkbasalt/libvkbasalt.so") for line in stream)
    except OSError:
        return None


def spatial_status(session):
    info = session.get("spatial_scaling") or {}
    if not isinstance(info,dict):
        info = {}
    dims = [info.get(k) for k in ("source_width","source_height","presentation_width","presentation_height")]
    resolution = "{}×{} → {}×{}".format(*dims) if all(type(n) is int and n>0 for n in dims) else ""
    result = dict(active=bool(info.get("active")), resolution=resolution, smaa=bool(info.get("anti_aliasing_active")))
    if info.get("requested_method")=="mako" and info.get("active_method")=="native":
        result["nativeFallback"] = True
        result["fp16Unavailable"] = "shaderFloat16" in str(info.get("fallback_reason"))
    effective = info.get("effective_factor")
    if type(effective) in (float,int) and 0 < effective < float("inf"):
        result["effectiveFactor"] = effective
    return result


def inspect(home, cache, app, data, running):
    patch = data.get("opti")
    note,repair = "",False
    status, loaded, issues = [], [], []
    indicators = {}
    if patch:
        try:
            if running:
                hook = patch.get("hook",DEFAULT_HOOK)
                meta = patch.get("reframework")
                names = {"OptiScaler":hook}
                if patch.get("unityBridge"):
                    names["UnityUpscalerBridge"] = "OptiScaler/"+unity_bridge.ASI
                if patch.get("patcher"):
                    names["OptiPatcher"] = "OptiScaler/"+op.REL
                if meta:
                    names["REFramework"] = ref.filename(meta["mode"])
                # Include the Lite DLL in the same snapshot. Loading it does not prove which model is rendering.
                lite = "OptiScaler/"+amd.UPSCALER
                seen = mapped(Path(patch["folder"]),[*names.values(),lite])
                indicators = {"OptiScaler":hook in seen, "FSR 4 Lite":lite in seen}
                indicators.update({label:name in seen for label,name in names.items()})
                if hook in seen:
                    if lite in seen:
                        loaded.append("FSR 4 Lite chargé")
                        if rendering(Path(patch["folder"])):
                            loaded[-1]="FSR 4 Lite · rendu FSR détecté"
                            indicators["Rendu FSR"] = True
                    else:
                        loaded.append("OptiScaler")
                for component in ("REFramework","OptiPatcher","UnityUpscalerBridge"):
                    if names.get(component) in seen:
                        loaded.append(component)
                issues.extend(label+" non détecté" for label,name in names.items() if name not in seen)
                status.extend(label+(" chargé" if name in seen else " non détecté")
                              for label,name in names.items())
            else:
                note,repair = health(cache,patch)
                if not note and str(app) in unity_bridge.PROFILES and (patch.get("unityBridge")!=unity_bridge.VERSION
                        or (unity_bridge.scalable(app) and not unity_bridge.live_ready(patch))):
                    note,repair = "Réapplique le profil pour installer UnityUpscalerBridge.",True
        except (OSError,ValueError,KeyError,RuntimeError):
            note = "Installation non vérifiable. Vérifie le dossier du jeu."
    if not running and data.get("mako"):
        problem = mako_health(home,app,data.get("written",""))
        if problem:
            note = " ".join(filter(None,(note,problem)))
            repair = True
    session = {}
    applied = {}
    spatial = None
    shader_layer = None
    if running and data.get("mako"):
        session = games.live_session(home,app)
        applied = session.get("applied",{})
        label = "MAKO non détecté"
        if session:
            label = "MAKO inactif" if session.get("frame_generation_unavailable") else "MAKO en pause"
            if session.get("frame_generation_active") and applied.get("frame_generation_enabled"):
                label = "MAKO actif"
                if applied.get("partitioned_real_fps") and not applied.get("adaptive"):
                    label = "MAKO partitionné"
                elif not applied.get("adaptive") and applied.get("multiplier"):
                    label = "MAKO ×"+str(applied["multiplier"])
                elif applied.get("adaptive"):
                    label = "MAKO adaptatif"
        settings = games.tuning(data.get("settings"))
        if settings["shaders"]:
            shader_layer = shader_layer_loaded(session)
        if settings["scaler"]:
            spatial = spatial_status(session)
            if settings["scalerOnly"] and session:
                label = "MAKO actif" if spatial["active"] else "MAKO inactif"
        if session and (settings["scalerOnly"] or not session.get("frame_generation_unavailable")):
            loaded.insert(0,"MAKO")
        else:
            issues.append(label)
        status.append(label)
    return dict(shaderLayer=shader_layer,spatial=spatial,note=note,repair=repair,loaded=loaded,issues=issues,indicators=indicators,live=" · ".join(status),
                displayHz=session.get("display_refresh_hz"), outputLimit=session.get("partitioned_output_limit_fps"),
                appliedReal=applied.get("partitioned_real_fps"), appliedMultiplier=applied.get("multiplier"),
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
    if ref.incompatible_branch(app,game.get("branch","")):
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
    cleanup.check_pending(folder)
    mode = game.get("ref_mode","")
    if mode:
        ref.check(folder,old,mode)
    conflicts = set()
    if not old:
        conflicts.update((*games.SUPPORT,"OptiScaler.dll","FRAMEGEN_PATCH","amdxcffx64.dll"))
    if not old or old.get("hook",DEFAULT_HOOK)!=hook:
        conflicts.add(hook)
    names = {name.casefold() for name in conflicts}
    for path in folder.iterdir():
        if path.name.casefold() in names:
            return f"{path.name} existe déjà. Vérifie le hook et les mods installés."
    return injector_warning(folder,old)


def replacements(cache,patch):
    folder=Path(patch["folder"])
    required={patch.get("hook",DEFAULT_HOOK):patch["proxy"]}
    required.update(games.support_files(cache/("nightly" if releases.is_nightly(patch.get("version")) else "opti"),patch))
    if meta:=patch.get("reframework"):
        required[ref.filename(meta["mode"])]=meta["sha"]
    return {name:amd.digest(folder/name) for name,expected in required.items()
            if expected and cleanup.regular(folder,name) and amd.digest(folder/name)!=expected}


@contextmanager
def preserve_replaced(game,cache,app,patch,confirmed):
    if not confirmed:
        yield
        return
    folder=Path(patch["folder"]).resolve()
    if (not folder.is_relative_to(Path(game["install_path"]).resolve()) or
            not game.get("settled",True) or games.Target()._is_game_running(game)
            or replacements(cache,patch)!=confirmed):
        raise ValueError("Le dossier a changé. Rouvre le profil avant la réparation.")
    cleanup.check_pending(folder)
    dest=cache/"preserved"
    if dest.is_symlink():
        raise ValueError("Dossier de conservation inattendu.")
    dest.mkdir(exist_ok=True)
    backup=Path(tempfile.mkdtemp(dir=dest,prefix=app+"-"))
    with tempfile.TemporaryDirectory(dir=folder,prefix=".optimako-repair-") as tmp:
        moved=[]
        try:
            for name,sha in confirmed.items():
                target=backup/name
                target.parent.mkdir(parents=True,exist_ok=True)
                shutil.copy2(folder/name,target)
                if amd.sha256_file(target)!=sha:
                    raise ValueError("Copie de sécurité incorrecte.")
            for name,sha in confirmed.items():
                if not cleanup.regular(folder,name) or amd.digest(folder/name)!=sha:
                    raise ValueError("Fichier modifié pendant la réparation.")
                target=Path(tmp)/name
                target.parent.mkdir(parents=True,exist_ok=True)
                (folder/name).rename(target)
                moved.append(name)
            yield
        except Exception:
            for name in moved:
                if not (folder/name).exists() and cleanup.safe(folder,name):
                    (Path(tmp)/name).rename(folder/name)
            raise


def injector_warning(folder,old):
    owned={old.get("hook",DEFAULT_HOOK)} if old else set()
    if (old or {}).get("reframework"):
        owned.add(ref.filename(old["reframework"]["mode"]).casefold())
    candidates={"reshade.ini","reshade64.dll","reshade32.dll","reshade-shaders","dinput8.dll",
                "dxgi.dll","d3d11.dll","d3d9.dll","winmm.dll","version.dll","winhttp.dll",
                "dbghelp.dll","wininet.dll","specialk64.dll","dxwrapper.dll","d3d12.dll"}
    found=sorted(p.name for p in folder.iterdir() if p.name.casefold() in candidates-owned)
    if found:
        return "Conflit possible avec "+", ".join(found[:3])+". Vérifie le hook et tes mods."
    return ""
