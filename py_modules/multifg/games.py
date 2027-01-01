"""Profils MAKO et déploiement réversible d’OptiScaler."""
import hashlib
from itertools import chain
import os
import re
import shlex
from contextlib import contextmanager
import json
import shutil
import subprocess
import tempfile
try:
    import tomllib
except ImportError:  # Python 3.10 in older Decky installations
    tomllib = None
from pathlib import Path
from . import shaders, opti_cache, optipatcher as op, cleanup, external, fsr4lite as amd, reframework as ref, restore, unity_bridge, elden, elden_launch
from .target import Target
from .releases import enable_dx11, is_nightly, DRIVERS

from .defaults import DEFAULT_HOOK, FPS, HOOKS, INPUT_OPTIONS, MODES, RESERVES, RISE_HOOK, TUNING

SUPPORT = ("OptiScaler.ini", "OptiScaler")


def override(hook, mode=""):
    if hook not in HOOKS:
        raise ValueError("Hook OptiScaler invalide.")
    names = hook[:-4] + (",dinput8" if mode=="standard" else "")
    return f"WINEDLLOVERRIDES={names}=n,b SteamDeck=0 "


def tuning(value=None):
    if value is None:
        value = {}
    defaults = TUNING
    if not isinstance(value,dict) or value.keys() - defaults.keys():
        raise ValueError("Options MAKO invalides.")
    opts = {**defaults,**value}
    if (any(type(opts[k]) is not type(v) for k,v in defaults.items())
            or not 10 <= opts["scaleTenths"] <= 20 or not 0 <= opts["sharpness"] <= 100
            or (opts["scalerOnly"] and not (opts["scaler"] or opts["shaders"]))
            or not 0 <= opts["cap"] <= FPS["capMax"] or not FPS["targetMin"] <= opts["target"] <= FPS["targetMax"]
            or not FPS["targetMin"] <= opts["refresh"] <= FPS["targetMax"]
            or not 0 <= opts["realFps"] < FPS["targetMax"]
            or (opts["adaptive"] and opts["realFps"])
            or any(opts[key] not in choices for key,choices in INPUT_OPTIONS.items())
            or opts["reserve"] not in RESERVES):
        raise ValueError("Options MAKO invalides.")
    shaders.validate(opts)
    return opts


RUN = re.compile(r"""(?:MAKO_PROFILE=(?:legion|optimako)-\d+ +)?(?:'[^']*/mako-(?:run|launch)'|"[^"]*/mako-(?:run|launch)"|\S*?mako-(?:run|launch)) +(?=%command%)""")
API_OPTION = re.compile(r"""(?i)(?:^|\s)["']?-(?:dx1[12]|d3d1[12]|vulkan)["']?(?=\s|$)""")


FLATPAK_BIN = {"flatpak","/usr/bin/flatpak","/bin/flatpak","/usr/local/bin/flatpak"}
FLATPAK_RUN = re.compile(
    r"""(?:^|%command%\s+)(?:(?:"?--(?:user|system|installation=[\w.-]+)"?)\s+)*(?:"run"|'run'|run)(?=\s)"""
)
FLATPAK_ID = re.compile(r"[A-Za-z_][\w-]*(?:\.[\w-]+){2,}",re.ASCII)


def flatpak_run(line):
    """Match the subcommand, never a 'run' argument passed to a game."""
    line = line.strip()
    match = FLATPAK_RUN.search(line)
    if not match:
        return None
    try:
        args = shlex.split(line[match.end():])
    except ValueError:
        return None
    # Options can use either "--command=foo" or "--command foo".
    for arg in args:
        if FLATPAK_ID.fullmatch(arg.removeprefix("app/").split("/")[0]):
            return match
    return None


def flatpak_export(exe,home):
    """Recognise only stock export scripts. Never execute arbitrary script contents."""
    path = Path(exe)
    if path.parent not in (Path("/var/lib/flatpak/exports/bin"),home/".local/share/flatpak/exports/bin"):
        return ""
    if not FLATPAK_ID.fullmatch(path.name):
        return ""
    try:
        with path.open(encoding="utf8") as script:
            body = script.read(2049)
    except (OSError,UnicodeError):
        return ""
    pattern = r'#!/bin/sh\s+exec /usr/bin/flatpak run ((?:(?:--branch|--arch)=[\w.-]+\s+)*' + re.escape(path.name) + r') "\$@"\s*'
    match = re.fullmatch(pattern,body)
    return match[1] if match and len(body)<=2048 else ""


def shared_renderer(home):
    root = home/".local/share/mako-render"
    return (root/"lib/libmako-render.so").is_file() and (root/"vulkan/implicit_layer.d/VkLayer_MAKO_render.json").is_file()


FLATPAK_ZINK = ("--env=MESA_LOADER_DRIVER_OVERRIDE=zink --env=GALLIUM_DRIVER=zink "
                "--env=RADV_DEBUG=nodisplaydcc --env=MAKO_GAMESCOPE_COMPOSITE_FORCE=1")


def game_config(home,app):
    return home/".config/mako-render"/f"optimako-{app}.toml"


def flatpak_flags(home,with32=True,*,shared=None,zink=False,app=None,diagnostics=False):
    # Scope access to this launch. Only the live state directory needs writes.
    if shared is None:
        shared = shared_renderer(home)
    lib = "~/.local/share/mako-render" if shared else "~/.local"
    return " ".join((
        "--filesystem=~/.local/share/mako-render/vulkan:ro",
        f"--filesystem={lib}/lib/libmako-render.so:ro",
        *((f"--filesystem={lib}/lib32/libmako-render.so:ro",) if with32 else ()),
        f"--filesystem={lib}/lib/mako-fg:ro",
        "--filesystem=~/.config/mako-render:ro",
        "--filesystem=~/.config/mako-render/runtime-state:create",
        "--env=MAKO_CONFIG="+shlex.quote(str(game_config(home,app) if app else home/".config/mako-render/conf.toml")),
        *(("--env="+DIAGNOSTICS,) if diagnostics else ()),
        # mako-run prepends the extension path even without a Flatpak extension.
        *(("--env=VK_IMPLICIT_LAYER_PATH="+shlex.quote(str(home/".local/share/mako-render/vulkan/implicit_layer.d")),) if shared else ()),
        *((FLATPAK_ZINK,) if zink else ()),
    ))


def flatpak_options(line,home,exe,*,zink=False,app=None):
    flags = flatpak_flags(home,zink=zink,app=app)
    if exe in FLATPAK_BIN:
        line = line.strip()
        match = flatpak_run(line)
        if match and flags not in line:
            return line[:match.end()]+" "+flags+line[match.end():],""
    elif export := flatpak_export(exe,home):
        # The exported executable becomes sh's $0. Forward only its arguments.
        command = 'exec /usr/bin/flatpak run '+flags+' '+export+' "$@"'
        prefix = "/bin/sh -c "+shlex.quote(command)+" "
        return line,prefix
    return line,""


# Legacy beta13 launch options only.
FP32_PREFIX = "MAKO_NO_FP16=1 "
DIAGNOSTICS = "MAKO_PRESENT_DIAGNOSTICS=1"


def original_options(app, current, old, home):
    """Strip only the wrappers previously written for this game."""
    if not old:
        return current
    if current in (old["original"],old["written"],old.get("pending_from")):
        return old["original"]
    # Steam users often prepend environment variables. Only peel off a complete
    # generated prefix copied verbatim from the saved launch command.
    patch = old.get("opti")
    if not (patch or old.get("mako")):
        return current
    conflict = "Options Steam modifiées. Vérifie les paramètres OptiScaler ou MAKO avant le retrait."
    if patch and patch.get("erss"):
        raise ValueError(conflict)
    def check_remainder(text):
        before = text.partition("%command%")[0]
        if patch and old["written"].startswith("WINEDLLOVERRIDES=") and old["written"].split()[0] in before:
            raise ValueError(conflict)
        if old.get("mako") and (RUN.search(text) or re.search(r"\bMAKO_(?:PROFILE|LAUNCH_CONFIG|CONFIG)=|\bmako-(?:run|launch)\b",before)):
            raise ValueError(conflict)

    if current.count("%command%")>1:
        raise ValueError(conflict)
    if "%command%" not in current:
        # A replacement consisting solely of game arguments is valid. Without
        # the placeholder there is no reliable boundary for a partial wrapper.
        check_remainder(current)
        if not old.get("mako"):
            return current
    line = current
    head = ""
    if "%command%" in old["written"]:
        generated = old["written"].split("%command%",1)[0] + "%command%"
        offset = current.find(generated)
        if offset>0 and current[offset-1].isspace() and current.count("%command%")==1:
            head,line = current[:offset],current[offset:]
    if patch:
        line = line.removeprefix(override(patch.get("hook",DEFAULT_HOOK),
                                (patch.get("reframework") or {}).get("mode","")))
    if old.get("mako"):
        for prefix in ("legion", "optimako"):
            name = f"{prefix}-{app}"
            config = home / ".config/mako-render" / (name+".conf")
            for token in ("MAKO_PROFILE="+name+" ", "MAKO_LAUNCH_CONFIG="+shlex.quote(str(config))+" "):
                if token in old["written"]:
                    line = line.removeprefix(token)
        private = old.get("privateToml")
        assignment = "MAKO_CONFIG="+shlex.quote(str(game_config(home,app)))+" "
        if private and assignment in old["written"]:
            line = line.removeprefix(assignment)
        if (old.get("settings") or {}).get("fp16") is False and FP32_PREFIX in old["written"]:
            line = line.removeprefix(FP32_PREFIX)
            if "MAKO_NO_FP16=" in line.partition("%command%")[0]:
                raise ValueError(conflict)
        diagnostics = (old.get("settings") or {}).get("presentDiagnostics",False)
        if diagnostics and DIAGNOSTICS+" " in old["written"]:
            line = line.removeprefix(DIAGNOSTICS+" ")
        shader_prefix = shaders.prefix(shaders.path(home,app))
        if shader_prefix in old["written"]:
            line = line.removeprefix(shader_prefix)
            if "VKBASALT_CONFIG_FILE=" in line or "ENABLE_VKBASALT=" in line:
                raise ValueError(conflict)
        exported = old.get("flatpak_wrapper","")
        if exported:
            if not isinstance(exported,str) or exported+"%command%" not in old["written"] or exported+"%command%" not in line:
                raise ValueError("Commande Flatpak modifiée. Vérifie les options Steam.")
            line = line.replace(exported+"%command%","%command%",1)
        else:
            # Match the saved layout even after an engine update or removal.
            for shared,with32,zink in ((True,True,True),(True,True,False),(False,True,False),(False,False,False)):
                flags = " "+flatpak_flags(home,with32,shared=shared,zink=zink,app=app if private else None,diagnostics=diagnostics)
                if flags in old["written"] and flags not in old["original"]:
                    if flags not in line:
                        raise ValueError("Options Flatpak modifiées. Vérifie les options Steam.")
                    line = line.replace(flags,"",1)
                    break
        for binary in ("mako-launch", "mako-run"):
            wrapper = shlex.quote(str(home/".local/bin"/binary))+" %command%"
            if private and binary=="mako-run" and "env "+assignment in old["written"]:
                wrapper = wrapper.replace("%command%","env "+assignment+"%command%")
            if wrapper.replace("%command%",exported+"%command%") in old["written"]:
                line = re.sub(r"(?<!\S)"+re.escape(wrapper), "%command%", line, count=1)
    # Keep manual additions while removing only the API option we supplied.
    if (patch and app==op.PALWORLD and not API_OPTION.search(old["original"])
            and "%command% -dx12" in old["written"]):
        line = re.sub(r"%command% -dx12(?=\s|$)","%command%",line,count=1)
    # If an edit split a generated block, do not report success and discard
    # the only record of the wrapper still in Steam.
    line = head+line
    check_remainder(line)
    if old.get("mako") and (old.get("settings") or {}).get("presentDiagnostics") and "MAKO_PRESENT_DIAGNOSTICS=" in line:
        raise ValueError(conflict)
    return line


def atomic_write(path, data, *, expected=...):
    path.parent.mkdir(parents=True,exist_ok=True)
    with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as out:
        tmp = Path(out.name)
    try:
        tmp.write_bytes(data)
        if expected is not ... and _identity(path)!=expected:
            raise ValueError("Le profil a changé. Rouvre le panneau.")
        tmp.replace(path)
    finally:
        tmp.unlink(missing_ok=True)


@contextmanager
def rollback_files(*paths):
    before = {}
    for path in paths:
        if path.is_symlink() or (path.exists() and not path.is_file()):
            raise ValueError(f"Fichier inattendu ({path.name}).")
        before[path] = path.read_bytes() if path.exists() else None
    written = {}
    def mark(path):
        written[path] = path.read_bytes()
    try:
        yield mark
    except Exception:
        for path, data in before.items():
            if (path not in written or path.is_symlink() or not path.is_file()
                    or path.read_bytes()!=written[path]):
                continue
            if data is None:
                path.unlink(missing_ok=True)
            elif not path.exists() or path.read_bytes()!=data:
                atomic_write(path,data)
        raise


def default_zink(home):
    source = home / ".config/mako-render/launcher.conf"
    try:
        return bool(re.search(r"^\s*enable_zink\s*=\s*1\s*$",source.read_text(),re.M))
    except (OSError, UnicodeError):
        return False


def launcher_bytes(home, hdr, zink=False):
    """Override HDR and Zink in a game-specific copy of MAKO's launcher settings."""
    source = home / ".config/mako-render/launcher.conf"
    lines = source.read_text().splitlines() if source.exists() else []
    lines = [line for line in lines if not re.match(r"^\s*disable_hdr_exposure\s*=",line)]
    if not any(re.match(r"^\s*version\s*=",line) for line in lines):
        lines.insert(0,"version=1")
    lines.append("disable_hdr_exposure=" + ("0" if hdr else "1"))
    # Older launchers reject the entire file if they encounter an unknown key.
    others = [line for line in lines if not re.match(r"^\s*enable_zink\s*=",line)]
    if zink or len(others) != len(lines):
        lines = others + [f"enable_zink={int(zink)}"]
    return ("\n".join(lines)+"\n").encode()


def launcher_config(home, app, hdr, zink=False, *, digest=...):
    if not re.fullmatch(r"[0-9]{1,10}",app):
        raise ValueError("Jeu invalide.")
    target = home / ".config/mako-render" / f"optimako-{app}.conf"
    before = _identity(target)
    if (not cleanup.safe(home,target.relative_to(home)) or
            (before and (not cleanup.regular(home,target.relative_to(home)) or
                         (digest is not ... and amd.sha256_file(target)!=digest)))):
        raise ValueError("Configuration du lanceur MAKO modifiée. Fichier conservé.")
    atomic_write(target,launcher_bytes(home,hdr,zink),expected=before)
    return target


def options(current, app, runner, opti, mako, config=None, hook=DEFAULT_HOOK, ref_mode="", *, wide=True, shader_config=None, toml=None, flatpak=False):
    base = current.strip()
    if mako and (RUN.search(base) or external.detected(base,"mako")):
        raise ValueError("MAKO est déjà présent dans les options Steam. Vérifie la ligne avant de continuer.")
    if (mako or opti) and base.count("%command%") > 1:
        raise ValueError("Plusieurs commandes Steam détectées. Vérifie les options du jeu.")
    if opti and ("WINEDLLOVERRIDES=" in base or external.detected(base,"opti")):
        raise ValueError("Conflit avec les options DLL existantes. Vérifie les propriétés Steam.")
    if not (opti or mako):
        return current
    if "%command%" not in base:
        base = ("%command% " + base).strip()
    ring = opti and str(app)==elden.APP
    if ring:
        base = elden.options(base,wide)
    if opti and str(app)==op.PALWORLD and not API_OPTION.search(base):
        base = base.replace("%command%","%command% -dx12",1)
    if mako:
        prefix = f"MAKO_PROFILE=optimako-{app} "
        if config:
            prefix += "MAKO_LAUNCH_CONFIG=" + shlex.quote(str(config)) + " "
        command = shlex.quote(str(runner))+" "
        if toml:
            assignment = "MAKO_CONFIG="+shlex.quote(str(toml))+" "
            prefix += assignment
            # Decky's mako-run overwrites MAKO_CONFIG. Restore it after the
            # wrapper for native games. Flatpak gets its own --env argument.
            if Path(runner).name=="mako-run" and not flatpak:
                command += "env "+assignment
        if shader_config:
            if re.search(r"\b(?:\w*VKBASALT\w*|MANGOHUD|mangohud|vkbasalt)\b",base):
                raise ValueError("Conflit avec MangoHud ou vkBasalt dans les options Steam.")
            prefix += shaders.prefix(shader_config)
        base = prefix + base.replace("%command%", command + "%command%", 1)
    if ring:
        return "WINEDLLOVERRIDES=winmm,d3d12=n,b SteamDeck=0 "+base
    return (override(hook,ref_mode) if opti else "") + base


def effective_cap(opts):
    return 0 if opts["adaptive"] or opts["realFps"] else opts["cap"]


def effective_smooth(opts):
    return opts["smooth"] and not opts["realFps"] and not effective_cap(opts)


def partition_settings(opts, limit=None):
    """Derive renderer values without changing the saved preference."""
    if not opts["realFps"]:
        return opts
    output = opts["refresh"]
    if type(limit) in (int, float) and 1 < limit < output and int(limit) == limit:
        output = int(limit)
    return dict(opts, refresh=output, realFps=min(opts["realFps"], output-1))


def multiplier(factor, opts):
    if not opts["realFps"]:
        return factor or 2
    real = opts["realFps"]
    return max(2, min(5, (opts["refresh"] + real - 1) // real))


def matches(applied, factor, opts):
    expected = dict(adaptive=opts["adaptive"],base_fps_cap=effective_cap(opts),gpu_headroom_percent=opts["reserve"])
    if opts["adaptive"]:
        expected.update(adaptive_max_multiplier=factor,target_fps=opts["target"])
    else:
        expected.update(multiplier=multiplier(factor, opts))
    # Older runtime reports omit these fields. Input mappings and boost
    # are not included in the Renderer 5.8 runtime report.
    if applied.get("partitioned_real_fps", 0) != opts["realFps"]:
        return False
    if "adaptive_stable_cadence" in applied and applied["adaptive_stable_cadence"] != effective_smooth(opts):
        return False
    return all(applied.get(k) == v for k,v in expected.items())


def process_ticks(folder):
    try:
        stat = (folder/"stat").read_text().rsplit(")",1)[1].split()
        if stat[0] != "Z":
            return int(stat[19])
    except (OSError,ValueError,IndexError):
        pass
    return None


def flatpak_matches(folder,pid):
    try:
        ids = next(line.split()[1:] for line in (folder/"status").read_text().splitlines()
                   if line.startswith("NSpid:"))
        if len(ids)>1 and ids[-1]==str(pid):
            info = (folder/"root/.flatpak-info").read_text()
            return any(FLATPAK_ID.fullmatch(v[5:]) for v in info.splitlines() if v.startswith("name="))
    except (OSError,StopIteration,UnicodeError):
        pass
    return False


def live_session(home, app, proc=Path("/proc"), *, hint=None):
    folder = home / ".config/mako-render/runtime-state"
    # A hint belongs to one confirmation only. Never reuse a previous JSON or PID check.
    def read(path):
        state = json.loads(path.read_text())
        pid = int(state["pid"])
        ticks = state["process_start_ticks"]
        if pid <= 0 or type(ticks) is not int or (app is not None and
                state["applied"]["name"] not in (f"legion-{app}",f"optimako-{app}")):
            raise ValueError
        return state,pid,ticks

    errors = (OSError, ValueError, KeyError, TypeError, IndexError, OverflowError)
    if hint:
        path,host = hint["path"],hint["host"]
        try:
            state,pid,ticks = read(path)
            if process_ticks(host)==ticks and (host==proc/str(pid) or (
                    (home/".var/app").is_dir() and flatpak_matches(host,pid))):
                return state
        except errors:
            pass
        hint.clear()

    hosts = None
    for path in chain(folder.glob("*-frame-generation-*.json"), folder.glob("*-spatial-scaling-*.json")):
        try:
            state,pid,ticks = read(path)
            host = proc/str(pid)
            if process_ticks(host)!=ticks:
                if not (home/".var/app").is_dir():
                    continue
                # Several stale states can refer to the same game. Index /proc once.
                if hosts is None:
                    hosts = {}
                    with os.scandir(proc) as entries:
                        for candidate in entries:
                            if candidate.name.isdigit():
                                started = process_ticks(proc/candidate.name)
                                if started is not None:
                                    hosts.setdefault(started,[]).append(candidate.name)
                matches = (proc/name for name in hosts.get(ticks,()))
                host = next((p for p in matches if flatpak_matches(p,pid)
                             and process_ticks(p)==ticks),None)
                if host is None:
                    continue
            if hint is not None:
                hint.update(path=path,host=host)
            return state
        except errors:
            continue
    return {}


def require_idle_mako(home):
    if live_session(home,None):
        raise ValueError("Session MAKO active. Ferme le jeu avant de modifier le moteur.")


def validate_mako(factor, mode):
    if mode not in MODES or type(factor) is not int or factor not in (0,2,3,4,5):
        raise ValueError("Profil MAKO invalide.")


# Only remember a fingerprint and the start of our generated final table.
# No profile text or parsed TOML survives the call.
_last_profile = None


def scaling_options(opts):
    # Legacy Auto profiles may contain dormant manual values. Keep their actual launch settings.
    return (2.0, False) if opts["autoScale"] else (opts["scaleTenths"]/10, opts["supersampling"])


def profile_section(name, factor, mode, settings, output_limit=None):
    validate_mako(factor,mode)
    opts = partition_settings(tuning(settings), output_limit)
    scaling = "scaling_enabled = false"
    if opts["scaler"]:
        scale, supersampling = scaling_options(opts)
        scaling = f"""scaling_enabled = true
scaling_method = "mako"
scaling_factor = {scale:.1f}
scaling_sharpness = {opts["sharpness"]/100:.2f}
scaling_supersampling = {str(supersampling).lower()}
scaling_anti_aliasing = {str(opts["smaa"]).lower()}"""
    if opts["scalerOnly"]:
        # Keep the user's FG preferences in the manifest, not in the active pipeline.
        factor = 0
        opts = dict(TUNING, scalerOnly=True)
    return f'''[[profile]]
name = "{name}"
frame_generation_model = "mako-fg"
mako_fg_mode = "{mode}"
frame_generation_enabled = {"true" if factor else "false"}
frame_generation_provisioned = {str(not opts["scalerOnly"]).lower()}
{scaling}
multiplier = {multiplier(factor, opts)}
partitioned_real_fps = {opts["realFps"]}
adaptive_stable_cadence = {str(effective_smooth(opts)).lower()}
fg_camera_input = "{opts["camera"]}"
fg_movement_input = "{opts["movement"]}"
fg_motion_boost = "{opts["boost"]}"
adaptive = {str(opts["adaptive"] and bool(factor)).lower()}
adaptive_max_multiplier = {factor or 2}
target_fps = {opts["target"]}
adaptive_target_refresh_rate = false
base_fps_cap = {effective_cap(opts)}
gpu_headroom_percent = {opts["reserve"]}
'''


def profile(home, app, factor, mode, settings=None, *, legacy=False, output_limit=None, reload=False, private=False, digest=None):
    global _last_profile
    name = f"legion-{app}" if legacy else f"optimako-{app}"
    section = profile_section(name,factor,mode,settings,output_limit)
    if private:
        path = game_config(home,app)
        if not cleanup.safe(home,".config/mako-render/"+path.name):
            raise ValueError("Dossier MAKO inattendu.")
        path.parent.mkdir(parents=True,exist_ok=True)
        existed = path.exists()
        if existed and not cleanup.regular(home,".config/mako-render/"+path.name):
            raise ValueError("Dossier MAKO inattendu.")
        raw = path.read_bytes() if existed else b""
        if existed and hashlib.sha256(raw).hexdigest()!=digest:
            raise ValueError("Le profil a changé. Rouvre le panneau.")
        before = raw.decode("utf-8").replace("\r\n","\n")
        precision = str(tuning(settings)["fp16"]).lower()
        content = f'version = 2\ncurrent_profile = "{name}"\n[global]\nallow_fp16 = {precision}\n\n'+section
        validate_and_write(home,path,before,content,existed,reload=reload)
        return
    path = home / ".config/mako-render/conf.toml"
    path.parent.mkdir(parents=True, exist_ok=True)
    existed = path.exists()
    before = path.read_text() if existed else 'version = 2\ncurrent_profile = "mako"\n[global]\nallow_fp16 = true\n[[profile]]\nname = "mako"\n'
    previous = _last_profile
    if (previous and previous[:2]==(path,name) and existed and
            hashlib.sha256(before.encode()).digest()==previous[2]):
        prefix = before[:previous[3]]
    else:
        prefix = without_profile(before,name).rstrip()+"\n\n"
    content = prefix+section
    # Even identical files may need a reload when the renderer is out of sync.
    validate_and_write(home,path,before,content,existed,reload=reload)
    _last_profile = (path,name,hashlib.sha256(content.encode()).digest(),len(prefix))


TABLE = re.compile(r"(?m)^[ \t]*(\[\[?)[ \t]*([\w.-]+)[ \t]*\]\]?[ \t]*(?:#.*)?$")


def mako_document(text):
    if tomllib:
        try:
            doc = tomllib.loads(text)
        except (ValueError,RecursionError) as exc:
            raise ValueError("Configuration TOML MAKO invalide. Vérifie conf.toml.") from exc
    else:
        # Without a TOML parser only accept the flat format generated by MAKO.
        doc = {}
        section = None
        at_root = True
        for line in text.splitlines():
            if not line.strip() or line.lstrip().startswith("#"):
                continue
            header = TABLE.fullmatch(line)
            if header:
                at_root = False
            if header and header[2] == "profile" and header[1] == "[[":
                section = {}
                doc.setdefault("profile",[]).append(section)
            elif header and header[2] != "profile" and "." not in header[2]:
                section = None
            elif at_root and re.match(r"\s*current_profile\s*=",line):
                current=re.fullmatch(r"""\s*current_profile\s*=\s*(['"])([^'"\\]*)\1\s*(?:#.*)?""",line)
                if not current or "current_profile" in doc:
                    raise ValueError("Profil global MAKO non vérifiable.")
                doc["current_profile"]=current[2]
            elif match := re.fullmatch(r"""\s*name\s*=\s*(['"])([^'"]*)\1\s*(?:#.*)?""",line):
                if section is not None:
                    section["name"] = match[2]
            elif not re.fullmatch(r"""\s*[\w-]+\s*=\s*(?:"[^"]*"|'[^']*'|[\w.+-]+)\s*(?:#.*)?""",line):
                raise ValueError("Structure TOML non vérifiable avec cette version de Python.")
    profiles = doc.get("profile",[])
    if not isinstance(profiles,list) or any(not isinstance(p,dict) or not isinstance(p.get("name"),str) for p in profiles):
        raise ValueError("Profils MAKO illisibles. Vérifie conf.toml.")
    return doc


def mako_label(app,title):
    return f"OptiMako - {' '.join(title.split())} ({app})"


def update_mako_labels(folder, labels):
    """MAKO Decky v1 metadata. Leave profile selection and matching untouched."""
    path = folder/"profile-metadata.json"
    expected = _identity(path)
    if expected is None:
        doc = {"version":1,"profiles":{}}
    else:
        if not cleanup.regular(folder,path.name):
            return
        doc = json.loads(path.read_text(encoding="utf-8"))
        if (not isinstance(doc,dict) or doc.get("version") != 1
                or not isinstance(doc.get("profiles"),dict)):
            return
    profiles = doc["profiles"]
    changed = False
    for app,title in labels.items():
        if not isinstance(title,str) or not title.strip():
            continue
        key = f"optimako-{app}"
        entry = profiles.setdefault(key,{"kind":"manual","steam_app_id":None,"captured_processes":[]})
        if not isinstance(entry,dict) or entry.get("display_name") not in (None,"",key):
            continue
        entry["display_name"] = mako_label(app,title)
        changed = True
    if changed:
        atomic_write(path,(json.dumps(doc,indent=2,sort_keys=True,allow_nan=False)+"\n").encode(),expected=expected)


def without_profile(before,name):
    doc = mako_document(before)
    profiles = doc.get("profile",[])
    indices = [i for i,p in enumerate(profiles) if p["name"] == name]
    if not indices:
        return before
    # Keep unrelated text verbatim. A child table follows its most recent
    # [[profile]], even if a different top-level table intervenes.
    headers = list(TABLE.finditer(before))
    remove = False
    index = -1
    kept = [before[:headers[0].start()]] if headers else [before]
    for i,header in enumerate(headers):
        table = header[2]
        if table == "profile" and header[1] == "[[":
            index += 1
            remove = index in indices
        if not (remove and (table == "profile" or table.startswith("profile."))):
            end = headers[i+1].start() if i+1 < len(headers) else len(before)
            kept.append(before[header.start():end])
    after = "".join(kept)
    remaining = [p for p in profiles if p["name"] != name]
    if remaining:
        doc["profile"] = remaining
    else:
        del doc["profile"]
    if index+1 != len(profiles) or mako_document(after) != doc:
        raise ValueError("Impossible de préserver les autres profils MAKO. Configuration inchangée.")
    return after


def validate_and_write(home,path,before,content,existed,*,reload=False,guard=None):
    cli = next((p for p in (home/".local/bin/mako-cli", home/".local/share/mako-render/bin/mako-cli") if p.is_file()),None)
    if not cli:
        raise ValueError("Réinstalle MAKO pour valider les profils.")
    with tempfile.NamedTemporaryFile("w", dir=path.parent, suffix=".toml", delete=False) as f:
        f.write(content)
    tmp = Path(f.name)
    try:
        if subprocess.run([str(cli),"validate","-c",str(tmp)], env=amd._env(), stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=15).returncode:
            raise ValueError("MAKO a refusé le profil. Configuration inchangée.")
        if guard:
            guard()
        if path.is_symlink() or path.exists()!=existed or (existed and before!=path.read_text()):
            raise ValueError("Le profil a changé. Réessaie.")
        if existed and not reload and before==content:
            return
        if existed and path.name=="conf.toml":
            atomic_write(path.with_suffix(".toml.optimako.bak"),path.read_bytes())
        tmp.replace(path)
    finally:
        tmp.unlink(missing_ok=True)


def support_files(bundle, patch):
    """Use the same trusted DLL fingerprints for diagnostics and hook changes."""
    hashes = patch.get("hashes",{})
    same = (bundle/"version").is_file() and (bundle/"version").read_text().strip()==patch["version"]
    for raw in patch.get("files",[]):
        name = raw.replace("\\","/")
        expected = None
        if name.lower().endswith((".dll",".asi")):
            expected = hashes.get(raw) or hashes.get(name)
            if not expected and same and cleanup.regular(bundle/"OptiScaler",name):
                expected = amd.digest(bundle/"OptiScaler"/name)
        yield "OptiScaler/"+name,expected


def _identity(path):
    try:
        st = path.lstat()
    except FileNotFoundError:
        return None
    return st.st_dev, st.st_ino, st.st_size, st.st_mtime_ns, st.st_ctime_ns


def _check_unchanged(folder, originals):
    # Also compare directories: a new mod inside a folder we are about to
    # replace must not disappear along with the old installation.
    for name, identity in originals.items():
        if not cleanup.safe(folder,name) or _identity(folder/name)!=identity:
            raise ValueError(f"{name} a changé. Réessaie une fois le jeu fermé.")


def deploy(game, bundle, old, enable, hook=DEFAULT_HOOK, *, commit=None, defaults=False):
    mode = game.get("ref_mode","") if enable else ""
    if mode=="rise" and hook!=RISE_HOOK:
        raise ValueError("Rise avec REFramework nécessite d3d12.dll.")
    patcher = game.get("patcher") if enable else None
    bridge = enable and unity_bridge.matches(game)
    scale = game.get("urpScale",75) if bridge and unity_bridge.scalable(game["appid"]) else None
    ring = enable and str(game.get("appid"))==elden.APP
    prior_erss = (old or {}).get("erss")
    if ring and hook!="dxgi.dll":
        raise ValueError("Elden Ring nécessite dxgi.dll.")
    previous = old.get("hook",DEFAULT_HOOK) if old else hook
    if hook not in HOOKS or previous not in HOOKS:
        raise ValueError("Hook OptiScaler invalide.")
    dirs, archive, transient = [], [], {}
    old_files = (previous,) + SUPPORT if old else ()
    new_files = (hook,) + SUPPORT
    root = Path(game["install_path"]).resolve()
    target = Target()
    bg3 = str(game.get("appid")) == "1086940"
    if not game["install_found"] or not root.is_dir() or target._is_game_running(game):
        raise ValueError("Ferme le jeu et vérifie son dossier.")
    if (ring or prior_erss) and (root/"Game").is_dir() and not (root/"Game").is_symlink():
        with elden_launch.session_lock(root/"Game"):
            elden_launch.recover(root/"Game",game.get("erssHome",Path.home()))
    inventory = opti_cache.verified(bundle) if enable else None
    if patcher:
        candidate = Path(patcher)
        if (not op.matches(game,candidate,bundle.parent) or not candidate.is_file() or candidate.is_symlink()
                or not candidate.resolve().is_relative_to(root)):
            raise ValueError("La cible OptiPatcher a changé. Rouvre le profil.")
    if old:
        folder = Path(old["folder"]).resolve()
        if patcher and candidate.resolve().parent!=folder:
            raise ValueError("La cible OptiPatcher a changé de dossier. Vérifie le profil.")
        if not folder.is_relative_to(root) or not folder.is_dir():
            raise ValueError("Le jeu a changé de dossier.")
        cleanup.check_pending(folder)
        originals = {n:_identity(folder/n) for n in old_files}
        if prior_erss:
            originals.update({str(Path(elden.DIR)/rel):stamp for rel,stamp in elden.validate(folder,prior_erss,removing=not enable).items()})
            if (folder/elden.DIR).exists():
                old_files += (elden.DIR,)
        if old.get("reframework"):
            name = ref.filename(old["reframework"]["mode"])
            originals[name] = _identity(folder/name)
            if old["reframework"].get("config") and not (folder/ref.CONFIG).is_symlink():
                originals[ref.CONFIG] = _identity(folder/ref.CONFIG)
        managed = ref.check(folder,old,mode) if mode or old.get("reframework") else ()
        old_files += managed
        if any((folder/n).is_symlink() for n in old_files):
            raise ValueError("Lien symbolique inattendu.")
        if enable and hook != previous and any(p.name.casefold() == hook for p in folder.iterdir()):
            raise ValueError(f"{hook} existe déjà. Choisis un autre hook.")
        proxy = folder / previous
        if any((folder/n).exists() and not (folder/n).is_file() for n in (previous,"OptiScaler.ini")):
            raise ValueError("Fichier OptiScaler remplacé par un dossier ou un fichier spécial.")
        if proxy.exists() and amd.sha256_file(proxy) != old["proxy"]:
            raise ValueError(f"Le fichier {previous} a changé. Vérifie le dossier du jeu.")
        if (folder/"OptiScaler").exists() and not any(cleanup.regular(folder/"OptiScaler",marker) for marker in (".optimako-owned",".legion-owned")):
            raise ValueError("Le dossier OptiScaler a changé.")
        support = folder / "OptiScaler"
        # A MAKO-only change must leave a healthy OptiScaler installation intact.
        previous_ref = old.get("reframework") or {}
        same_ref = (not mode and not previous_ref) or (mode and previous_ref.get("mode")==mode
                    and previous_ref.get("build")==ref.active(bundle.parent/"reframework")[0] and ref.filename(mode) in managed)
        previous_op = old.get("patcher","")
        same_op = (bool(patcher)==bool(previous_op) and (not patcher or
                   (previous_op==op.active(bundle.parent)[0] and op.REL in old["files"]
                    and (folder/"OptiScaler.ini").is_file() and op.enabled(folder/"OptiScaler.ini",old,bundle))))
        same_bridge = not old.get("unityBridge")
        if bridge:
            same_bridge = (old.get("unityBridge")==unity_bridge.VERSION
                           and (scale is None or (unity_bridge.live_ready(old) and old.get("urpScale")==scale))
                           and {unity_bridge.ASI,unity_bridge.INI}.issubset(old["files"])
                           and cleanup.regular(folder,"OptiScaler.ini")
                           and op.enabled(folder/"OptiScaler.ini",old,bundle))
        same_erss = ring==bool(prior_erss) and not game.get("erssArchive")
        if ring:
            elden.check_conflicts(folder,prior_erss)
            same_erss = same_erss and elden.launcher_current(prior_erss)
        if (enable and same_erss and same_op and same_ref and same_bridge and proxy.is_file() and (folder/"OptiScaler.ini").is_file()
                and old["version"] == (bundle/"version").read_text().strip()
                and old["proxy"] == amd.sha256_file(bundle/"dxgi.dll")
                and all(cleanup.regular(support,n) for n in old["files"])):
            for name,expected in support_files(bundle,old):
                if expected and amd.digest(folder/name)!=expected:
                    raise ValueError(f"{name} a été modifié. Vérifie le dossier du jeu.")
            _check_unchanged(folder,originals)
            ini = folder / "OptiScaler.ini"
            managed_cfg = bool(mode and previous_ref.get("config"))
            with rollback_files(ini,*([folder/ref.CONFIG] if managed_cfg else [])) as mark:
                unchanged = amd.sha256_file(ini) == old["ini"]
                changed = enable_dx11(folder,bg3)
                if changed:
                    mark(ini)
                if managed_cfg:
                    changed = ref.separate_keys(folder,mark=mark) or changed
                    if ref.CONFIG in managed:
                        old = {**old,"reframework":{**previous_ref,"config":amd.sha256_file(folder/ref.CONFIG)}}
                if changed and unchanged:
                    old = {**old, "ini": amd.sha256_file(ini)}
                if hook != previous:
                    if any(p.name.casefold()==hook for p in folder.iterdir()):
                        raise ValueError(f"{hook} existe déjà. Choisis un autre hook.")
                    proxy.rename(folder/hook)
                    proxies = dict(old.get("proxies",{}))
                    proxies[previous] = sorted(set(proxies.get(previous,[])+[old["proxy"]]))
                    old = {**old, "hook":hook, "proxies":proxies}
                try:
                    if commit:
                        commit(old)
                except Exception:
                    if hook != previous:
                        if (proxy.exists() or proxy.is_symlink() or not cleanup.regular(folder,hook)
                                or amd.sha256_file(folder/hook)!=old["proxy"]):
                            raise ValueError(f"Retour arrière impossible. Vérifie {previous} et {hook} dans {folder}.")
                        (folder/hook).rename(proxy)
                    raise
            return old
        hashes = old.get("hashes",{})
        same_bundle = (bundle/"version").is_file() and (bundle/"version").read_text().strip()==old["version"]
        owned, subdirs = [], []
        listed = {n.replace("\\","/") for n in old["files"]}
        for path in support.rglob("*"):
            rel = path.relative_to(support).as_posix()
            name = "OptiScaler/"+rel
            known = rel in listed
            if not path.is_symlink() and path.is_dir() and any(
                    n.startswith(rel+"/") for n in listed | {"custom/","plugins/","logs/"}):
                if enable:
                    originals[name] = _identity(path)
                subdirs.append(name)
                continue
            log = rel.lower() in ("fakenvapi.log","optiscaler.log")
            if old.get("unityBridge") and rel==unity_bridge.LOG and cleanup.regular(folder,name):
                with path.open("rb") as stream:
                    log = b"UnityUpscalerBridge" in stream.read(4096)
            if not cleanup.regular(folder,name) or not (known or log):
                if enable:
                    raise ValueError("Fichier ajouté dans OptiScaler. Déplace-le avant de continuer.")
                continue
            originals[name] = _identity(path)
            expected = hashes.get(rel) or hashes.get(rel.replace("/","\\"))
            source = bundle/"OptiScaler"/rel
            if not expected and same_bundle and source.is_file():
                expected = amd.sha256_file(source)
            if expected and amd.sha256_file(path)!=expected:
                if rel.lower().endswith(".ini"):
                    archive.append(name)
                else:
                    raise ValueError(f"{rel} a été modifié. Déplace-le avant de continuer.")
            if not expected and not log and rel not in (".optimako-owned",".legion-owned"):
                raise ValueError(f"Origine de {rel} inconnue. Vérifie le dossier OptiScaler.")
            if log:
                transient[name] = path.stat()
            owned.append(name)
        if not enable:
            # Move only listed files. A user's mod may share this folder.
            old_files = tuple(n for n in old_files if n!="OptiScaler")+tuple(owned)
            dirs = sorted(subdirs,key=lambda name:name.count("/"),reverse=True)+["OptiScaler"]
        if (folder / "OptiScaler.ini").is_file():
            if amd.sha256_file(folder / "OptiScaler.ini") != old["ini"]:
                archive.append("OptiScaler.ini")
        if enable and old["version"] != (bundle/"version").read_text().strip():
            for n in cleanup.plan(folder,old,HOOKS)[0]:
                if n in cleanup.OPTI or (n.startswith("_storage_/") and Path(n).name in HOOKS):
                    transient[n] = (folder/n).stat()
                    old_files += (n,)
        if not enable:
            extra, empty = cleanup.plan(folder,old,HOOKS)
            dirs.extend(empty)
            # The transaction already holds DLLs and logs until commit. Only
            # settings need a persistent copy outside the game.
            for name in extra:
                if name in (ref.CONFIG, "ref_ui.ini"):
                    archive.append(name)
                else:
                    transient[name] = (folder/name).stat()
            old_files += tuple(n for n in extra if n not in old_files)
    else:
        folder, exe = target._guess_patch_target(game)
        folder = folder.resolve()
        if patcher and (not exe or candidate.resolve()!=exe.resolve()):
            raise ValueError("Exécutable OptiPatcher ambigu. Vérifie la cible.")
        if not exe or exe.is_symlink() or not exe.is_file() or not folder.is_relative_to(root):
            raise ValueError("Exécutable Windows introuvable.")
        selected_exe = _identity(exe)
        cleanup.check_pending(folder)
        managed = ref.check(folder,None,mode) if mode else ()
        names = {n.casefold() for n in new_files + ("FRAMEGEN_PATCH","OptiScaler.dll","amdxcffx64.dll")}
        if any(p.name.casefold() in names for p in folder.iterdir()) or external.inventory(folder)[0]:
            raise ValueError("Installation existante détectée. Retire le patch précédent avant de continuer.")
    if ring:
        if folder!=root/"Game" or not cleanup.regular(folder,"eldenring.exe"):
            raise ValueError("Exécutable Windows introuvable.")
        elden.check_conflicts(folder,prior_erss)
    with cleanup.FileSwap(folder,folder,"deploy") as swap:
        staged = swap.work/"new"
        staged.mkdir()
        if enable:
            opti_cache.stage(bundle,staged,hook,inventory)
            if is_nightly((bundle/"version").read_text().strip()):
                for name,digest in DRIVERS.items():
                    path = staged/"OptiScaler"/name
                    if not path.is_file() or amd.digest(path)!=digest:
                        raise ValueError(f"{name} absent ou incorrect. Réinstalle la nightly.")
            (staged/"OptiScaler/.optimako-owned").touch()
            enable_dx11(staged, bg3)
            patcher_version = op.stage(bundle.parent,staged,game,candidate) if patcher else ""
            if bridge:
                unity_bridge.stage(bundle.parent, staged, game["appid"], scale)
            ref_info = None
            if mode:
                ref_info = ref.stage(bundle.parent/"reframework",folder,staged,mode,managed)
                new_files += (ref.filename(mode),)
                if ref_info.get("config"):
                    new_files += (ref.CONFIG,)
            info = dict(folder=str(folder),files=[p.relative_to(staged/"OptiScaler").as_posix()
                        for p in (staged/"OptiScaler").rglob("*") if p.is_file()],
                        ini=amd.sha256_file(staged/"OptiScaler.ini"),hook=hook,proxy=amd.sha256_file(staged/hook),
                        version=(bundle/"version").read_text().strip())
            if ring:
                info["erss"] = elden.stage(staged,folder,game.get("erssArchive"),prior_erss)
                new_files += (elden.DIR,)
            if patcher_version:
                info["patcher"] = patcher_version
            if bridge:
                info["unityBridge"] = unity_bridge.VERSION
                if scale is not None:
                    info["urpScale"] = scale
            if bridge or patcher_version:
                info["asiAuto"] = op.auto_enabled((bundle/"OptiScaler.ini").read_bytes())
            info["hashes"] = {n:amd.digest(staged/"OptiScaler"/n) for n in info["files"]}
            if info["hashes"].get(amd.UPSCALER)!=amd.SHA412:
                raise ValueError("La copie FSR Lite a changé.")
            if old:
                if "preexisting" in old:
                    info["preexisting"] = old["preexisting"]
                if mode:
                    proxies = dict(old.get("proxies",{}))
                    proxies[previous] = sorted(set(proxies.get(previous,[])+[old["proxy"]]))
                    info["proxies"] = proxies
            else:
                info["preexisting"] = cleanup.snapshot(folder,HOOKS)
            if ref_info:
                prior = (old or {}).get("reframework") or {}
                if "config" not in ref_info and prior.get("config"):
                    ref_info["config"] = prior["config"]
                info["reframework"] = ref_info
            # Keep factory hashes in the manifest, so restored preferences are
            # still identified as custom on the next removal.
            if old or not defaults:
                new_files += restore.apply(bundle.parent,game.get("appid"),folder,staged,old,mode,bg3,info,archive)
            if (mode and old and previous_ref.get("config") and not (staged/ref.CONFIG).exists()
                    and cleanup.regular(folder,ref.CONFIG) and ref.CONFIG not in old.get("preexisting",[])
                    and b"REFrameworkConfig_MenuOpen=" in cleanup.header(folder/ref.CONFIG)):
                shutil.copy2(folder/ref.CONFIG,staged/ref.CONFIG)
                old_files += (ref.CONFIG,)
                new_files += (ref.CONFIG,)
            if mode and ref.separate_keys(staged):
                if "OptiScaler.ini" in info.get("restored",{}):
                    info["restored"]["OptiScaler.ini"][1] = amd.sha256_file(staged/"OptiScaler.ini")
                elif "OptiScaler.ini" not in archive:
                    info["ini"] = amd.sha256_file(staged/"OptiScaler.ini")
        if old and restore.unchanged(bundle.parent,game.get("appid"),folder,old,archive):
            transient.update({name:(folder/name).stat() for name in archive})
            archive = []
        with cleanup.archive(folder,archive,bundle.parent,game.get("appid"),inherit=not defaults) as backup:
            # Downloads and copying can take long enough for Steam to start the game.
            if target._is_game_running(game):
                raise ValueError("Le jeu a démarré. Installation annulée.")
            if not old:
                # The final running check refreshed the list. Reject a changed target.
                _,current_exe = target._guess_patch_target(game)
                if (current_exe!=exe or exe.is_symlink() or _identity(exe)!=selected_exe
                        or exe.parent.resolve()!=folder):
                    raise ValueError("La cible du jeu a changé. Rouvre le profil.")
            if backup:
                for n in archive:
                    if not cleanup.regular(folder,n) or amd.sha256_file(folder/n)!=amd.sha256_file(backup/n):
                        raise ValueError(f"{n} a changé. Réessaie une fois le jeu fermé.")
            for name, before in transient.items():
                now = (folder/name).lstat()
                if (not cleanup.regular(folder,name) or now.st_ino!=before.st_ino
                        or now.st_size!=before.st_size or now.st_mtime_ns!=before.st_mtime_ns
                        or now.st_ctime_ns!=before.st_ctime_ns):
                    raise ValueError(f"{name} a changé. Réessaie une fois le jeu fermé.")
            if old:
                _check_unchanged(folder, originals)
            swap.begin()
            try:
                for n in old_files:
                    if (folder/n).exists():
                        swap.save(n)
                if enable:
                    occupied = {p.name.casefold() for p in folder.iterdir()}
                    for n in new_files:
                        if n.casefold() in occupied or (folder/n).exists() or (folder/n).is_symlink():
                            raise ValueError(f"{n} existe déjà. Installation annulée.")
                        swap.publish(n)
                if commit:
                    commit(info if enable else None)
            except Exception:
                swap.undo()
                raise
    cleanup.prune(folder,dirs)
    return info if enable else None
