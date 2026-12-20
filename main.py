import asyncio
import json
import re
from pathlib import Path
import decky
from multifg import compatibility, daily, games, reframework as ref, releases, shortcuts, steam_library

HOME = Path(decky.DECKY_USER_HOME)
CACHE = Path(decky.DECKY_PLUGIN_RUNTIME_DIR)
SETTINGS = Path(decky.DECKY_PLUGIN_SETTINGS_DIR)
LOCK = asyncio.Lock()
JOB = {"busy":False, "message":""}
DAILY = daily.Daily(SETTINGS/"component-versions.json")


def records(app=None):
    tools = compatibility.steam_tools(HOME)
    result = [g for g in steam_library.installed_games(HOME,app) if g["install_found"]]
    for g in result:
        g["native"] = compatibility.is_native(g["install_path"],tools.get(g["appid"],""))
        g["ref_mode"] = "" if g["native"] else ref.plan(g["appid"])
    if app is not None and result:
        return {app:result[0]}
    for shortcut in shortcuts.all_shortcuts(HOME):
        key = str(shortcut["appid"])
        if app is None or key == app:
            g = shortcuts.picker_record(HOME,shortcut,tools.get(key,""))
            if not g["native"]:
                g["ref_mode"] = ref.plan(key,Path(shortcut["exe"]).name)
            result.append(g)
    return {str(g["appid"]):g for g in result}


def runner():
    return next((p for p in (HOME/".local/bin/mako-launch", HOME/".local/bin/mako-run") if p.is_file()),None)


def versions():
    opti = CACHE/"opti/version"
    mako = HOME/".local/share/mako-render/active-renderer.json"
    try:
        version = json.loads(mako.read_text())["version"] if runner() else ""
    except (OSError,ValueError,KeyError):
        version = ""
    stable = opti.read_text().strip() if opti.exists() else ""
    return {"opti":stable if re.fullmatch(r"\d+\.\d+\.\d+",stable) else "", "mako":version}


def state(app):
    if not re.fullmatch(r"[0-9]{1,10}",app):
        raise ValueError("Jeu invalide.")
    file = SETTINGS/f"game-{app}.json"
    return file, json.loads(file.read_text()) if file.exists() else {}


def apply(app, current, opti, mako, factor, mode, hdr=False, settings=None, hook="dxgi.dll"):
    settings = games.tuning(settings)
    games.override(hook)
    file, old = state(app)
    game = records(app).get(app)
    if not game:
        raise ValueError("Jeu introuvable.")
    if game.get("native") and opti:
        raise ValueError("OptiScaler nécessite un jeu Windows compatible.")
    mode_ref = game.get("ref_mode","") if opti else ""
    if mode_ref and not game.get("settled",True):
        raise ValueError("Attends la fin de l’installation ou de la vérification Steam.")
    if mode_ref and app in ("883710","952060","418370") and "non-rt" in game.get("branch",""):
        raise ValueError("Cette version non-RT du jeu nécessite un ancien REFramework.")
    if mode_ref=="rise":
        hook="d3d12.dll"
    if mako and not runner():
        raise ValueError("Installe MAKO.")
    if opti and not versions()["opti"]:
        raise ValueError("Installe OptiScaler.")
    original = old["original"] if old and current == old["written"] else current
    if not old:
        original = games.legacy_options(app, original)
    base = games.RUN.sub("",original)
    if old and current != old["written"] and old.get("opti"):
        previous = old["opti"]
        base = base.removeprefix(games.override(previous.get("hook","dxgi.dll"),
                                (previous.get("reframework") or {}).get("mode","")))
    base = re.sub(r"\bMAKO_PROFILE=(?:legion|optimako)-\d+ +","",base)
    import shlex
    for prefix in ("legion","optimako"):
        config_path = HOME / ".config/mako-render" / f"{prefix}-{app}.conf"
        base = base.replace("MAKO_LAUNCH_CONFIG="+shlex.quote(str(config_path))+" ","")
    config = None
    if mako:
        if Path(runner()).name == "mako-launch":
            config = games.launcher_config(HOME,app,hdr)
        elif hdr:
            raise ValueError("Mets à jour MAKO pour utiliser la compatibilité HDR.")
    launch = games.options(base,app,runner(),opti,mako,config,hook,mode_ref)
    SETTINGS.mkdir(parents=True,exist_ok=True)
    if mako:
        games.profile(HOME,app,factor,mode,settings)
    patch = old.get("opti")
    if (opti or patch) and not game.get("native"):
        patch = games.deploy(game,CACHE/"opti",patch,opti,hook)
    data = dict(opti=patch,mako=mako,factor=factor,mode=mode,hdr=hdr,settings=settings,hook=hook,original=base,written=launch)
    tmp = file.with_suffix(".tmp")
    tmp.write_text(json.dumps(data))
    tmp.replace(file)
    return {"launch":launch}


async def perform(kind):
    async with LOCK:
        try:
            # Revalidate the release and checksum at download time.
            asset = await asyncio.to_thread(releases.latest,kind)
            DAILY.latest[kind] = asset["version"]
            DAILY.save()
            if daily.action(versions()[kind],asset["version"],False) not in ("install","update"):
                JOB["message"] = "Aucune mise à jour nécessaire."
                return
            await asyncio.to_thread(releases.install,kind,asset,HOME,CACHE)
            if versions()[kind] != asset["version"]:
                raise ValueError("Installation à vérifier.")
            JOB["message"] = "Installation terminée."
        except Exception as exc:
            decky.logger.exception(kind)
            JOB["message"] = str(exc) if isinstance(exc,ValueError) else "Échec de l’installation. Consulte le journal Decky."
        finally:
            JOB["busy"] = False


class Plugin:
    async def library(self, app:str=""):
        if app and not re.fullmatch(r"[0-9]{1,10}",app):
            return []
        items = await asyncio.to_thread(records,app or None)
        return sorted([dict(id=i,name=g["name"],refMode=g.get("ref_mode",""),native=g.get("native",False),shortcut=g.get("non_steam",False)) for i,g in items.items()], key=lambda g:g["name"].casefold())

    async def status(self, wait:bool=False):
        if wait:
            # Await the existing operation once, without starting a second check.
            task = getattr(self,"job",None) if JOB["busy"] else DAILY.task
            if task and not task.done():
                await asyncio.shield(task)
        elif not JOB["busy"]:
            DAILY.ensure()
        installed = versions()
        return dict(**JOB, installed=installed, **DAILY.status(installed))

    async def claim_updates(self):
        return {} if JOB["busy"] else DAILY.claim(versions())

    async def check_component(self, kind:str):
        if JOB["busy"] or kind not in releases.SOURCES:
            return False
        DAILY.ensure()
        return DAILY.manual(kind)

    async def game(self, app:str):
        data = state(app)[1]
        ref_info = (data.get("opti") or {}).get("reframework") or {}
        return dict(refMode=ref_info.get("mode",""),settings=games.tuning(data.get("settings")),hook=data.get("hook","dxgi.dll"),
                    opti=bool(data.get("opti")), mako=data.get("mako",False),
                    version=(data.get("opti") or {}).get("version",""),
                    hdr=data.get("hdr",False),factor=data.get("factor",2),mode=data.get("mode","balanced"))

    async def update(self, kind:str):
        if kind not in releases.SOURCES or LOCK.locked() or JOB["busy"]:
            return False
        DAILY.ensure()
        if DAILY.running() or DAILY.status(versions())["actions"][kind] not in ("install","update"):
            return False
        JOB.update(busy=True,message="Téléchargement et vérification…")
        self.job = asyncio.create_task(perform(kind))
        return True

    async def live_mako(self, app:str, factor:int, mode:str, settings=None, require_session:bool=True):
        if LOCK.locked() or JOB["busy"]:
            return {"error":"Patiente pendant la modification."}
        async with LOCK:
            try:
                file, data = state(app)
                session = games.live_session(HOME,app)
                if not data.get("mako"):
                    return {"error":"Active MAKO et applique le profil au préalable."}
                if require_session and not session:
                    return {"error":"Aucune session MAKO détectée pour ce jeu."}
                legacy = f"MAKO_PROFILE=legion-{app} " in data.get("written","")
                previous = data["factor"], data["mode"], data.get("settings")
                settings = games.tuning(settings if settings is not None else previous[2])
                data.update(factor=factor,mode=mode,settings=settings)
                tmp = file.with_suffix(".tmp")
                tmp.write_text(json.dumps(data))
                try:
                    await asyncio.to_thread(games.profile,HOME,app,factor,mode,settings,legacy=legacy)
                    try:
                        tmp.replace(file)
                    except OSError:
                        await asyncio.to_thread(games.profile,HOME,app,*previous,legacy=legacy)
                        raise
                finally:
                    tmp.unlink(missing_ok=True)
                if not session:
                    return {}
                for _ in range(12):
                    await asyncio.sleep(0.12)
                    current = games.live_session(HOME,app)
                    if current.get("state_revision") != session.get("state_revision") and not (
                            current.get("pending") or {}).get("frame_generation_private"):
                        break
                pending = current.get("pending") or {}
                if pending.get("process_restart"):
                    return {"message":"Réglage enregistré. Relance le jeu pour l’activer."}
                applied = current.get("applied",{})
                if (not current or current.get("error") or pending.get("swapchain_recreation")
                        or applied.get("frame_generation_enabled") != bool(factor)
                        or (factor and not games.matches(applied,factor,settings))):
                    return {"message":"Réglage enregistré. Application en jeu non confirmée."}
                return {}
            except Exception as exc:
                decky.logger.exception("Réglage MAKO en jeu")
                return {"error":str(exc) if isinstance(exc,ValueError) else "Échec du réglage MAKO."}

    async def configure(self,app:str,current:str,opti:bool,mako:bool,factor:int,mode:str,hdr:bool=False,settings=None,hook:str="dxgi.dll"):
        if LOCK.locked() or JOB["busy"]:
            return {"error":"Patiente pendant la mise à jour."}
        async with LOCK:
            try:
                return await asyncio.to_thread(apply,app,current,opti,mako,factor,mode,hdr,settings,hook)
            except Exception as exc:
                decky.logger.exception("Profil")
                return {"error":str(exc) if isinstance(exc,ValueError) else "Impossible d’appliquer le profil. Consulte le journal Decky."}

    async def _main(self):
        try:
            await asyncio.to_thread(releases.enable_dx11, CACHE/"opti")
        except OSError:
            decky.logger.exception("Mise à jour du modèle DirectX 11")
        decky.logger.info("OptiMako prêt")

    async def _unload(self):
        if DAILY.running():
            await DAILY.task
        if getattr(self,"job",None):
            await self.job
