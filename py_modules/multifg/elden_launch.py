"""Standalone Steam/Proton launcher for the offline Elden Ring profile."""
from pathlib import Path
from contextlib import contextmanager
import hashlib
import os
import re
import shutil
import subprocess
import sys
import tempfile


CACHES = ("vkd3d-proton.cache","vkd3d-proton.cache.write")
SESSION = re.compile(r"\.optimako-offline-[a-z0-9_]{8}")
if __package__:
    from .elden_vc import ensure as ensure_vc
    from .er_patcher_2 import ASSET, SIGNATURE, copy_game, mirror, ultrawide
else:
    # Steam starts this script with python3 -I. Load only its deployed siblings.
    import runpy
    ensure_vc = runpy.run_path(str(Path(__file__).with_name("elden_vc.py")))["ensure"]
    patcher = runpy.run_path(str(Path(__file__).with_name("er_patcher_2.py")))
    ASSET, SIGNATURE, copy_game, mirror, ultrawide = (
        patcher[key] for key in ("ASSET","SIGNATURE","copy_game","mirror","ultrawide")
    )


@contextmanager
def session_lock(game):
    if sys.platform != "linux":
        yield
        return
    import fcntl
    fd = os.open(game, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
    try:
        try:
            fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError as exc:
            raise ValueError("Ferme le jeu et vérifie son dossier.") from exc
        yield
    finally:
        os.close(fd)


def session_files(root):
    """Recognize beta 1/2 layouts even after the mod and its link targets are gone."""
    game = root.parent
    if not SESSION.fullmatch(root.name) or root.is_symlink() or not root.is_dir() or root.is_mount():
        return None
    payload = game/".optimako-erss/files"
    solo = (root/"dxgi.dll").is_symlink() and (root/"dxgi.dll").readlink()==payload/"D3D12.dll"
    markers = (("ERSS.dll",payload/"ERSS.dll"),) if solo else (
        ("OptiScaler",game/"OptiScaler"),("D3D12.dll",payload/"D3D12.dll"))
    for name,target in markers:
        if not (root/name).is_symlink() or (root/name).readlink()!=target:
            return None
    files, links, dirs = [], [], []
    for path in root.rglob("*"):
        rel = path.relative_to(root)
        if path.is_symlink():
            # Accept beta6 links only for recovery of interrupted sessions.
            if not solo and rel.as_posix() in ("winmm.dll","OptiScaler.asi","dinput8.dll"):
                expected = game/".optimako-erss/dinput8.dll" if rel.name=="dinput8.dll" else game/"dxgi.dll"
                if path.readlink()!=expected:
                    return None
                links.append(path)
                continue
            if solo and rel.as_posix()=="dxgi.dll":
                links.append(path)
                continue
            if path.readlink() not in (game/rel,payload/rel):
                return None
            links.append(path)
        elif (ASSET.fullmatch(rel.as_posix()) and path.is_file() and (game/rel).is_file()
              and not (game/rel).is_symlink() and path.samefile(game/rel)):
            links.append(path)
        elif path.is_dir() and rel.as_posix() in ("ERSS","ERSS2","movie","sd") and not path.is_mount():
            dirs.append(path)
        elif path.is_file() and path.stat().st_nlink==1:
            if rel.as_posix() in CACHES:
                if path.stat().st_size>256<<20:
                    return None
            elif rel.as_posix() not in ("steam_appid.txt","eldenring.exe"):
                if path.suffix.lower() not in (".log",".toml",".json",".ini") or (
                        path.suffix.lower()!=".log" and path.stat().st_size>32<<20):
                    return None
            files.append(path)
        else:
            return None
    app = root/"steam_appid.txt"
    if app not in files or app.stat().st_size>16 or app.read_bytes().strip()!=b"1245620":
        return None
    return files,links,dirs


def recover(game,home):
    """Called under session_lock. Preserve logs, never recurse through game links."""
    if game.is_symlink() or not game.is_dir():
        return
    expected = set()
    for root in game.glob(".optimako-offline-*"):
        entries = session_files(root)
        if not entries:
            continue
        files,links,dirs = entries
        exe = root/"eldenring.exe"
        if exe in files:
            source = game/"eldenring.exe"
            if source.is_symlink() or not source.is_file() or source.stat().st_size!=exe.stat().st_size:
                continue
            if not expected:
                data = bytearray(source.read_bytes())
                expected.add(hashlib.sha256(data).digest())
                if ultrawide(data) is not None:
                    expected.add(hashlib.sha256(data).digest())
                del data
            if hashlib.sha256(exe.read_bytes()).digest() not in expected:
                continue
        base = home/".config/optimako/1245620"
        base.mkdir(parents=True,exist_ok=True)
        backup = Path(tempfile.mkdtemp(dir=base,prefix="recovery-"))
        for path in files:
            if path!=exe:
                dest = backup/path.relative_to(root)
                dest.parent.mkdir(exist_ok=True)
                shutil.copy2(path,dest,follow_symlinks=False)
        # Unknown files are never removed, even if they appeared after the scan.
        for path in links+files:
            path.unlink()
        for path in dirs:
            path.rmdir()
        root.rmdir()


def launch(mod, cmd, wide):
    game = mod.parent
    # Steam may include additional arguments. Never fall back to the protected launcher.
    targets = [i for i, arg in enumerate(cmd) if Path(arg).name.lower() in
               ("start_protected_game.exe", "eldenring.exe")]
    if len(targets) != 1 or not targets[0] or Path(cmd[targets[0]]).resolve().parent != game:
        raise ValueError("Unexpected Elden Ring command")
    with session_lock(game):
        recover(game,Path.home())
        return run_offline(mod,cmd,targets[0],wide)


def prepare_fg(game,root):
    source = game/"dxgi.dll"
    if source.is_symlink() or not source.is_file():
        raise ValueError("Missing OptiScaler")
    (root/"winmm.dll").symlink_to(source)
    # Override logging only in the temporary session.
    ini = (game/"OptiScaler.ini").read_bytes()
    flags = {key:b"false" for key in (b"LogToFile",b"LogToConsole",b"LogToNGX",b"LogToDebug",b"OpenConsole")}
    flags[b"LogLevel"] = b"4"
    section = re.search(rb"(?im)^\[Log\][^\n]*\n",ini)
    if not section:
        raise ValueError("Missing OptiScaler [Log]")
    rest = ini[section.end():]
    end = re.search(rb"(?m)^\s*\[",rest)
    block = rest[:end.start()] if end else rest
    lines = [line for line in block.splitlines(keepends=True)
             if line.partition(b"=")[0].strip().lower() not in {k.lower() for k in flags}]
    opts = b"".join(k+b"="+v+b"\r\n" for k,v in flags.items())
    (root/"OptiScaler.ini").write_bytes(ini[:section.end()]+opts+b"".join(lines)+rest[len(block):])


DEFAULTS = ".quality-f1-v1"


def initial_settings(path):
    """Seed once, retaining unrelated ERSS-FG settings from earlier betas."""
    text = path.read_text(encoding="utf-8-sig") if path.exists() else ""
    lines = text.splitlines()
    for section,key,value in (("", "OverlayToggleKey", '"F1"'),
                              ("Renderer", "ScalingMode", '"FSR3U"'),
                              ("FSR3U", "QualityMode", "1")):
        start = 0
        if section:
            header = f"[{section}]"
            start = next((i+1 for i,line in enumerate(lines) if line.strip()==header),0)
            if not start:
                lines.extend(["",header])
                start = len(lines)
        pos = start
        while pos < len(lines) and not lines[pos].lstrip().startswith("["):
            if lines[pos].partition("=")[0].strip()==key:
                lines.pop(pos)
                break
            pos += 1
        lines.insert(pos,f"{key} = {value}")
    path.write_text("\n".join(lines)+"\n",encoding="utf-8")


def run_offline(mod,cmd,index,wide):
    game = mod.parent
    payload = mod/"files"
    sub = "ERSS2"
    if (not (payload/"ERSS-FG.dll").is_file() or not (payload/"D3D12.dll").is_file()
            or not (payload/sub/"bin").is_dir() or (payload/"ERSS.dll").exists()):
        raise ValueError("Invalid ERSS-FG installation")
    ensure_vc(cmd[:index],os.environ)
    with tempfile.TemporaryDirectory(dir=game, prefix=".optimako-offline-") as tmp:
        root = Path(tmp)
        for path in game.iterdir():
            if path.name.lower() in ("eldenring.exe", "start_protected_game.exe", "steam_appid.txt"):
                continue
            # VKD3D rotates its cache by renaming files. Never mirror writable caches.
            if path.name.startswith(".optimako-") or path.name in CACHES:
                continue
            name = path.name.casefold()
            if name=="winmm.dll":
                raise ValueError("winmm.dll already exists")
            if (name.endswith(".asi") or name in (
                    "scripts","plugins","update","global.ini","dinput8.dll","dinput8.ini","dinput8.log","optiscaler.log")):
                continue
            if name in ("dxgi.dll","optiscaler.ini"):
                continue
            mirror(path,root/path.name,path.name)
        prepare_fg(game,root)
        settings = Path.home()/".config/optimako/1245620"/sub
        settings.mkdir(parents=True,exist_ok=True)
        for path in payload.iterdir():
            if path.is_dir():
                (root/path.name).mkdir()
                (root/path.name/"bin").symlink_to(path/"bin",target_is_directory=True)
            else:
                (root/path.name).symlink_to(path)
        # Keep preferences apart from the immutable, verified mod files.
        for saved in settings.glob("*"):
            if saved.name.casefold() in ("dinput8.ini","optiscaler.ini","global.ini"):
                continue
            if saved.is_file() and not saved.is_symlink() and saved.suffix.lower() in (".ini",".toml",".json"):
                parent = root/sub if saved.name.startswith("nested-") else root
                target = parent/saved.name.removeprefix("nested-")
                if not target.exists() and not target.is_symlink():
                    shutil.copyfile(saved,target)
        seed = not (settings/DEFAULTS).exists() or not (root/sub/"ERSS-FG.toml").exists()
        if seed:
            initial_settings(root/sub/"ERSS-FG.toml")
        (root/"steam_appid.txt").write_text("1245620\n", encoding="ascii")
        exe = root/"eldenring.exe"
        copy_game(game/exe.name, exe, wide)
        cmd[index] = str(exe)
        env = os.environ.copy()
        env.setdefault("VKD3D_SHADER_CACHE_PATH",str(settings))
        env["WINEDLLOVERRIDES"] = "winmm,d3d12=n,b"
        env.pop("PROTON_LOG",None)
        env.pop("PROTON_LOG_DIR",None)
        result = subprocess.run(cmd, cwd=root, env=env)
        for parent,prefix in ((root,""),(root/sub,"nested-")):
            for file in parent.iterdir():
                if parent==root and file.name.casefold() in ("dinput8.ini","optiscaler.ini"):
                    continue
                if (not file.is_symlink() and file.is_file() and file.stat().st_size<1048576
                        and file.suffix.lower() in (".ini",".toml",".json")):
                    with tempfile.NamedTemporaryFile(dir=settings,delete=False) as out:
                        out.write(file.read_bytes())
                    os.replace(out.name,settings/(prefix+file.name))
        if seed and (settings/"nested-ERSS-FG.toml").is_file():
            if not (settings/DEFAULTS).exists():
                (settings/DEFAULTS).touch(exist_ok=False)
        return result.returncode


if __name__ == "__main__":
    if sys.argv[1:3] not in (["16:10", "--"], ["16:9", "--"]):
        sys.exit(2)
    sys.exit(launch(Path(__file__).resolve().parent, sys.argv[3:], sys.argv[1]=="16:10"))
