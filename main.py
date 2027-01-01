import asyncio
import hashlib
import json
import re
import secrets
import subprocess
import time
from pathlib import Path, PureWindowsPath
import decky
from multifg import retention, shaders, plugin_update, unity_bridge, opti_wiki, elden, patreon
from multifg.defaults import DEFAULT_HOOK, DEFAULT_MODE, DEFAULT_FACTOR, RISE_HOOK
from multifg import external, optipatcher as op, maintenance, diagnostics, compatibility, daily, games, reframework as ref, releases, shortcuts, steam_library

HOME = Path(decky.DECKY_USER_HOME)
CACHE = Path(decky.DECKY_PLUGIN_RUNTIME_DIR)
SETTINGS = Path(decky.DECKY_PLUGIN_SETTINGS_DIR)
LOCK = asyncio.Lock()
JOB = {"busy":False, "message":""}
DAILY = daily.Daily(SETTINGS/"component-versions.json")


def records(app=None):
    tools = compatibility.steam_tools(HOME) if app else {}
    result = [g for g in steam_library.installed_games(HOME,app) if g["install_found"]]
    if app and result:
        g = result[0]
        candidates = []
        g["native"] = compatibility.is_native(g["install_path"],tools.get(g["appid"],""),executables=candidates)
        if not g["native"]:
            g["ref_mode"] = ref.plan(g["appid"],cache=CACHE/"reframework")
        g["patcher"] = op.detect(g,candidates,CACHE)
        g["_executables"] = candidates
        return {app:g}
    for shortcut in shortcuts.all_shortcuts(HOME):
        key = str(shortcut["appid"])
        if app is None:
            result.append(dict(appid=key,name=shortcut["name"] or Path(shortcut["exe"]).name or key,non_steam=True))
        elif key == app:
            g = shortcuts.picker_record(HOME,shortcut,tools.get(key,""))
            g["_shortcut_exe"] = shortcut["exe"]
            if not g["native"]:
                g["ref_mode"] = ref.plan(key,Path(shortcut["exe"]).name,CACHE/"reframework")
                candidates = []
                compatibility.is_native(g["install_path"],executables=candidates)
                g["patcher"] = op.detect(g,candidates,CACHE)
                g["_executables"] = candidates
            result.append(g)
    return {str(g["appid"]):g for g in result}


def runner():
    return next((p for p in (HOME/".local/bin/mako-launch", HOME/".local/bin/mako-run") if p.is_file()),None)


def versions():
    installed = {}
    for kind in releases.OPTI_KINDS:
        value = releases.cached_version(CACHE/kind)
        installed[kind] = value if releases.matches_kind(kind,value) else ""
    mako = HOME/".local/share/mako-render/active-renderer.json"
    try:
        version = json.loads(mako.read_text())["version"] if runner() else ""
    except (OSError,ValueError,KeyError,TypeError):
        version = ""
    if not daily.number(version):
        version = ""
    return dict(installed,patcher=op.active(CACHE)[0],ref=ref.installed(CACHE/"reframework"),mako=version)


def ensure_daily():
    installed = versions()
    DAILY.ensure(include_ref=bool(installed["ref"]),include_patcher=bool(installed["patcher"]),
                 include_nightly=bool(installed["nightly"]))


def valid_relative_name(name):
    if not isinstance(name,str) or "\0" in name:
        return False
    # Older manifests can use either path separator, even when read on Linux.
    path = PureWindowsPath(name)
    return bool(path.parts) and not path.anchor and ".." not in path.parts


def profile_path(app):
    if not isinstance(app,str) or not re.fullmatch(r"[0-9]{1,10}",app):
        raise ValueError("Jeu invalide.")
    return SETTINGS/f"game-{app}.json"


def state(app):
    file = profile_path(app)
    if file.is_symlink() or (file.exists() and not games.cleanup.regular(SETTINGS,file.name)):
        raise ValueError("Fichier de profil inattendu. Vérifie les réglages OptiMako.")
    if not file.exists():
        return file, {}
    try:
        data = json.loads(file.read_text(encoding="utf-8"))
        if not isinstance(data,dict) or not all(isinstance(data.get(k),str) for k in ("original","written")):
            raise ValueError
        patch = data.get("opti")
        if patch:
            if (not isinstance(patch,dict) or not isinstance(patch.get("folder"),str)
                    or not Path(patch["folder"]).is_absolute() or not isinstance(patch.get("files"),list)
                    or not all(valid_relative_name(n) for n in patch["files"])
                    or not all(isinstance(patch.get(k),str) for k in ("version","ini","proxy"))):
                raise ValueError
            games.override(patch.get("hook",DEFAULT_HOOK))
            if "erss" in patch and (app!=elden.APP or not isinstance(patch["erss"],dict)
                    or not isinstance(patch["erss"].get("hashes"),dict)
                    or not all(valid_relative_name(n) for n in patch["erss"]["hashes"])
                    or not elden.RELEASE.fullmatch(str(patch["erss"].get("archive","")))):
                raise ValueError
            meta = patch.get("reframework")
            if meta and (not isinstance(meta,dict) or meta.get("mode") not in ("rise","standard")
                         or not isinstance(meta.get("sha"),str)):
                raise ValueError
        games.tuning(data.get("settings"))
        games.validate_mako(data.get("factor",DEFAULT_FACTOR),data.get("mode",DEFAULT_MODE))
        return file,data
    except (ValueError,TypeError,RecursionError) as exc:
        raise ValueError("Profil illisible. Le fichier existant est conservé.") from exc


def profile_snapshot(app):
    file = profile_path(app)
    before = games._identity(file)
    file,data = state(app)
    if games._identity(file)!=before:
        raise ValueError("Le profil a changé. Rouvre le panneau.")
    return file,data,before


def cleanup_disabled_mako(app=None):
    try:
        if maintenance.mako_journal(CACHE):
            return
        candidates = [app] if app else [p.stem[5:] for p in SETTINGS.glob("game-*.json")
                                       if re.fullmatch(r"game-[0-9]{1,10}",p.stem)]
        for candidate in candidates:
            try:
                maintenance.prune_private(HOME,candidate,profile_snapshot)
            except (OSError,ValueError,RecursionError):
                continue
        maintenance.prune_disabled_mako(HOME,profile_snapshot,app)
        if app:
            file,data,identity = profile_snapshot(app)
            # Elden Ring removes its TOML separately. Shaders can also be disabled
            # while leaving frame generation or scaling enabled.
            if (data.get("shaderDigest") and "pending_from" not in data and
                    (data.get("eldenReset") or (data.get("mako") and not data["settings"].get("shaders")))
                    and maintenance.remove_shader(HOME,app,file,data,identity)):
                games.atomic_write(file,json.dumps(data).encode(),expected=identity)
    except (OSError,ValueError,RecursionError,subprocess.SubprocessError):
        # A failed optional cleanup must not undo the confirmed Steam options.
        decky.logger.warning("Nettoyage des profils MAKO reporté",exc_info=True)


def sync_mako_labels(labels=None):
    """Backfill existing profiles at startup, or label a newly applied profile."""
    folder = HOME/".config/mako-render"
    try:
        if labels is None:
            if not games.cleanup.regular(folder,"conf.toml"):
                return
            labels = {}
            doc = games.mako_document((folder/"conf.toml").read_text(encoding="utf-8"))
            for profile in doc.get("profile",[]):
                key = profile["name"]
                match = re.fullmatch(r"optimako-([0-9]{1,10})",key)
                if not match:
                    continue
                try:
                    _,data = state(match[1])
                except (ValueError,OSError):
                    continue
                # Protected profiles may remain visible after disabling MAKO.
                labels[match[1]] = data.get("name")
        if labels:
            games.update_mako_labels(folder,labels)
    except (OSError,ValueError,RecursionError):
        # Decky labels are optional and must never invalidate a successful apply.
        decky.logger.warning("Libellés MAKO inchangés",exc_info=True)


def write_shader(path,data,settings):
    raw = shaders.render(HOME,settings)
    games.atomic_write(path,raw)
    data["shaderDigest"] = hashlib.sha256(raw).hexdigest()


def save_profile(file, data, app, *, expected, config=None, legacy=False, output_limit=None, reload=False, write_shaders=True, partition_opts=None):
    """Write MAKO first, then the Decky manifest. Undo only our own changes."""
    private = data.get("privateToml",False)
    conf = games.game_config(HOME,app) if private else HOME/".config/mako-render/conf.toml"
    backup = conf.with_suffix(".toml.optimako.bak")
    paths = ([conf] if private else [conf,backup]) if data["mako"] else []
    shader_file = shaders.path(HOME,app) if write_shaders and data["mako"] and (data.get("settings") or {}).get("shaders") else None
    if shader_file:
        paths.append(shader_file)
    if config:
        paths.append(config)
    with games.rollback_files(*paths) as mark:
        if data["mako"]:
            games.profile(HOME,app,data["factor"],data["mode"],partition_opts or data["settings"],legacy=legacy,output_limit=output_limit,reload=reload,
                          private=private,digest=data.get("tomlDigest"))
            mark(conf)
            if private:
                data["tomlDigest"] = games.amd.sha256_file(conf)
            elif backup.exists():
                mark(backup)
        if shader_file:
            write_shader(shader_file,data,data["settings"])
            mark(shader_file)
        if config:
            games.launcher_config(HOME,app,data["hdr"],data.get("zink",False),digest=data.get("launcherDigest"))
            mark(config)
            data["launcherDigest"] = games.amd.sha256_file(config)
        games.atomic_write(file,json.dumps(data).encode(),expected=expected)


def has_integration(data):
    return bool(data.get("opti") or data.get("mako") or "pending_from" in data)


def integration_list():
    """Snapshot for a single confirmation. Unreadable profiles must not vanish from the report."""
    rows = []
    for path in sorted(SETTINGS.glob("game-*.json")):
        match = re.fullmatch(r"game-([0-9]{1,10})\.json",path.name)
        if not match:
            continue
        app = match[1]
        try:
            before = games._identity(path)
            _,data = state(app)
            if not has_integration(data):
                continue
            token = games.amd.sha256_file(path)
            if games._identity(path)!=before:
                raise ValueError("Profil modifié.")
            name = data.get("name")
            rows.append(dict(id=app,name=name if isinstance(name,str) and name else "Jeu "+app,token=token))
        except (ValueError,OSError):
            rows.append(dict(id=app,name="Jeu "+app,token=""))
    return rows


def disable_integration(app,current,token):
    if not isinstance(current,str) or not token:
        raise ValueError("Profil ou options Steam indisponibles.")
    file,data = state(app)
    identity = games._identity(file)
    if not has_integration(data) or games.amd.sha256_file(file)!=token:
        raise ValueError("Profil modifié depuis la confirmation.")
    if games.live_session(HOME,app):
        raise ValueError("Session MAKO active. Ferme le jeu.")
    if current not in (data["written"],data["original"],data.get("pending_from")):
        raise ValueError("Options Steam modifiées. Désactive ce profil individuellement.")
    return apply(app,current,False,False,data.get("factor",DEFAULT_FACTOR),data.get("mode",DEFAULT_MODE),
                 hdr=data.get("hdr",False),zink=data["zink"] if "zink" in data else games.default_zink(HOME),settings=data.get("settings"),hook=data.get("hook",DEFAULT_HOOK),
                 expected_identity=identity)


def apply(app, current, opti, mako, factor, mode, hdr=False, settings=None, hook=DEFAULT_HOOK, reset=False, confirmed=None, channel=None, *, zink=False, expected_identity=None, urp_scale=None, erss=None, wide=None):
    if not isinstance(current,str) or not all(type(v) is bool for v in (opti,mako,hdr,zink,reset)):
        raise ValueError("Options de profil invalides.")
    if reset:
        zink = False
        opti,mako,factor,mode,hdr,settings,hook = False,False,DEFAULT_FACTOR,DEFAULT_MODE,False,None,DEFAULT_HOOK
    settings = games.tuning(settings)
    settings["presentDiagnostics"] = False  # Retire beta15 logging on explicit reapply.
    games.validate_mako(factor,mode)
    games.override(hook)
    file, old, prior_profile = profile_snapshot(app)
    if mako and opti and settings["scaler"]:
        raise ValueError("Options de profil invalides.")
    if not reset and not mako and old.get("mako") and any(games.tuning(old.get("settings"))[k] for k in ("scaler","shaders")):
        # Retain the exact previous configuration for safe removal after Steam confirms.
        settings = games.tuning(old.get("settings"))
        factor, mode = old.get("factor",DEFAULT_FACTOR), old.get("mode",DEFAULT_MODE)
    prior_channel = releases.profile_channel(old)
    if reset:
        channel = "stable"
    elif channel is None or not opti:
        channel = prior_channel
    kind = releases.cache_key(channel)
    if expected_identity is not None and prior_profile!=expected_identity:
        raise ValueError("Profil modifié. Réessaie.")
    game = records(app).get(app)
    removing = not game
    if removing:
        if opti or mako:
            raise ValueError("Jeu absent. Désactive tous les composants avant d’appliquer.")
        game = maintenance.removal_target(HOME,app,old)
    if game.get("native") and opti:
        raise ValueError("OptiScaler nécessite un jeu Windows compatible.")
    if game.get("native") and old.get("opti"):
        # A previous Proton setup may still be present after switching to Linux.
        # Never follow a redirected path into a different installation.
        saved = Path(old["opti"]["folder"])
        if (not game.get("install_path") or not saved.is_dir() or saved.resolve()!=saved
                or not saved.is_relative_to(Path(game["install_path"]).resolve())):
            raise ValueError("Ancien dossier Windows introuvable. Vérifie le jeu avant le retrait.")
    if app==elden.APP and not removing:
        game = dict(game,erssHome=HOME)
    if app==elden.APP and opti:
        hook = "dxgi.dll"
        prior = (old.get("opti") or {}).get("erss")
        if wide is None:
            wide = old.get("wide",True)
        installed = elden.fg_version(prior.get("archive")) if prior else ()
        if type(wide) is not bool or (erss is not None and
                (not elden.fg_version(erss) or elden.fg_version(erss)<installed)):
            raise ValueError("Options de profil invalides.")
        archive = None
        if erss or not installed:
            files = elden.available(HOME)
            archive = files.get(erss) if erss else next(iter(files.values()),None)
            if not archive:
                raise ValueError("Place l’archive officielle ERSS-FG dans Téléchargements puis applique le profil.")
        game = dict(game,erssArchive=archive,wide=wide)
    elif erss and app!=elden.APP:
        raise ValueError("Options de profil invalides.")
    mode_ref = game.get("ref_mode","") if opti else ""
    scale = None
    if not reset and unity_bridge.scalable(app) and unity_bridge.matches(game):
        scale = unity_bridge.valid_scale(old.get("urpScale",75) if urp_scale is None or not opti else urp_scale)
        game = dict(game,urpScale=scale)
    if (opti or old.get("opti")) and not game.get("settled",True):
        raise ValueError("Attends la fin de l’installation ou de la vérification Steam.")
    if mode_ref and ref.incompatible_branch(app,game.get("branch","")):
        raise ValueError("Cette version non-RT du jeu nécessite un ancien REFramework.")
    if mode_ref=="rise":
        hook=RISE_HOOK
    binary = runner() if mako else None
    if mako and not binary:
        raise ValueError("Installe MAKO.")
    if opti and not old.get("opti"):
        found,location,_,_=external.scan(game,current)
        if found:
            if location:
                games.cleanup.check_pending(location)
            raise ValueError("OptiScaler externe détecté. Retire cette installation avant de continuer.")
    if opti and not versions()[kind]:
        raise ValueError("Installe OptiScaler.")
    base = games.original_options(app,current,old,HOME)
    folder = HOME/".config/mako-render"
    config = folder/f"optimako-{app}.conf" if binary and binary.name=="mako-launch" else None
    exe = game.get("_shortcut_exe","")
    # Decky's generated mako-run has no launcher.conf parser. Pass Zink to
    # the sandbox only when we can identify and wrap the Flatpak launch.
    flatpak_zink = bool(mako and zink and binary.name=="mako-run" and games.shared_renderer(HOME)
                        and ((exe in games.FLATPAK_BIN and games.flatpak_run(base))
                             or games.flatpak_export(exe,HOME)))
    if mako and zink and not flatpak_zink and (not config or b"enable_zink" not in binary.read_bytes()):
        raise ValueError("Mets à jour MAKO Renderer pour utiliser Zink avec OpenGL.")
    if mako and hdr and not config:
        raise ValueError("Mets à jour MAKO pour utiliser la compatibilité HDR.")
    if mako and re.search(r"\bMAKO_(?:CONFIG|ENV|NO_FP16|PRESENT_DIAGNOSTICS)=",base):
        raise ValueError("Options MAKO illisibles. Vérifie les propriétés Steam.")
    prepared,wrapper = games.flatpak_options(base,HOME,exe,zink=flatpak_zink,app=app) if mako else (base,"")
    shader_file = None
    if mako and settings["shaders"]:
        if (not config or not all((HOME/".local"/lib/"vkbasalt/libvkbasalt.so").is_file()
                                  for lib in ("lib","lib32"))):
            raise ValueError("Shaders MAKO introuvables. Réinstalle MAKO Renderer.")
        shader_file = shaders.path(HOME,app)
    launch = games.options(prepared,app,binary,opti,mako,config,hook,mode_ref,
                           wide=game.get('wide',True),shader_config=shader_file,toml=games.game_config(HOME,app),
                           flatpak=bool(wrapper or (exe in games.FLATPAK_BIN and games.flatpak_run(base))))
    if wrapper:
        launch = launch.replace("%command%",wrapper+"%command%",1)

    ignore = old.get("ignore_backup")
    if ignore:
        backups = games.cleanup.archives(CACHE,app)
        if not backups or backups[0].name!=ignore:
            ignore = None

    def commit(patch):
        # Keep the previous game files until both MAKO and the manifest are durable.
        data = dict(name=game.get("name"),build=game.get("build",""),opti=patch,mako=mako,factor=factor,mode=mode,hdr=hdr,zink=zink,settings=settings,
                    hook=hook,channel=channel,original=base,written=launch)
        if mako or old.get("privateToml"):
            data["privateToml"] = True
            if old.get("tomlDigest"):
                data["tomlDigest"] = old["tomlDigest"]
        if not (mako and settings["shaders"]):
            digest = maintenance.shader_digest(HOME,app,old)
            if digest:
                data["shaderDigest"] = digest
        launcher_digest = maintenance.launcher_digest(HOME,app,old)
        if launcher_digest:
            data["launcherDigest"] = launcher_digest
        if app!=elden.APP:
            source = maintenance.legacy_source(HOME,app,old)
            if source and (reset or (not mako and "makoBeforeReset" in old)):
                data["makoBeforeReset"] = source
            elif source and data.get("privateToml"):
                data["legacyMako"] = source
        if app==elden.APP and not reset:
            data["wide"] = game.get("wide",old.get("wide",True))
        if scale is not None:
            data["urpScale"] = scale
        if wrapper:
            data["flatpak_wrapper"] = wrapper
        if reset:
            backups = games.cleanup.archives(CACHE,app)
            if backups:
                data["ignore_backup"] = backups[0].name
        elif ignore:
            data["ignore_backup"] = ignore
        if launch!=current:
            data["pending_from"] = current
        if removing and maintenance.removal_target(HOME,app,old)!=game:
            raise ValueError("Installation Steam modifiée. Rouvre le profil.")
        if games._identity(file)!=prior_profile:
            raise ValueError("Le profil a changé. Rouvre le panneau.")
        if games.live_session(HOME,app):
            raise ValueError("Session MAKO active. Ferme le jeu avant de modifier le profil.")
        if reset and app==elden.APP:
            data["eldenReset"] = True
            with elden.reset_prefix(HOME,game), elden.reset_settings(HOME,private=old.get("privateToml",False)):
                save_profile(file,data,app,expected=prior_profile)
        else:
            save_profile(file,data,app,expected=prior_profile,config=config)

    if opti or (old.get("opti") and (not removing or game["install_found"])):
        with diagnostics.preserve_replaced(game,CACHE,app,old.get("opti"),confirmed if opti else None):
            games.deploy(game,CACHE/(kind if opti else releases.cache_key(prior_channel)),old.get("opti"),opti,hook,commit=commit,defaults=bool(ignore))
    else:
        commit(None)
    if launch==current and ((not mako and (old.get("mako") or old.get("makoBeforeReset")))
                           or (mako and not settings["shaders"] and (old.get("settings") or {}).get("shaders"))):
        cleanup_disabled_mako(app)
    if reset and app==elden.APP:
        patreon.reset(HOME)
        for backup in games.cleanup.archives(CACHE,app):
            games.cleanup._retire(backup)
    return {"launch":launch}


def write_live_scale(app, percent):
    unity_bridge.valid_scale(percent)
    file,data,expected = profile_snapshot(app)
    patch = data.get("opti") or {}
    if not unity_bridge.scalable(app) or not unity_bridge.live_ready(patch):
        raise ValueError("Ferme le jeu et réapplique le profil OptiScaler.")
    game = records(app).get(app,{})
    folder = Path(patch["folder"])
    root = folder/"OptiScaler"
    ini = root/unity_bridge.INI
    if (not unity_bridge.matches(game) or not game.get("install_found") or not game.get("settled",True)
            or folder.resolve()!=folder or not folder.is_relative_to(Path(game["install_path"]).resolve())
            or not all(games.cleanup.regular(folder,"OptiScaler/"+n)
                       for n in (".optimako-owned",unity_bridge.INI,unity_bridge.ASI))
            or games.amd.digest(root/unity_bridge.ASI)!=unity_bridge.LIVE_SHA):
        raise ValueError("Ferme le jeu et réapplique le profil OptiScaler.")
    games.cleanup.check_pending(folder)
    identity = games._identity(ini)
    if not identity or identity[2]>65536 or games.amd.sha256_file(ini)!=patch["hashes"].get(unity_bridge.INI):
        raise ValueError("Configuration UnityUpscalerBridge modifiée. Vérifie le profil.")
    content,token = unity_bridge.change_scale(ini.read_bytes(),percent)
    patch["urpScale"] = data["urpScale"] = percent
    patch["hashes"][unity_bridge.INI] = hashlib.sha256(content).hexdigest()
    # Commit the preference before publishing the command read by the bridge.
    with games.rollback_files(file) as mark:
        games.atomic_write(file,json.dumps(data).encode(),expected=expected)
        mark(file)
        games.atomic_write(ini,content,expected=identity)
    return root, token


def external_journal(app):
    if not isinstance(app,str) or not re.fullmatch(r"[0-9]{1,10}",app):
        raise ValueError("Jeu invalide.")
    path = SETTINGS/f"external-{app}.json"
    if path.is_symlink() or (path.exists() and not path.is_file()):
        raise ValueError("Journal de nettoyage inattendu.")
    return path


def external_action(app,current,kind,token,*,prepare=False,record=None):
    file,data=state(app)
    identity=games._identity(file)
    game=records(app).get(app)
    if not isinstance(current,str) or not game or games.live_session(HOME,app):
        raise ValueError("Jeu absent ou encore actif.")
    plan=external.plan(game,current,data,kind)
    if plan["folder"]:
        games.cleanup.check_pending(Path(plan["folder"]))
    if not token:
        return dict(token=plan["token"],launch=plan["launch"],files=list(plan["files"]))
    if plan["token"]!=token:
        raise ValueError("Installation modifiée depuis la confirmation.")
    def verify():
        if (file.is_symlink() or games._identity(file)!=identity or games.live_session(HOME,app)
                or (game.get("install_path") and games.Target()._is_game_running(game))):
            raise ValueError("Jeu lancé ou profil modifié. Nettoyage annulé.")
    def commit():
        verify()
        if data and current!=plan["launch"]:
            updated=dict(data,original=plan["original"],written=plan["launch"])
            if updated!=data:
                games.atomic_write(file,json.dumps(updated).encode())
    verify()
    if prepare:
        path = external_journal(app)
        if path.exists():
            raise ValueError("Nettoyage en attente. Rouvre le panneau.")
        operation = secrets.token_hex(16)
        entry = dict(operation=operation,kind=kind,current=current,launch=plan["launch"],
                     token=token,files=plan["files"],folder=str(plan["folder"] or ""),phase="prepared")
        games.atomic_write(path,json.dumps(entry).encode())
        return dict(operation=operation,launch=plan["launch"])
    external.preserve(CACHE,app,plan["folder"],plan["files"],current,commit,record)
    return dict(launch=plan["launch"])


def external_step(app,operation,step):
    # Called under LOCK. Recovery fences any delayed commit before touching Steam.
    path = external_journal(app)
    if not path.exists():
        raise ValueError("Aucun nettoyage en attente pour ce jeu.")
    entry = json.loads(path.read_text(encoding="utf-8"))
    if not operation or entry["operation"] != operation:
        raise ValueError("Opération de nettoyage différente. Rouvre le panneau.")
    def mark(phase):
        entry["phase"] = phase
        games.atomic_write(path,json.dumps(entry).encode())
    if step == "discard" and entry["phase"] == "prepared":
        path.unlink()
        return {}
    if step == "commit" and entry["phase"] == "prepared":
        mark("started")
        def record(name):
            entry["backup"]=name
            mark("started")
        try:
            external_action(app,entry["current"],entry["kind"],entry["token"],record=record)
        except ValueError as exc:
            entry["detail"]=str(exc)
            mark("started")
            raise
        mark("done")
        return dict(launch=entry["launch"])
    if step == "resolve":
        if entry["phase"] != "done":
            # A crash during removal may leave a partial backup. Never reactivate
            # the launcher unless the original profile and all files still match.
            mark("cancelled")
            try:
                preview = external_action(app,entry["current"],entry["kind"],"")
                unchanged = preview["token"] == entry["token"] and preview["launch"] == entry["launch"]
            except ValueError:
                unchanged = False
            if not unchanged:
                mark("conflict")
                detail=entry.get("detail","")
                if entry.get("backup") and not detail:
                    detail="Sauvegarde dans external-backups/"+entry["backup"]+"/."
                return dict(phase="conflict",detail=detail)
        return dict(phase=entry["phase"],current=entry["current"],launch=entry["launch"])
    if step == "ack" and entry["phase"] in ("done","cancelled","conflict"):
        if entry["phase"] == "conflict":
            path.replace(path.with_name(f"external-{app}-conflict-{secrets.token_hex(8)}.json"))
        else:
            path.unlink()
        return {}
    raise ValueError("Nettoyage déjà traité ou annulé.")


async def perform(kind):
    async with LOCK:
        try:
            # Revalidate the release and checksum at download time.
            current = versions()[kind]
            asset = await asyncio.to_thread(releases.latest,kind)
            if daily.action(current,asset["version"],False) not in ("install","update"):
                DAILY.record(kind,asset["version"])
                JOB.update(message="Aucune mise à jour nécessaire.",until=time.monotonic()+4)
                return
            if kind=="mako":
                await asyncio.to_thread(games.require_idle_mako,HOME)
            await asyncio.to_thread(maintenance.install,kind,asset,HOME,CACHE,current,releases.install)
            if (await asyncio.to_thread(versions))[kind] != asset["version"]:
                raise ValueError("Installation à vérifier.")
            DAILY.record(kind,asset["version"])
            JOB.update(message="Installation terminée.",until=time.monotonic()+4)
        except Exception as exc:
            decky.logger.exception(kind)
            JOB["message"] = str(exc) if isinstance(exc,ValueError) else "Échec de l’installation. Consulte le journal Decky."
        finally:
            JOB["busy"] = False


class Plugin:
    async def opti_compatibility(self, title: str):
        return await asyncio.to_thread(opti_wiki.lookup, CACHE, title, releases._page)

    async def plugin_release(self, confirmed: str = ""):
        try:
            return await asyncio.to_thread(plugin_update.run, HOME, decky.DECKY_PLUGIN_VERSION, confirmed)
        except ValueError as exc:
            return dict(status="error", message=str(exc))
        except (subprocess.SubprocessError, RuntimeError):
            return dict(status="error", message="Publication GitHub inaccessible. Vérifie la connexion et l’accès public au dépôt.")
        except OSError:
            return dict(status="error", message="Vérifie curl, le dossier de téléchargement et l’espace disponible.")

    async def library(self, app:str=""):
        if app and not re.fullmatch(r"[0-9]{1,10}",app):
            return []
        items = await asyncio.to_thread(records,app or None)
        if app and not items and 0<int(app)<2**31:
            try:
                _,data = await asyncio.to_thread(state,app)
            except (OSError,ValueError):
                # Load the profile in the panel so game() can surface the actual read error.
                return [dict(id=app,name="Jeu Steam "+app,native=False,shortcut=False,removalOnly=True)]
            if data:
                return [dict(id=app,name=data.get("name") or "Jeu "+app,native=False,shortcut=False,removalOnly=True)]
        return sorted([dict(id=i,name=g["name"],patcher=bool(g.get("patcher")),refMode=g.get("ref_mode",""),native=g.get("native",False),shortcut=g.get("non_steam",False)) for i,g in items.items()], key=lambda g:g["name"].casefold())

    async def status(self, wait:bool=False):
        if wait:
            # Await the existing operation once, without starting a second check.
            task = getattr(self,"job",None) if JOB["busy"] else DAILY.task
            if task and not task.done():
                await asyncio.shield(task)
        elif not JOB["busy"]:
            ensure_daily()
        installed = versions()
        remaining=JOB.get("until",0)-time.monotonic()
        msg=JOB["message"] if not JOB.get("until") or remaining>0 else ""
        return dict(busy=JOB["busy"],message=msg,expires=max(0,int(remaining*1000)),
                    repairRef="" if installed["ref"] else ref.damaged_version(CACHE/"reframework"),
                    recoverMako=maintenance.previous(CACHE,"mako") if not JOB["busy"] and maintenance.mako_journal(CACHE) else "",
                    installed=installed, **DAILY.status(installed))

    async def recover_mako(self,version:str):
        if LOCK.locked() or JOB["busy"] or DAILY.running():
            return "Action indisponible."
        async with LOCK:
            try:
                await asyncio.to_thread(maintenance.recover_mako,HOME,CACHE,version)
                if versions()["mako"]!=version:
                    return "Vérifie la version restaurée."
                JOB.update(message="",until=0)
                return ""
            except (OSError,ValueError,KeyError) as exc:
                return str(exc) if isinstance(exc,ValueError) else "Restauration impossible."

    async def integrations(self):
        async with LOCK:
            return await asyncio.to_thread(integration_list)

    async def disable_profile(self,app:str,current:str,token:str):
        if LOCK.locked() or JOB["busy"]:
            return {"error":"Modification en cours. Réessaie."}
        async with LOCK:
            try:
                return await asyncio.to_thread(disable_integration,app,current,token)
            except ValueError as exc:
                return {"error":str(exc)}
            except Exception:
                decky.logger.exception("Désactivation du profil")
                return {"error":"Retrait impossible. Consulte le journal Decky."}

    async def cleanup_shortcut(self,app:str,token:str):
        if LOCK.locked() or JOB["busy"]:
            return "Modification en cours."
        async with LOCK:
            try:
                file,data=state(app)
                await asyncio.to_thread(maintenance.orphan_shortcut,HOME,SETTINGS,CACHE,records,app,file,data,token)
                return ""
            except ValueError as exc:
                return str(exc)
            except Exception:
                decky.logger.exception("Raccourci supprimé")
                return "Nettoyage impossible. Vérifie le dossier du jeu."

    async def orphan_profiles(self):
        return await asyncio.to_thread(maintenance.orphans,HOME,SETTINGS,records)

    async def forget_profile(self,app:str,token:str):
        if LOCK.locked() or JOB["busy"]:
            return "Action indisponible."
        async with LOCK:
            try:
                await asyncio.to_thread(maintenance.forget,HOME,SETTINGS,records,app,token)
                return ""
            except (OSError,ValueError) as exc:
                return str(exc) if isinstance(exc,ValueError) else "Nettoyage impossible."

    async def claim_updates(self):
        return {} if JOB["busy"] else DAILY.claim(versions())

    async def check_component(self, kind:str):
        if JOB["busy"] or kind not in releases.SOURCES:
            return False
        ensure_daily()
        return DAILY.manual(kind)

    async def erss_patreon(self,app:str):
        if app!=elden.APP:
            return False
        return await asyncio.to_thread(patreon.prepare,HOME)

    async def erss_archives(self,app:str):
        if app!=elden.APP:
            return []
        data = state(app)[1]
        installed = elden.fg_version(((data.get("opti") or {}).get("erss") or {}).get("archive"))
        return [name for name in await asyncio.to_thread(elden.available,HOME)
                if elden.fg_version(name)>installed]

    async def preflight(self,app:str,current:str,opti:bool,mako:bool,hook:str):
        try:
            data = state(app)[1]
            return await asyncio.to_thread(diagnostics.preflight,HOME,app,current,data,opti,mako,hook,records)
        except (ValueError,OSError) as exc:
            return str(exc)

    async def external_cleanup(self,app:str,current:str,kind:str,token:str,step:str="preview",operation:str=""):
        if LOCK.locked() or JOB["busy"]:
            return {"error":"Modification en cours."}
        async with LOCK:
            try:
                if step == "preview" and not token:
                    return await asyncio.to_thread(external_action,app,current,kind,"")
                if step == "prepare" and token:
                    return await asyncio.to_thread(external_action,app,current,kind,token,prepare=True)
                return await asyncio.to_thread(external_step,app,operation,step)
            except ValueError as exc:
                return {"error":str(exc)}
            except Exception:
                decky.logger.exception("Nettoyage externe")
                return {"error":"Nettoyage interrompu. Vérifie les fichiers et les sauvegardes."}

    async def game(self, app:str,running:bool=False,current=None):
        try:
            data = state(app)[1]
            journal = external_journal(app)
            operation = None
            if not running and journal.exists():
                entry = json.loads(journal.read_text(encoding="utf-8"))
                operation = entry.get("operation") if isinstance(entry,dict) else None
                if not isinstance(operation,str) or not re.fullmatch(r"[a-f0-9]{32}",operation):
                    raise ValueError("Journal de nettoyage illisible. Vérifie les options Steam.")
        except (ValueError,OSError) as exc:
            return {"error":str(exc) if isinstance(exc,ValueError) else "Lecture du profil impossible."}
        ref_info = (data.get("opti") or {}).get("reframework") or {}
        check = await asyncio.to_thread(diagnostics.inspect,HOME,CACHE,app,data,running)
        if app==elden.APP:
            check.update(wide=data.get("wide",True),erssVersion=((data.get("opti") or {}).get("erss") or {}).get("archive",""))
        if unity_bridge.scalable(app):
            check.update(urpScale=data.get("urpScale",75),urpLive=unity_bridge.live_ready(data.get("opti") or {}))
        if operation:
            check["cleanupOperation"] = operation
        settings=games.tuning(data.get("settings"))
        if not data.get("mako"):
            settings.update(scaler=False, scalerOnly=False, shaders=False)
        hz = check.pop("displayHz",None)
        if not (type(hz) in (float,int) and games.FPS["targetMin"] <= hz <= games.FPS["targetMax"]):
            hz = await asyncio.to_thread(maintenance.refresh_rate) if data.get("mako") or not running else None
        check["refreshEstimated"] = hz is None
        if hz is not None:
            settings["refresh"]=round(hz)
        if not data and not running:
            settings["target"]=settings["refresh"]
        if not running and data.get("opti") and check["note"] and not check["repair"]:
            game=(await asyncio.to_thread(records,app)).get(app,{})
            if game.get("settled",True) and game.get("build") and data.get("build")!=game["build"]:
                changed=await asyncio.to_thread(diagnostics.replacements,CACHE,data["opti"])
                if changed:
                    check.update(repair=True,replaced=changed,note="DLL remplacée. Vérifie les fichiers avant réparation.")
        if not running and isinstance(current,str) and not (data.get("opti") and data.get("mako")):
            try:
                game = (await asyncio.to_thread(records,app)).get(app)
                check["external"]=await asyncio.to_thread(external.inspect,game,current,data)
                if game and data.get("mako") and not check["repair"]:
                    base = data["original"]
                    prepared,wrapper = await asyncio.to_thread(games.flatpak_options,base,HOME,game.get("_shortcut_exe",""))
                    if (prepared!=base or wrapper) and games.flatpak_flags(HOME,app=app if data.get("privateToml") else None,diagnostics=settings["presentDiagnostics"]) not in data["written"]:
                        check.update(repair=True,note="Réapplique le profil pour donner accès à MAKO dans Flatpak.")
            except (OSError,ValueError):
                check["note"]=check.get("note") or "Intégrations externes non vérifiables."
        channel = releases.profile_channel(data)
        if app==elden.APP and not data and releases.matches_kind("nightly",releases.cached_version(CACHE/"nightly")):
            channel = "nightly"
        return dict(**check,needsToml=bool(data.get("mako") and not data.get("privateToml")),channel=channel,patcherVersion=(data.get("opti") or {}).get("patcher",""),refVersion=ref.version(ref_info.get("build")),unconfirmed="pending_from" in data,refMode=ref_info.get("mode",""),settings=settings,hook=data.get("hook",DEFAULT_HOOK),
                    opti=bool(data.get("opti")), mako=data.get("mako",False),
                    version=(data.get("opti") or {}).get("version",""),
                    hdr=data.get("hdr",False),zink=data["zink"] if "zink" in data else games.default_zink(HOME),factor=data.get("factor",DEFAULT_FACTOR),mode=data.get("mode",DEFAULT_MODE))

    async def cleanup_backups(self,token:str):
        if not isinstance(token,str) or JOB["busy"] or LOCK.locked():
            return dict(error="busy")
        async with LOCK:
            try:
                return await asyncio.to_thread(retention.manual,CACHE,SETTINGS,token)
            except (OSError,ValueError,RecursionError):
                return dict(error="failed")

    async def confirm_launch(self,app:str,current:str):
        async with LOCK:
            file,data = state(app)
            if data.get("written")!=current:
                return False
            if "pending_from" in data:
                del data["pending_from"]
                games.atomic_write(file,json.dumps(data).encode())
                if data.get("mako") is False or (data.get("shaderDigest") and not data["settings"].get("shaders")):
                    await asyncio.to_thread(cleanup_disabled_mako,app)
            if data.get("opti"):
                try:
                    await asyncio.to_thread(retention.after_replacement,CACHE,SETTINGS,app,data)
                except (OSError,ValueError,KeyError,TypeError,RecursionError):
                    decky.logger.warning("Sauvegarde externe conservée pour %s",app,exc_info=True)
            if app==elden.APP and data.get("eldenReset") and not data.get("opti") and not data.get("mako"):
                if not games.cleanup.archives(CACHE,app):
                    file.unlink()
            return True

    async def update(self, kind:str):
        if kind not in releases.SOURCES or LOCK.locked() or JOB["busy"]:
            return False
        ensure_daily()
        if DAILY.running() or DAILY.status(versions())["actions"][kind] not in ("install","update"):
            return False
        JOB.update(busy=True,until=0,message="Téléchargement et vérification…")
        self.job = asyncio.create_task(perform(kind))
        return True

    async def sync_partition(self, app:str, limit:int):
        """Only update the effective renderer profile. Never persist a Steam cap as a preference."""
        if type(limit) is not int or not (limit == 0 or 2 <= limit <= games.FPS["targetMax"]):
            return "skip"
        if LOCK.locked() or JOB["busy"]:
            return "retry"
        async with LOCK:
            try:
                file,data,identity = profile_snapshot(app)
                if not data.get("mako") or not data.get("factor") or "pending_from" in data:
                    return "skip"
                opts = games.tuning(data.get("settings"))
                if opts["scalerOnly"] or not opts["realFps"]:
                    return "skip"
                session = await asyncio.to_thread(games.live_session,HOME,app)
                applied = session.get("applied",{})
                if not applied.get("frame_generation_enabled") or session.get("error") or any((session.get("pending") or {}).values()):
                    return "retry"
                hz = session.get("display_refresh_hz")
                if type(hz) in (float,int) and games.FPS["targetMin"] <= hz <= games.FPS["targetMax"]:
                    opts["refresh"] = round(hz)
                effective = games.partition_settings(opts,limit)
                if (applied.get("partitioned_real_fps") == effective["realFps"] and
                        applied.get("multiplier") == games.multiplier(data["factor"],effective)):
                    return "ok"
                legacy = f"MAKO_PROFILE=legion-{app} " in data.get("written","")
                if data.get("privateToml"):
                    await asyncio.to_thread(save_profile,file,data,app,expected=identity,output_limit=limit,
                                            reload=True,write_shaders=False,partition_opts=opts)
                else:
                    await asyncio.to_thread(games.profile,HOME,app,data["factor"],data.get("mode",DEFAULT_MODE),
                                            opts,legacy=legacy,output_limit=limit,reload=True)
                return "written"
            except Exception:
                decky.logger.exception("Synchronisation de la limite Steam")
                return "failed"

    async def live_mako(self, app:str, factor:int, mode:str, settings=None, require_session:bool=True, steam_limit=None):
        if LOCK.locked() or JOB["busy"]:
            return {"error":"Patiente pendant la modification.","retry":True}
        async with LOCK:
            try:
                file, data, prior_profile = profile_snapshot(app)
                hint = {}
                session = await asyncio.to_thread(games.live_session,HOME,app,hint=hint)
                if "pending_from" in data:
                    return {"error":"Confirme les options Steam avant de modifier MAKO."}
                if not data.get("mako"):
                    return {"error":"Active MAKO et applique le profil au préalable."}
                legacy = f"MAKO_PROFILE=legion-{app} " in data.get("written","")
                previous = data.get("settings")
                settings = games.tuning(settings if settings is not None else previous)
                old = games.tuning(previous)
                if any(settings[k] != old[k] for k in ("shaders","fp16","presentDiagnostics","scaler","scalerOnly",
                                                        "autoScale","scaleTenths","supersampling")):
                    return {"error":"Options de profil invalides."}
                shader_edit = any(settings[k] != old[k] for k in old if k.startswith("shader"))
                if shader_edit and not settings["shaders"]:
                    return {"error":"Options de profil invalides."}
                # vkBasalt watches its own file. Shader-only games need no FG/scaler session.
                if (settings["shaders"] and (shader_edit or not session)
                        and factor == data.get("factor",DEFAULT_FACTOR) and mode == data.get("mode",DEFAULT_MODE)
                        and all(settings[k] == old[k] for k in old if k != "refresh" and not k.startswith("shader"))):
                    settings["refresh"] = old["refresh"]
                    shader_file = shaders.path(HOME,app)
                    if shaders.prefix(shader_file) not in data.get("written",""):
                        return {"error":"Options de profil invalides."}
                    with games.rollback_files(shader_file) as mark:
                        write_shader(shader_file,data,settings)
                        mark(shader_file)
                        data["settings"] = settings
                        games.atomic_write(file,json.dumps(data).encode(),expected=prior_profile)
                    return {}
                if require_session and not session:
                    return {"error":"Aucune session MAKO détectée pour ce jeu."}
                hz = session.get("display_refresh_hz")
                limit = session.get("partitioned_output_limit_fps")
                if session and type(steam_limit) is int and (steam_limit == 0 or 2 <= steam_limit <= games.FPS["targetMax"]):
                    limit = steam_limit
                display = {}
                if not settings["scalerOnly"] and settings["realFps"]:
                    if type(hz) in (float,int) and games.FPS["targetMin"] <= hz <= games.FPS["targetMax"]:
                        settings["refresh"] = round(hz)
                        display.update(refresh=round(hz))
                    display.update(outputLimit=limit)
                smaa_changed = settings["smaa"] != old["smaa"]
                sharpness_changed = settings["sharpness"] != old["sharpness"]
                scaler_edit = settings["scaler"] and (smaa_changed or sharpness_changed)
                fg_edit = not settings["scalerOnly"] and (
                    factor != data.get("factor",DEFAULT_FACTOR) or mode != data.get("mode",DEFAULT_MODE)
                    or any(settings[k] != old[k] for k in old if not k.startswith("shader") and k not in ("smaa","sharpness","refresh")))
                data.update(factor=factor,mode=mode,settings=settings)
                await asyncio.to_thread(save_profile,file,data,app,expected=prior_profile,legacy=legacy,
                                        output_limit=limit,reload=bool(session),write_shaders=shader_edit)
                if not session:
                    return {}
                saved = games._identity(file)
            except Exception as exc:
                decky.logger.exception("Réglage MAKO en jeu")
                return {"error":str(exc) if isinstance(exc,ValueError) else "Échec du réglage MAKO."}

        # A saved profile stays saved even if the renderer disappears during confirmation.
        unconfirmed = dict(display,message="Réglage enregistré. Application en jeu non confirmée.")
        try:
            spatial_seen = False
            for _ in range(25 if scaler_edit else 12):
                await asyncio.sleep(0.12)
                current = await asyncio.to_thread(games.live_session,HOME,app,hint=hint)
                if not current or any(current.get(k)!=session.get(k) for k in ("pid","process_start_ticks","context")):
                    return unconfirmed
                pending = current.get("pending") or {}
                if pending.get("process_restart"):
                    return dict(display,message="Réglage enregistré. Relance le jeu pour l’activer.")
                revision = current.get("state_revision")
                if revision is None or revision == session.get("state_revision"):
                    continue
                if scaler_edit:
                    # A reload can publish the requested profile before the spatial pass is ready.
                    spatial_seen = True
                    display["spatial"] = diagnostics.spatial_status(current)
                    spatial = current.get("spatial_scaling") or {}
                    applied = current.get("applied",{})
                    if pending.get("spatial_private") or pending.get("swapchain_recreation") or current.get("error"):
                        continue
                    # At native resolution or 1x MAKO can legitimately bypass scaling.
                    if (smaa_changed or sharpness_changed) and not display["spatial"]["active"]:
                        continue
                    if smaa_changed and (spatial.get("anti_aliasing_active") is not settings["smaa"]
                            or applied.get("scaling_anti_aliasing") is not settings["smaa"]):
                        continue
                    if sharpness_changed and abs(applied.get("scaling_sharpness",-1) - settings["sharpness"]/100) > 0.001:
                        continue
                if (scaler_edit and not fg_edit) or not pending.get("frame_generation_private"):
                    break
            else:
                if spatial_seen:
                    return dict(display,message=unconfirmed["message"])
                return dict(display,message="Réglage enregistré. Aucune nouvelle confirmation de MAKO.")
            if saved != games._identity(file):
                return unconfirmed
            applied = current.get("applied",{})
            if scaler_edit and not fg_edit:
                return display
            if settings["realFps"]:
                display.update(appliedReal=applied.get("partitioned_real_fps"), appliedMultiplier=applied.get("multiplier"))
            if (current.get("error") or pending.get("swapchain_recreation") or pending.get("frame_generation_policy")
                    or (factor and current.get("frame_generation_active") is False)
                    or applied.get("mako_fg_mode",mode)!=mode
                    or applied.get("frame_generation_enabled") != bool(factor)
                    or (factor and not games.matches(applied,factor,games.partition_settings(settings,limit)))):
                return dict(display,message=unconfirmed["message"])
            for key,field in (("camera","fg_camera_input"),("movement","fg_movement_input"),("boost","fg_motion_boost")):
                # Renderer 5.8 omits these fields. A fresh reload is enough unless
                # the renderer explicitly reports a conflicting value.
                if settings[key] != old[key] and field in applied and applied[field] != settings[key]:
                    return unconfirmed
            return display
        except Exception:
            decky.logger.exception("Confirmation MAKO")
            return unconfirmed

    async def live_scale(self, app:str, percent:int):
        try:
            async with LOCK:
                root,token = await asyncio.to_thread(write_live_scale,app,percent)
            return {"confirmed":await asyncio.to_thread(unity_bridge.confirmed,root,token,percent)}
        except (ValueError,OSError,KeyError,TypeError) as exc:
            return {"error":str(exc) if isinstance(exc,ValueError) else "Échelle de rendu non enregistrée."}

    async def configure(self,app:str,current:str,opti:bool,mako:bool,factor:int,mode:str,hdr:bool=False,settings=None,hook:str=DEFAULT_HOOK,reset:bool=False,confirmed=None,channel=None,zink:bool=False,urp_scale=None,erss=None,wide=None):
        if LOCK.locked() or JOB["busy"]:
            return {"error":"Patiente pendant la mise à jour."}
        async with LOCK:
            try:
                first_patcher = opti and not op.active(CACHE)[0]
                result = await asyncio.to_thread(apply,app,current,opti,mako,factor,mode,hdr,settings,hook,reset,confirmed,channel,zink=zink,urp_scale=urp_scale,erss=erss,wide=wide)
                if first_patcher and (version:=op.active(CACHE)[0]):
                    DAILY.latest["patcher"] = version
                    DAILY.save()
                return result
            except Exception as exc:
                decky.logger.exception("Profil")
                return {"error":str(exc) if isinstance(exc,ValueError) else "Impossible d’appliquer le profil. Consulte le journal Decky."}

    async def _main(self):
        async with LOCK:
            await asyncio.to_thread(cleanup_disabled_mako)
            await asyncio.to_thread(sync_mako_labels)
        await asyncio.to_thread(patreon.retire_beta12,HOME)
        try:
            maintenance.split_channels(CACHE)
        except (OSError,ValueError):
            decky.logger.exception("Séparation des caches OptiScaler")
        for kind in (*releases.OPTI_KINDS,"mako"):
            try:
                await asyncio.to_thread(maintenance.retire_snapshot,HOME,CACHE,kind)
            except (OSError,ValueError,TypeError,KeyError):
                decky.logger.warning("Sauvegarde conservée pour %s",kind,exc_info=True)
        try:
            await asyncio.to_thread(ref.bootstrap,CACHE/"reframework")
            # Prime the digest cache off the Decky event loop.
            await asyncio.to_thread(ref.installed,CACHE/"reframework")
        except (OSError,ValueError):
            decky.logger.exception("Initialisation du catalogue REFramework")
        try:
            await asyncio.to_thread(op.bootstrap,CACHE)
        except (OSError,ValueError):
            decky.logger.exception("Initialisation du catalogue OptiPatcher")
        # Templates are immutable. DX11 defaults are applied to the staged game copy.
        decky.logger.info("OptiMako prêt")

    async def _unload(self):
        if DAILY.running():
            await DAILY.task
        if getattr(self,"job",None):
            await self.job
