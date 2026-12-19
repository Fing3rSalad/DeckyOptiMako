import asyncio
import json
import re
from pathlib import Path
import decky
from multifg import games, releases, shortcuts, steam_library

HOME = Path(decky.DECKY_USER_HOME)
CACHE = Path(decky.DECKY_PLUGIN_RUNTIME_DIR)
SETTINGS = Path(decky.DECKY_PLUGIN_SETTINGS_DIR)
LOCK = asyncio.Lock()
JOB = {"busy":False, "message":""}
LATEST = {}


def records():
    result = [g for g in steam_library.installed_games(HOME) if g["install_found"]]
    for shortcut in shortcuts.all_shortcuts(HOME):
        result.append(shortcuts.picker_record(HOME,shortcut))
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


def apply(app, current, opti, mako, factor, mode, hdr=False):
    file, old = state(app)
    game = records().get(app)
    if not game:
        raise ValueError("Jeu introuvable.")
    if game.get("native") and opti:
        raise ValueError("OptiScaler nécessite un jeu Windows compatible.")
    if mako and not runner():
        raise ValueError("Installe MAKO.")
    if opti and not versions()["opti"]:
        raise ValueError("Installe OptiScaler.")
    original = old["original"] if old and current == old["written"] else current
    if not old:
        original = games.legacy_options(app, original)
    base = games.RUN.sub("",original)
    if old and current != old["written"] and old.get("opti"):
        base = base.removeprefix(games.OPTI)
    base = re.sub(r"\bMAKO_PROFILE=legion-\d+ +","",base)
    import shlex
    config_path = HOME / ".config/mako-render" / f"legion-{app}.conf"
    base = base.replace("MAKO_LAUNCH_CONFIG="+shlex.quote(str(config_path))+" ","")
    config = None
    if mako:
        if Path(runner()).name == "mako-launch":
            config = games.launcher_config(HOME,app,hdr)
        elif hdr:
            raise ValueError("Mets à jour MAKO pour utiliser la compatibilité HDR.")
    launch = games.options(base,app,runner(),opti,mako,config)
    SETTINGS.mkdir(parents=True,exist_ok=True)
    if mako:
        games.profile(HOME,app,factor,mode)
    patch = old.get("opti")
    if (opti or patch) and not game.get("native"):
        patch = games.deploy(game,CACHE/"opti",patch,opti)
    data = dict(opti=patch,mako=mako,factor=factor,mode=mode,hdr=hdr,original=base,written=launch)
    tmp = file.with_suffix(".tmp")
    tmp.write_text(json.dumps(data))
    tmp.replace(file)
    return {"launch":launch}


async def perform(kind):
    async with LOCK:
        try:
            errors = []
            for key in releases.SOURCES if kind == "check" else [kind]:
                try:
                    asset = await asyncio.to_thread(releases.latest,key)
                    LATEST[key] = asset["version"]
                    if kind != "check":
                        await asyncio.to_thread(releases.install,key,asset,HOME,CACHE)
                        if versions()[key] != asset["version"]:
                            raise ValueError("Installation à vérifier.")
                except Exception as exc:
                    decky.logger.exception(key)
                    errors.append(("OptiScaler" if key=="opti" else "MAKO")+" · "+
                                  (str(exc) if isinstance(exc,ValueError) else "Échec de la vérification ou de l’installation. Consulte le journal Decky."))
            JOB["message"] = " ".join(errors) or ("Vérification terminée." if kind=="check" else "Installation terminée.")
        finally:
            JOB["busy"] = False


class Plugin:
    async def library(self):
        items = await asyncio.to_thread(records)
        return sorted([dict(id=i,name=g["name"],native=g.get("native",False),shortcut=g.get("non_steam",False)) for i,g in items.items()], key=lambda g:g["name"].casefold())

    async def status(self):
        return dict(**JOB, installed=versions(), latest=LATEST.copy())

    async def game(self, app:str):
        data = state(app)[1]
        return dict(opti=bool(data.get("opti")), mako=data.get("mako",False),
                    version=(data.get("opti") or {}).get("version",""),
                    hdr=data.get("hdr",False),factor=data.get("factor",2),mode=data.get("mode","balanced"))

    async def update(self, kind:str):
        if kind not in ("check","opti","mako") or LOCK.locked() or JOB["busy"]:
            return False
        JOB.update(busy=True,message="Recherche des versions…" if kind=="check" else "Téléchargement et vérification…")
        self.job = asyncio.create_task(perform(kind))
        return True

    async def configure(self,app:str,current:str,opti:bool,mako:bool,factor:int,mode:str,hdr:bool=False):
        if LOCK.locked() or JOB["busy"]:
            return {"error":"Patiente pendant la mise à jour."}
        async with LOCK:
            try:
                return await asyncio.to_thread(apply,app,current,opti,mako,factor,mode,hdr)
            except Exception as exc:
                decky.logger.exception("Profil")
                return {"error":str(exc) if isinstance(exc,ValueError) else "Impossible d’appliquer le profil. Consulte le journal Decky."}

    async def _main(self):
        try:
            await asyncio.to_thread(releases.enable_dx11, CACHE/"opti")
        except OSError:
            decky.logger.exception("Mise à jour du modèle DirectX 11")
        decky.logger.info("Legion FrameGen prêt")

    async def _unload(self):
        if getattr(self,"job",None):
            await self.job
