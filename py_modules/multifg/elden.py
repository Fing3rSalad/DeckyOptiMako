"""Local Patreon releases, exclusively for the Steam edition of Elden Ring."""
from contextlib import contextmanager
import re
import tempfile
import zlib
import shutil
import subprocess
from pathlib import Path
from . import cleanup, fsr4lite as amd

APP = "1245620"
DIR = ".optimako-erss"
RELEASE = re.compile(r"(ERSS(?:-FG)?)-v(\d{1,3}(?:\.\d{1,3}){1,3})-Releases?\.7z")
ARCHIVE_PASSWORD = "huutaiii"
ARCHIVE = "ERSS-FG-v4.14.1-Release.7z"
SHA256 = "58363c44dbdedcd1f67ff84f590d84c557bd596266e89e15c62ffd292140b266"
INVALID = "Archive ERSS invalide ou incompatible. Vérifie le téléchargement Patreon."


# Names written by ERSS, ERSS-FG and earlier OptiMako launchers.
GENERATED = {
    ".quality-f1-v1","ERSS.toml","ERSS-FG.toml","imgui_ERSS.ini","imgui_ERSS-FG.ini",
    "ERSS.log","ERSS-FG.log","ERSSLoader.log","ERSS2Loader.log","ngx.log","sl.log",
    "DINPUT8.log","dinput8.ini","global.ini","steam-1245620.log","OptiScaler.log","OptiScaler.ini",
    "vkd3d-proton.cache","vkd3d-proton.cache.write","vkd3d-proton.eldenring.exe.cache",
    "vkd3d-proton.eldenring.exe.cache.write",
}


def recovery_owned(root):
    """Recognize recovered sessions, including the two original beta layouts."""
    app = root/"steam_appid.txt"
    if not cleanup.regular(root,app.name) or app.stat().st_size>16 or app.read_bytes().strip()!=b"1245620":
        return False
    legacy = root.name.startswith(".optimako-offline-")
    for path in root.rglob("*"):
        if path.is_symlink():
            if not legacy:
                return False
            continue  # Discard the link itself, never follow it.
        if path.is_mount():
            return False
        if path.is_dir() and path.parent==root and path.name in ("ERSS","ERSS2"):
            continue
        if not path.is_file() or path.stat().st_nlink!=1:
            return False
        if legacy and path==root/"eldenring.exe":
            if amd.sha256_file(path) not in (
                "f9118fea2cfd8fa3901e8060bfadb1552cb2471771ded8a5b662c4e298ffb328",
                "c0fff5c98914a3d50f4ee26398e7e58c895d3249f974d7f700f3de0601c7c8c8"):
                return False
        elif path!=app and path.name not in GENERATED:
            return False
    return True


def reset_paths(base):
    for folder in ("ERSS","ERSS2"):
        root = base/folder
        if root.is_dir() and not root.is_symlink() and not root.is_mount():
            for path in root.iterdir():
                if path.name.removeprefix("nested-") in GENERATED and cleanup.regular(root,path.name):
                    yield path
    for root in base.glob("recovery-*"):
        if (not re.fullmatch(r"recovery-[a-z0-9_]{8}",root.name) or root.is_symlink()
                or not root.is_dir() or root.is_mount()):
            continue
        if recovery_owned(root):
            yield root
        else:
            for path in root.glob(".optimako-offline-*"):
                if (re.fullmatch(r"\.optimako-offline-[a-z0-9_]{8}",path.name)
                        and not path.is_symlink() and path.is_dir() and not path.is_mount()
                        and recovery_owned(path)):
                    yield path


PIXIE = "users/steamuser/AppData/Roaming/dev.huutaiii.mods/eldenring/ERSS-FG/pixie"
VC_LOGS = ("optimako-vc-x64.log",
           "optimako-vc-x64_000_vcRuntimeMinimum_x64.log",
           "optimako-vc-x64_001_vcRuntimeAdditional_x64.log")


@contextmanager
def reset_prefix(home, game):
    """Stage only Elden Ring's four known leftovers on the prefix volume."""
    from . import steam_library
    install = Path(game.get("install_path") or "")
    libraries = []
    if (install.is_absolute() and install.parent.name.lower()=="common"
            and install.parent.parent.name.lower()=="steamapps"):
        libraries.append(install.parent.parent)
    libraries.extend(root/"steamapps" for root in steam_library.steam_root_candidates(home))
    rel = Path("compatdata")/APP/"pfx/drive_c"
    for library in libraries:
        drive = library/rel
        if not cleanup.safe(library,rel) or not drive.is_dir():
            continue
        names = [name for name in (PIXIE,*VC_LOGS) if cleanup.regular(drive,name)]
        if names:
            with cleanup.FileSwap(drive,drive,"reset-1245620") as swap:
                swap.begin()
                try:
                    for name in names:
                        swap.save(name)
                    yield
                except Exception:
                    swap.undo()
                    raise
            return
        break
    yield


@contextmanager
def reset_settings(home,*,private=False):
    from . import games
    config = home/".config"
    if not config.exists():
        yield
        return
    base = config/"optimako"/APP
    mako = config/"mako-render"
    conf = mako/"conf.toml"
    launcher = mako/f"optimako-{APP}.conf"
    if config.is_symlink() or not all(cleanup.safe(config,p.relative_to(config)) for p in (base,conf,launcher)):
        raise ValueError("Dossier de configuration inattendu.")
    with games.rollback_files(conf) as mark, cleanup.FileSwap(config,config,"reset-1245620") as swap:
        swap.begin()
        try:
            if not private and conf.exists():
                before = conf.read_text()
                key = "optimako-"+APP
                if games.mako_document(before).get("current_profile")==key:
                    raise ValueError("Profil MAKO global actif. Choisis un autre profil global.")
                after = games.without_profile(before,key)
                if after!=before:
                    games.atomic_write(conf,after.encode())
                    mark(conf)
            # Shared launcher cleanup verifies ownership after Steam confirmation.
            for path in list(reset_paths(base)):
                swap.save(path.relative_to(config))
            yield
        except Exception:
            swap.undo()
            raise
    cleanup.prune(base,["ERSS","ERSS2",*(p.name for p in base.glob("recovery-*")
                                         if re.fullmatch(r"recovery-[a-z0-9_]{8}",p.name))])
    cleanup.prune(base.parent,[APP])


def fg_version(name):
    match = RELEASE.fullmatch(name) if isinstance(name,str) else None
    if not match or match[1]!="ERSS-FG":
        return ()
    parts = match[2].split(".")
    if any(str(int(n))!=n for n in parts):
        return ()
    version = tuple(map(int,parts)) + (0,)*(4-len(parts))
    return version if version >= (4,14,1,0) else ()


def available(home):
    files = {}
    from . import patreon
    folders = [home/name for name in ("Téléchargements","Downloads","Descargas")]
    try:
        extra = patreon.downloads(home)
        if extra != home and cleanup.safe(home,extra.relative_to(home)):
            folders.insert(0,extra)
    except (OSError,ValueError):
        pass
    for folder in dict.fromkeys(folders):
        try:
            for path in folder.glob("ERSS-FG-v*-Release*.7z"):
                if (fg_version(path.name) and cleanup.regular(folder,path.name)
                        and 0 < path.stat().st_size <= 400<<20):
                    files.setdefault(path.name,path)
        except OSError:
            continue
    return dict(sorted(files.items(),key=lambda item:fg_version(item[0]),reverse=True))


def options(base, wide):
    # Only ordinary environment assignments may precede the Steam command.
    if not re.fullmatch(r"(?:[A-Za-z_]\w*=[\w./:+,-]+ +)*%command%",base):
        raise ValueError("Options Steam incompatibles avec le lancement hors ligne d’Elden Ring.")
    return base.replace("%command%",f"python3 -I {DIR}/launch.py {'16:10' if wide else '16:9'} -- %command%")


def check_conflicts(folder,prior):
    reserved = {"d3d12.dll","erss","erss2","erss.dll","erss-fg.dll","erssreshadestub.addon"}
    if not prior:
        reserved.add(DIR)
    for path in folder.iterdir():
        if path.name.casefold() in reserved:
            raise ValueError(f"{path.name} existe déjà. Installation annulée.")


def extract(path, dest):
    version = fg_version(path.name)
    if not version or (version==fg_version(ARCHIVE) and amd.sha256_file(path)!=SHA256):
        raise ValueError(INVALID)
    sub, loader, plugin = "ERSS2", "D3D12.dll", "ERSS-FG.dll"
    keep = {loader,plugin,"ERSSReShadeStub.addon"}
    # Use stdout only. 7-Zip never writes paths supplied by the archive.
    args = ["-p"+ARCHIVE_PASSWORD,"-t7z","-sccUTF-8","-spd",str(path)]
    opts = dict(env=amd._env(),stdin=subprocess.DEVNULL,stderr=subprocess.PIPE,check=True,timeout=120)
    try:
        listing = subprocess.run(["7z","l","-ba","-slt",*args],stdout=subprocess.PIPE,**opts).stdout.decode()
        files = {}
        for record in re.split(r"\r?\n\r?\n",listing.strip()):
            fields = dict(line.split(" = ",1) for line in record.splitlines() if " = " in line)
            name = fields["Path"].replace("\\","/")
            if name not in keep and not re.fullmatch(sub+r"/bin/(?:override/)?[\w.-]+\.dll",name):
                continue
            if name.casefold() in {n.casefold() for n in files} or not fields["Size"].isdigit():
                raise ValueError(INVALID)
            files[name] = int(fields["Size"]),int(fields["CRC"],16)
        if (not {loader,plugin,sub+"/bin/amd_fidelityfx_upscaler_dx12.dll"}.issubset(files)
                or len(files)>64 or sum(v[0] for v in files.values())>900<<20):
            raise ValueError(INVALID)
        # Solid archives need one pass. Check both boundaries and CRC before publishing.
        with tempfile.TemporaryFile(dir=dest.parent) as stream:
            subprocess.run(["7z","x","-so",*args,*files],stdout=stream,**opts)
            stream.seek(0)
            for name,(size,crc) in files.items():
                output = dest/("D3D12.dll" if name==loader else name)
                output.parent.mkdir(parents=True,exist_ok=True)
                with output.open("xb") as target:
                    actual = 0
                    if size<2:
                        raise ValueError(INVALID)
                    first = True
                    while size:
                        chunk = stream.read(min(size,1<<20))
                        if not chunk or (first and not chunk.startswith(b"MZ")):
                            raise ValueError(INVALID)
                        first = False
                        actual = zlib.crc32(chunk,actual)
                        target.write(chunk)
                        size -= len(chunk)
                    if actual!=crc:
                        raise ValueError(INVALID)
            if stream.read(1):
                raise ValueError(INVALID)
    except (KeyError,UnicodeError,subprocess.SubprocessError) as exc:
        raise ValueError(INVALID) from exc


def validate(folder, meta, *, removing=False):
    root = folder/DIR
    if not isinstance(meta,dict) or not isinstance(meta.get("hashes"),dict) or not RELEASE.fullmatch(str(meta.get("archive",""))):
        raise ValueError(INVALID)
    if removing and not root.exists() and not root.is_symlink():
        return {}
    if root.is_symlink() or not root.is_dir():
        raise ValueError("Dossier ERSS absent ou modifié.")
    stamp = cleanup.tree_stamp(root)
    expected = meta["hashes"]
    for rel in stamp:
        if not rel:
            continue
        name = rel.as_posix()
        if (root/rel).is_dir() and not (root/rel).is_symlink() and any(n.startswith(name+"/") for n in expected):
            continue
        if name not in expected or not cleanup.regular(root,name) or amd.digest(root/name)!=expected[name]:
            raise ValueError(f"{name} a été modifié. Déplace-le avant de continuer.")
    if not removing and any(not cleanup.regular(root,n) for n in expected):
        raise ValueError("Dossier ERSS absent ou modifié.")
    return stamp


LAUNCH_FILES = {"launch.py":"elden_launch.py","er_patcher_2.py":"er_patcher_2.py",
                "elden_vc.py":"elden_vc.py"}


def launcher_current(meta):
    if not fg_version(meta.get("archive")) or "dinput8.dll" in meta["hashes"]:
        return False
    return all(meta["hashes"].get(name)==amd.digest(Path(__file__).with_name(source))
               for name,source in LAUNCH_FILES.items())


def stage(staged, folder, archive, old):
    root = staged/DIR
    root.mkdir()
    for name,source in LAUNCH_FILES.items():
        shutil.copyfile(Path(__file__).with_name(source),root/name)
    if not fg_version(archive.name if archive else old["archive"]):
        raise ValueError(INVALID)
    if archive:
        snapshot = root/archive.name
        shutil.copyfile(archive,snapshot)
        extract(snapshot,root/"files")
        snapshot.unlink()
        name = archive.name
    else:
        shutil.copytree(folder/DIR/"files",root/"files")
        name = old["archive"]
    if any(p.name.casefold()=="winmm.dll" for p in folder.iterdir()):
        raise ValueError("winmm.dll existe déjà. Installation annulée.")
    return dict(archive=name, hashes={p.relative_to(root).as_posix():amd.sha256_file(p)
                                     for p in root.rglob("*") if p.is_file()})
