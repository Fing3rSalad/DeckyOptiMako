"""Retrait ciblé des fichiers produits au premier lancement, sans parcourir les mods."""
import logging
import re
import shutil
from contextlib import contextmanager
import tempfile
from pathlib import Path
from .defaults import DEFAULT_HOOK

from . import fsr4lite as amd, reframework as ref

LOG = "re2_framework_log.txt"
TEXT = {
    LOG: (b"[REFramework]",),
    "re2_framework_log.prev.txt": (b"[REFramework]",),
    "ref_ui.ini": (b"[Window][REFramework",),
    "reframework_accessed_files.txt": (b"[LooseFileLoader]",),
    "reframework_loose_files.txt": (b"[LooseFileLoader2]",),
    ref.CONFIG: (b"REFrameworkConfig_MenuOpen=", b"REFrameworkConfig_MenuKey_V2="),
}
OPTI = ("OptiScaler.log","fakenvapi.log")
DIRS = ("reframework/autorun","reframework/plugins","reframework/fonts","reframework",
        "_storage_/D3D12","_storage_")
NATIVE = ("amd_ags_x64.dll","CrashReportDll.dll","nvngx_dlss.dll","D3D12/D3D12Core.dll","steam_api64.dll")
# Rise can expose this DLL only while running. Pinned to the observed temporary copy.
RISE_STEAM = "0f16cef53bba8ce21056ecb49aa254eb407759a7ab1095452730695d7d8199a4"


def safe(folder, name):
    rel = Path(name)
    if rel.is_absolute() or ".." in rel.parts or not rel.parts:
        return False
    path = folder
    for part in rel.parts:
        path = path/part
        if path.is_symlink():
            return False
    return True


def regular(folder, name):
    if not safe(folder,name):
        return False
    path = folder/name
    return path.is_file() and path.stat().st_nlink==1


def check_pending(parent, operation="deploy"):
    for path in parent.glob(f".optimako-{operation}-*"):
        if not path.is_symlink() and regular(path,"pending"):
            raise ValueError(f"Opération interrompue. Vérifie les fichiers avant de continuer. Récupération dans {path}")


def tree_stamp(path):
    def identity(item):
        st=item.lstat()
        return st.st_dev,st.st_ino,st.st_size,st.st_mtime_ns,st.st_ctime_ns
    result={"":identity(path)}
    if path.is_dir() and not path.is_symlink():
        result.update((p.relative_to(path),identity(p)) for p in path.rglob("*"))
    return result


class FileSwap:
    """Keep the original files on the same volume until commit or complete undo."""
    def __init__(self,root,parent,operation):
        check_pending(parent,operation)
        self.root=root
        self.work=Path(tempfile.mkdtemp(dir=parent,prefix=f".optimako-{operation}-"))
        self.pending=self.work/"pending"
        self.moved=[]
        self.created={}
        self.active=False

    def __enter__(self):
        return self

    def begin(self):
        self.pending.write_text(str(self.root),encoding="utf-8")
        self.active=True

    def save(self,name):
        dest=self.work/"old"/name
        dest.parent.mkdir(parents=True,exist_ok=True)
        (self.root/name).rename(dest)
        self.moved.append(name)

    def publish(self,name):
        dest=self.root/name
        if not safe(self.root,name) or dest.exists():
            raise ValueError(f"{name} existe déjà. Installation annulée.")
        (self.work/"new"/name).rename(dest)
        self.created[name]=None
        self.created[name]=tree_stamp(dest)

    def undo(self):
        conflicts=[]
        for name,stamp in self.created.items():
            path=self.root/name
            try:
                if not safe(self.root,name) or tree_stamp(path)!=stamp:
                    conflicts.append(name)
                    continue
                path.rename(self.work/"new"/name)
            except OSError:
                conflicts.append(name)
        for name in self.moved:
            path=self.root/name
            try:
                if not safe(self.root,name) or path.exists():
                    conflicts.append(name)
                    continue
                (self.work/"old"/name).rename(path)
            except OSError:
                conflicts.append(name)
        if conflicts:
            raise ValueError(f"Retour arrière incomplet ({conflicts[0]}). Récupération dans {self.work}")
        self.active=False

    def __exit__(self,exc_type,exc,tb):
        # A forced interruption can land between a rename and its bookkeeping.
        # Never garbage-collect the only originals in this case.
        if self.active and exc_type is not None:
            return
        _discard(self.work)


def snapshot(folder, hooks):
    names = [*TEXT,*OPTI,*DIRS]
    names.extend("_storage_/"+n for n in (*hooks,"dinput8.dll","ReShade64.dll",*NATIVE))
    return sorted(n for n in names if not safe(folder,n) or (folder/n).exists())


def header(path):
    with path.open("rb") as f:
        return f.read(65536)


def plan(folder, old, hooks):
    # Old manifests cannot establish ownership of runtime files.
    if "preexisting" not in old:
        return [], []
    protected = set(old["preexisting"])
    def eligible(name):
        return name not in protected and regular(folder,name)

    files = []
    for name in OPTI:
        if eligible(name) and name[:-4].lower().encode() in header(folder/name).lower():
            files.append(name)
    info = old.get("reframework")
    if not info:
        return files, []
    for name, markers in TEXT.items():
        if name==ref.CONFIG and not info.get("config"):
            continue
        if eligible(name):
            data = header(folder/name)
            if all(marker in data for marker in markers):
                files.append(name)
    log = header(folder/LOG).lower() if LOG in files else b""
    copies = {ref.filename(info["mode"]):[info["sha"]]}
    for hook in hooks:
        copies[hook] = list(old.get("proxies",{}).get(hook,[]))
        if hook==old.get("hook",DEFAULT_HOOK):
            copies[hook].append(old["proxy"])
    for name, hashes in copies.items():
        rel = "_storage_/"+name
        if hashes and eligible(rel) and amd.sha256_file(folder/rel) in hashes:
            files.append(rel)
    for name in NATIVE:
        rel = "_storage_/"+name
        marker = (b"copying d3d12core.dll" if name=="D3D12/D3D12Core.dll"
                  else b"copying dll file: "+name.lower().encode())
        if not eligible(rel) or marker not in log:
            continue
        digest = amd.sha256_file(folder/rel)
        if ((regular(folder,name) and digest==amd.sha256_file(folder/name)) or
                (info["mode"]=="rise" and name=="steam_api64.dll" and digest==RISE_STEAM)):
            files.append(rel)
    dirs = [n for n in DIRS if n not in protected and safe(folder,n)]
    return files, dirs


ALTERNATE = "OptiScaler.other.ini"
MARKER = ".optimako-recovery"


def v10(text):
    return bool(re.search(r"(?mi)^Fsr4GpuSupport\s*=",text))


def _owned_archive(path, tag):
    marker = path/MARKER
    if marker.is_symlink() or marker.exists():
        return regular(path,MARKER) and marker.stat().st_size<=10 and marker.read_bytes()==tag.encode()
    for name, markers in TEXT.items():
        if regular(path,name):
            data = header(path/name)
            if all(m in data for m in markers):
                return True
    for name in (*OPTI,"OptiScaler.ini","OptiScaler/fakenvapi.log","OptiScaler/OptiScaler.log"):
        if regular(path,name):
            data = header(path/name).lower()
            if b"optiscaler" in data or b"fakenvapi" in data or b"dx12upscaler=" in data:
                return True
    return False


def archives(cache, app):
    """Only recognize this game's archives, never a similarly named directory."""
    tag = str(app)
    base = cache/"recovery"
    if not re.fullmatch(r"[0-9]{1,10}",tag) or base.is_symlink() or not base.is_dir():
        return []
    found = [p for p in base.iterdir() if re.fullmatch(tag+r"-[a-z0-9_]{8}",p.name)
             and not p.is_symlink() and p.is_dir() and _owned_archive(p,tag)]
    return sorted(found,key=lambda p:p.stat().st_mtime_ns,reverse=True)


def _retire(path):
    # A user may have added personal files to an older recovery directory.
    # Leave that directory intact instead of recursively removing unknown files.
    allowed = {MARKER,ALTERNATE,*TEXT,*OPTI,"OptiScaler.ini","OptiScaler","OptiScaler/fakenvapi.ini",
               "OptiScaler/fakenvapi.log","OptiScaler/OptiScaler.log"}
    try:
        for item in path.rglob("*"):
            name = item.relative_to(path).as_posix()
            if (name not in allowed or item.is_symlink() or
                    (name=="OptiScaler" and not item.is_dir()) or
                    (name!="OptiScaler" and not regular(path,name))):
                return
        _discard(path)
    except OSError:
        logging.getLogger(__name__).exception("Vérification de la sauvegarde %s",path)


def _discard(path):
    try:
        if not path.is_symlink() and path.is_dir() and not path.is_mount():
            shutil.rmtree(path)
    except OSError:
        # The game operation has already completed. Retry on the next rotation.
        logging.getLogger(__name__).exception("Nettoyage de la sauvegarde %s",path)


@contextmanager
def archive(folder, names, cache, app, *, inherit=True):
    """Retire the preceding backup only after the caller commits successfully."""
    if not names:
        yield None
        return
    base = cache/"recovery"
    if base.is_symlink():
        raise ValueError("Lien inattendu dans le dossier de sauvegarde.")
    base.mkdir(parents=True,exist_ok=True)
    tag = str(app) if re.fullmatch(r"[0-9]{1,10}",str(app)) else None
    previous = archives(cache,app)
    # Legacy archives can be recognized by their contents alone. Keep partial
    # copies outside that namespace even if the process dies during copy2.
    dest = Path(tempfile.mkdtemp(prefix=".partial-"+(tag or "game")+"-",dir=base))
    try:
        for name in names:
            if not regular(folder,name):
                raise ValueError(f"Fichier inattendu ({name}).")
            target = dest/name
            target.parent.mkdir(parents=True,exist_ok=True)
            shutil.copy2(folder/name,target)
            if amd.sha256_file(target)!=amd.sha256_file(folder/name):
                raise ValueError(f"Sauvegarde impossible ({name}).")
        # A partial update must not discard the other component's preferences.
        if inherit and previous:
            prior = previous[0]
            # Keep at most one edited template per format, never the DLLs.
            primary = "OptiScaler.ini"
            if primary in names:
                current = v10(header(dest/primary).decode("utf-8-sig","ignore"))
                for candidate in (primary,ALTERNATE):
                    if (regular(prior,candidate) and (prior/candidate).stat().st_size<=1024*1024
                            and v10(header(prior/candidate).decode("utf-8-sig","ignore"))!=current):
                        shutil.copy2(prior/candidate,dest/ALTERNATE)
                        if amd.sha256_file(dest/ALTERNATE)!=amd.sha256_file(prior/candidate):
                            raise ValueError(f"Sauvegarde incomplète ({candidate}).")
                        break
            for name in (primary,ALTERNATE,"OptiScaler/fakenvapi.ini",ref.CONFIG,"ref_ui.ini"):
                if name==ALTERNATE and primary in names:
                    continue
                if name in names or not regular(prior,name):
                    continue
                target = dest/name
                target.parent.mkdir(parents=True,exist_ok=True)
                shutil.copy2(prior/name,target)
                if amd.sha256_file(target)!=amd.sha256_file(prior/name):
                    raise ValueError(f"Sauvegarde incomplète ({name}).")
        if tag:
            (dest/MARKER).write_text(tag)
        published = base/dest.name.removeprefix(".partial-")
        if published.exists() or published.is_symlink():
            raise ValueError("Nom de sauvegarde déjà utilisé.")
        dest = dest.rename(published)
        yield dest
    except BaseException:
        _discard(dest)
        raise
    else:
        for path in previous:
            _retire(path)


def prune(folder, dirs):
    # rmdir cannot remove any content, including new files created after planning.
    for name in dirs:
        try:
            if safe(folder,name):
                (folder/name).rmdir()
        except OSError:
            pass
