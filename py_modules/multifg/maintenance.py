"""Maintenance explicite, sans tâche de fond."""
import json
import os
from pathlib import Path
from .defaults import FPS
import re
import shutil
import tempfile
import subprocess
from . import releases, cleanup, opti_cache, fsr4lite as amd, games, steam_library, shortcuts


def refresh_rate():
    env = dict(amd._env(), DISPLAY=os.environ.get("DISPLAY") or ":0", LC_ALL="C")
    try:
        text = subprocess.check_output(["xrandr","--current"],env=env,timeout=1.5,
                                       stderr=subprocess.DEVNULL,text=True)
        rates = []
        primary = False
        for line in text.splitlines():
            if line and not line[0].isspace():
                primary = " connected primary " in line+" "
            elif match := re.search(r"\s(\d+(?:\.\d+)?)\*",line):
                rate = min(FPS["targetMax"],max(FPS["targetMin"],round(float(match[1]))))
                if primary:
                    return rate
                rates.append(rate)
        if rates:
            return rates[0]
    except (OSError,ValueError,subprocess.SubprocessError):
        pass
    return None


MAKO = "share/mako-render/"
FILES = MAKO+"installer/installed-files.sha256"
ACTIVE = MAKO+"active-renderer.json"


def allowed(kind, name):
    if not name or Path(name).as_posix()!=name or ".." in Path(name).parts or Path(name).is_absolute():
        return False
    if kind!="mako":
        return False
    return name.startswith((
        "bin/mako-",MAKO,"lib/mako-fg/","lib32/mako-fg/","lib/libmako-","lib32/libmako-",
        "lib/vkbasalt/","lib32/vkbasalt/","share/doc/mako-render/",
        "share/applications/io.github.eugeniosegala.mako","share/vulkan/implicit_layer.d/VkLayer_MAKO_"
    )) or (name.startswith("share/icons/hicolor/") and "io.github.eugeniosegala.mako" in name)


def inventory(kind, root):
    if root.is_symlink():
        raise ValueError("Dossier de composant inattendu.")
    if kind in releases.OPTI_KINDS:
        files = opti_cache.verified(root)
        if not releases.matches_kind(kind,releases.cached_version(root)):
            raise ValueError("Version du cache OptiScaler incompatible avec le canal.")
        return files
    else:
        if not cleanup.regular(root,FILES):
            raise ValueError("Inventaire MAKO introuvable. Mise à jour annulée.")
        paths = {FILES:None,ACTIVE:None}
        for line in (root/FILES).read_text().splitlines():
            sha,sep,name = line.partition("  ")
            if not sep or not allowed(kind,name) or not re.fullmatch("[0-9a-f]{64}",sha):
                raise ValueError("Inventaire MAKO non reconnu.")
            paths[name]=sha
    for name,expected in paths.items():
        if not cleanup.regular(root,name):
            raise ValueError(f"{name} absent ou inattendu.")
        sha = amd.sha256_file(root/name)
        if expected and sha!=expected:
            raise ValueError(f"{name} a été modifié. Mise à jour annulée.")
        paths[name]=sha
    return paths


def previous(cache, kind):
    if kind not in (*releases.OPTI_KINDS,"mako"):
        return ""
    base=cache/("previous-"+kind)
    try:
        if not base.is_symlink() and cleanup.regular(base,"snapshot.json"):
            v=json.loads((base/"snapshot.json").read_text())["version"]
            if isinstance(v,str) and (releases.matches_kind(kind,v) or (kind=="mako" and re.fullmatch(r"v?\d+\.\d+\.\d+",v))):
                return v
    except (OSError,ValueError,KeyError,TypeError):
        pass
    return ""


def split_channels(cache):
    """Move legacy nightly bundles once, without touching any game or profile."""
    for old,new,version in (
        ("opti","nightly",releases.cached_version(cache/"opti")),
        ("previous-opti","previous-nightly",""),
    ):
        src, dest = cache/old, cache/new
        if old=="previous-opti" and not src.is_symlink() and cleanup.regular(src,"snapshot.json"):
            meta=json.loads((src/"snapshot.json").read_text())
            version=meta.get("version") if isinstance(meta,dict) else None
        if releases.is_nightly(version):
            if dest.exists() or dest.is_symlink():
                raise ValueError("Deux caches Nightly détectés. Vérifie les données OptiMako.")
            src.rename(dest)


def root_for(kind,home,cache):
    return cache/kind if kind in releases.OPTI_KINDS else home/".local"


def checked_snapshot(kind,base):
    """Only retire a complete snapshot containing exactly the generated tree."""
    if base.is_symlink() or not cleanup.regular(base,"snapshot.json"):
        raise ValueError(f"Sauvegarde non reconnue dans {base}.")
    original=cleanup.tree_stamp(base)
    meta=json.loads((base/"snapshot.json").read_text())
    saved=inventory(kind,base/"files")
    if not saved or not isinstance(meta,dict) or saved!=meta.get("files"):
        raise ValueError(f"Sauvegarde incomplète ou modifiée dans {base}.")
    # MAKO's inventory deliberately ignores unrelated files in ~/.local.
    # Its backup, unlike the live installation, must have no extra entries.
    files={Path("snapshot.json"),*(Path("files")/name for name in saved)}
    dirs={parent for path in files for parent in path.parents}
    pending=[base]
    while pending:
        for path in pending.pop().iterdir():
            rel=path.relative_to(base)
            if not path.is_symlink():
                if rel in dirs and path.is_dir():
                    pending.append(path)
                    continue
                if rel in files and path.is_file():
                    continue
            raise ValueError(f"Élément inattendu dans la sauvegarde. Vérifie {path}.")
    if cleanup.tree_stamp(base)!=original:
        raise ValueError(f"Sauvegarde modifiée pendant la vérification dans {base}.")
    return saved,original


def mako_journal(cache):
    pending=[p for p in cache.glob(".optimako-snapshot-mako-*")
             if not p.is_symlink() and cleanup.regular(p,"pending")]
    if len(pending)==1 and cleanup.regular(pending[0],"install.json"):
        return pending[0]
    return None


def lock_install(stream):
    if os.name=="posix":
        import fcntl
        try:
            fcntl.flock(stream,fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            raise ValueError("Installation MAKO encore en cours.")


def known_files(root,saved):
    # Never trust a partially written installer inventory to select more paths.
    found={}
    for name in saved:
        if root.is_symlink() or not cleanup.safe(root,name):
            raise ValueError(f"Chemin MAKO inattendu. Vérifie {name}.")
        if (root/name).exists():
            if not cleanup.regular(root,name):
                raise ValueError(f"Fichier MAKO inattendu. Vérifie {name}.")
            found[name]=amd.sha256_file(root/name)
    return found


def install(kind,asset,home,cache,current,installer):
    if kind=="mako":
        games.require_idle_mako(home)
    if kind in (*releases.OPTI_KINDS,"mako"):
        cleanup.check_pending(cache,"snapshot-"+kind)
        cleanup.check_pending(cache if kind in releases.OPTI_KINDS else home/".local","restore-"+kind)
    if kind in releases.OPTI_KINDS:
        existing = releases.cached_version(cache/kind)
        if (cache/kind).is_symlink() or ((cache/kind).exists() and
                (existing!=current or not releases.matches_kind(kind,existing))) or (
                "version" in asset and not releases.matches_kind(kind,asset["version"])):
            raise ValueError("Cache OptiScaler incompatible avec le canal demandé.")
    if not current or kind not in (*releases.OPTI_KINDS,"mako"):
        return installer(kind,asset,home,cache)
    cache.mkdir(parents=True,exist_ok=True)
    root=root_for(kind,home,cache)
    dest=cache/("previous-"+kind)
    if dest.is_symlink() or (dest.exists() and not previous(cache,kind)):
        raise ValueError("Sauvegarde précédente non reconnue.")
    with cleanup.FileSwap(cache,cache,"snapshot-"+kind) as swap:
        stage=swap.work/"new"/dest.name
        files=inventory(kind,root)
        if kind in releases.OPTI_KINDS:
            asset = dict(asset,previous_inventory=files)
        for name,sha in files.items():
            target=stage/"files"/name
            target.parent.mkdir(parents=True,exist_ok=True)
            shutil.copy2(root/name,target)
            if amd.sha256_file(target)!=sha:
                raise ValueError("Sauvegarde du composant incomplète.")
        (stage/"snapshot.json").write_text(json.dumps(dict(version=current,files=files)))
        # Save before invoking the external installer so a failed update is recoverable.
        swap.begin()
        try:
            if dest.exists():
                checked_snapshot(kind,dest)
                swap.save(dest.name)
            swap.publish(dest.name)
        except Exception:
            swap.undo()
            raise
        journal=None
        def start_install():
            nonlocal journal
            if inventory(kind,root)!=files:
                raise ValueError("MAKO a changé pendant le téléchargement.")
            journal=(swap.work/"install.json").open("x")
            lock_install(journal)
            json.dump(dict(version=current,files=files),journal)
            journal.flush()
            return journal.fileno()
        try:
            if kind=="mako":
                if installer is releases.install:
                    asset=dict(asset,before_install=start_install)
                else:
                    start_install()
            installer(kind,asset,home,cache)
            if kind=="mako":
                inventory(kind,root)
                if isinstance(asset,dict) and "version" in asset and json.loads((root/ACTIVE).read_text()).get("version")!=asset["version"]:
                    raise ValueError("Version MAKO installée incohérente.")
        except Exception:
            # Failed downloads must not evict an older, still usable rollback.
            try:
                unchanged=inventory(kind,root)==files
            except (OSError,ValueError):
                # Preserve the snapshot and the original installer failure.
                unchanged=False
            if unchanged or (kind=="mako" and journal is None):
                swap.undo()
            elif kind=="mako":
                (swap.work/"failed.json").write_text(json.dumps(known_files(root,files)))
                raise ValueError("Installation MAKO interrompue. Récupère le moteur dans Composants.")
            else:
                # The published snapshot is now the rollback for a partial install.
                swap.active=False
            raise
        finally:
            if journal:
                journal.close()


def rollback(kind,home,cache,version,recover=False):
    work=mako_journal(cache) if kind=="mako" and recover else None
    if recover and not work:
        raise ValueError("Récupération MAKO indisponible.")
    if kind=="mako":
        games.require_idle_mako(home)
    if not work and kind in (*releases.OPTI_KINDS,"mako"):
        cleanup.check_pending(cache,"snapshot-"+kind)
    if not version or previous(cache,kind)!=version:
        raise ValueError("Version précédente indisponible.")
    base=cache/("previous-"+kind)
    source=base/"files"
    saved,original=checked_snapshot(kind,base)
    if kind in releases.OPTI_KINDS:
        amd.verify_lite(source/"OptiScaler")
        actual=(source/"version").read_text().strip()
    else:
        actual=json.loads((source/ACTIVE).read_text())["version"]
    if version!=actual:
        raise ValueError("Version de sauvegarde incohérente.")
    root=root_for(kind,home,cache)
    if work:
        with (work/"install.json").open() as stream:
            lock_install(stream)
            if json.load(stream)!=dict(version=version,files=saved):
                raise ValueError("Journal MAKO incompatible avec la sauvegarde.")
        current=known_files(root,saved)
        failed=work/"failed.json"
        if failed.is_symlink() or (failed.exists() and (not cleanup.regular(work,failed.name)
                or json.loads(failed.read_text())!=current)):
            raise ValueError("Fichiers MAKO modifiés depuis l’échec. Vérifie les fichiers.")
        backup=Path(tempfile.mkdtemp(dir=work,prefix="divergences-"))
        for name,digest in current.items():
            if digest!=saved[name]:
                target=backup/name
                target.parent.mkdir(parents=True,exist_ok=True)
                shutil.copy2(root/name,target)
                if amd.sha256_file(target)!=digest:
                    raise ValueError(f"Copie de récupération impossible pour {name}.")
    else:
        current=inventory(kind,root)
    for name in saved.keys()-current.keys():
        if not cleanup.safe(root,name) or (root/name).exists():
            raise ValueError(f"{name} existe déjà. Restauration annulée.")
    # Both staging and undo live on the destination filesystem.
    with cleanup.FileSwap(root,root.parent if kind in releases.OPTI_KINDS else root,"restore-"+kind) as swap:
        temp=swap.work
        for name in saved:
            path=temp/"new"/name
            path.parent.mkdir(parents=True,exist_ok=True)
            shutil.copy2(source/name,path)
        if kind=="mako":
            games.require_idle_mako(home)
        swap.begin()
        try:
            for name,sha in current.items():
                if not cleanup.regular(root,name) or amd.sha256_file(root/name)!=sha:
                    raise ValueError(f"{name} a changé.")
                swap.save(name)
            for name in saved:
                path=root/name
                if not cleanup.safe(root,name) or path.exists():
                    raise ValueError(f"{name} a changé.")
                path.parent.mkdir(parents=True,exist_ok=True)
                swap.publish(name)
            if inventory(kind,root)!=saved:
                raise ValueError("Restauration incomplète.")
        except Exception:
            swap.undo()
            raise
    if work:
        archive=Path(tempfile.mkdtemp(dir=cache,prefix="mako-recovery-"))
        work.rename(archive/"journal")
    # A user may have edited the backup while the component was being copied.
    if cleanup.tree_stamp(base)==original:
        shutil.rmtree(base)


def removal_target(home,app,data):
    """Only for disabling a saved Steam profile after uninstall. Never locate a new executable."""
    if not data or not 0<int(app)<2**31 or games.live_session(home,app):
        raise ValueError("Jeu introuvable ou encore actif.")
    patch=data.get("opti")
    folder=Path(patch["folder"]) if patch else None
    target=dict(appid=app,name=data.get("name") or "Jeu "+app,install_found=False)
    matched=False
    for library in steam_library.library_paths(home):
        apps=steam_library.steamapps_dir(library)
        if not apps:
            continue
        manifest=apps/f"appmanifest_{app}.acf"
        if manifest.exists() or manifest.is_symlink():
            raise ValueError("Installation Steam détectée. Vérifie son état avant de continuer.")
        common=steam_library._common_dir(apps).resolve()
        if not folder or not common.is_dir() or not folder.is_relative_to(common):
            continue
        parts=folder.relative_to(common).parts
        if not parts or ".." in parts:
            raise ValueError("Chemin de jeu inattendu.")
        matched=True
        root=common/parts[0]
        path=common
        for part in parts:
            path=path/part
            try:
                path.lstat()
            except FileNotFoundError:
                break
            if path.is_symlink() or not path.is_dir():
                raise ValueError("Dossier du jeu modifié. Profil conservé.")
        else:
            if any(Path(g["install_path"]).resolve()==root for g in steam_library.installed_games(home)):
                raise ValueError("Ce dossier est utilisé par un autre jeu Steam.")
            if any(p.suffix.lower()==".exe" for p in folder.iterdir()):
                raise ValueError("Exécutable encore présent. Vérifie l’installation Steam.")
            target.update(install_found=True,install_path=str(root))
    if folder and not matched:
        raise ValueError("Bibliothèque Steam inaccessible. Reconnecte le disque du jeu.")
    return target


def orphan_shortcut(home,settings,cache,records,app,file,data,token):
    """No Steam command remains to edit. Only use the saved, marked game folder."""
    patch=data.get("opti")
    if not 2**31<=int(app)<2**32 or not patch or not token:
        raise ValueError("Raccourci non reconnu.")
    folder=Path(patch["folder"])
    local=home.resolve()
    mounted=any(p.is_mount() and p!=Path(p.anchor) for p in folder.parents)
    if (folder.resolve()!=folder or ".." in folder.parts or folder==local
            or not (folder.is_relative_to(local) or mounted) or folder.is_relative_to(settings.resolve())
            or folder.is_relative_to(cache.resolve())):
        raise ValueError("Dossier inaccessible ou déplacé. Reconnecte le disque.")
    def verify():
        if (app in records(app) or games.live_session(home,app) or not cleanup.regular(settings,file.name)
                or amd.sha256_file(file)!=token):
            raise ValueError("Raccourci rétabli, actif ou profil modifié.")
        for g in steam_library.installed_games(home):
            if folder.is_relative_to(Path(g["install_path"]).resolve()):
                raise ValueError("Dossier utilisé par un jeu Steam.")
        for sc in shortcuts.all_shortcuts(home,strict=True):
            if str(sc["appid"])==app:
                raise ValueError("Raccourci rétabli. Profil conservé.")
            target=shortcuts.resolve(home,sc)
            if target and folder.is_relative_to(Path(target).resolve()):
                raise ValueError("Un autre raccourci utilise ce dossier.")
        for other in settings.glob("game-*.json"):
            if other==file or not cleanup.regular(settings,other.name):
                continue
            other_data=json.loads(other.read_text(encoding="utf-8"))
            path=(other_data.get("opti") or {}).get("folder")
            if path and Path(path).resolve()==folder:
                raise ValueError("Un autre profil utilise ce dossier.")
    verify()
    def commit(_):
        verify()
        updated=dict(data,channel=releases.profile_channel(data),opti=None,mako=False,written=data["original"])
        updated.pop("pending_from",None)
        games.atomic_write(file,json.dumps(updated).encode())
    if not folder.exists():
        if not folder.is_relative_to(local) or not folder.parent.is_dir():
            raise ValueError("Dossier inaccessible. Vérifie le disque.")
        commit(None)
        return
    if not any(cleanup.regular(folder,"OptiScaler/"+marker) for marker in (".optimako-owned",".legion-owned")):
        raise ValueError("Marqueur OptiMako absent. Aucun fichier retiré.")
    game=dict(appid=app,install_path=str(folder),install_found=True,name=data.get("name") or app)
    games.deploy(game,cache/releases.cache_key(releases.profile_channel(data)),patch,False,commit=commit)


def confirmed_absent(home,ids):
    """A partial Steam write can hide a game from the normal picker."""
    absent=set(ids)
    if any(int(app)>=2**31 for app in absent):
        absent.difference_update(str(sc["appid"]) for sc in shortcuts.all_shortcuts(home,strict=True))
    steam={app for app in absent if int(app)<2**31}
    if steam:
        for library in steam_library.library_paths(home):
            folder=steam_library.steamapps_dir(library)
            if folder:
                for app in steam:
                    try:
                        (folder/f"appmanifest_{app}.acf").lstat()
                    except FileNotFoundError:
                        continue
                    absent.discard(app)
    return absent


def orphans(home,settings,records):
    present=set(records())
    present.update(g["appid"] for g in steam_library.installed_games(home))
    result=[]
    for file in settings.glob("game-*.json"):
        match=re.fullmatch(r"game-([0-9]{1,10})\.json",file.name)
        if not match or not cleanup.regular(settings,file.name):
            continue
        app=match[1]
        if app in present:
            continue
        try:
            data=json.loads(file.read_text())
            patch=data.get("opti") or {}
            managed=0<int(app)<2**31 and bool(patch or data.get("mako") or "pending_from" in data)
            if games.live_session(home,app):
                continue
            shortcut=bool(2**31<=int(app)<2**32 and patch)
            if not managed and not shortcut and ("pending_from" in data or patch):
                continue
            result.append(dict(id=app,name=data.get("name") or (Path(patch["folder"]).name if patch else "Jeu "+app),
                               shortcutCleanup=shortcut,removalOnly=managed,token=amd.sha256_file(file),active=bool(patch or data.get("mako")),original=data.get("original",""),written=data.get("written","")))
        except (ValueError,KeyError,TypeError,AttributeError,OSError):
            continue
    absent=confirmed_absent(home,(item["id"] for item in result))
    return [item for item in result if item["id"] in absent]


def forget(home,settings,records,app,token):
    if not any(not item["removalOnly"] and not item["shortcutCleanup"] and item["id"]==app and item["token"]==token for item in orphans(home,settings,records)):
        raise ValueError("Profil modifié ou jeu à nouveau présent.")
    file=settings/f"game-{app}.json"
    folder=home/".config/mako-render"
    conf=folder/"conf.toml"
    launchers=[folder/f"{prefix}-{app}.conf" for prefix in ("legion","optimako")]
    if folder.is_symlink() or any(p.is_symlink() for p in launchers):
        raise ValueError("Dossier MAKO inattendu.")
    def verify():
        if (not cleanup.regular(settings,file.name) or amd.sha256_file(file)!=token
                or app in records() or games.live_session(home,app)
                or app not in confirmed_absent(home,[app])):
            raise ValueError("Profil modifié ou jeu à nouveau présent.")
    if not folder.exists():
        verify()
        file.unlink()
        return
    with games.rollback_files(conf,*launchers) as mark, cleanup.FileSwap(folder,folder,"forget-"+app) as swap:
        expected={path:amd.sha256_file(path) if path.exists() else None for path in launchers}
        if conf.exists():
            before=conf.read_text()
            after=before
            active=games.mako_document(before).get("current_profile")
            for prefix in ("legion","optimako"):
                key=f"{prefix}-{app}"
                if active==key:
                    raise ValueError("Profil MAKO global actif. Choisis un autre profil global.")
                after=games.without_profile(after,key)
            if after!=before:
                games.validate_and_write(home,conf,before,after,True)
                mark(conf)
        swap.begin()
        try:
            verify()
            for path,sha in expected.items():
                if sha is None and not path.exists() and not path.is_symlink():
                    continue
                if not cleanup.regular(folder,path.name) or amd.sha256_file(path)!=sha:
                    raise ValueError(f"{path.name} a changé. Profil conservé.")
                swap.save(path.name)
            if not cleanup.regular(settings,file.name) or amd.sha256_file(file)!=token:
                raise ValueError("Profil modifié. Réessaie.")
            file.unlink()
        except Exception:
            swap.undo()
            raise
