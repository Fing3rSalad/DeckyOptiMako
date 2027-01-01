"""Retire verified external OptiScaler copies without touching installed components."""
import hashlib
import json
from pathlib import Path
import re

from . import cleanup, diagnostics, external, games


def _blocked(settings, app):
    # A conflict journal may be the only pointer to the original files.
    return (any(settings.glob(f"external-{app}.json")) or
            any(settings.glob(f"external-{app}-conflict-*.json")))


def _known(path, name):
    key = name.casefold()
    if key in external.PROXIES:
        return external.is_proxy(path)
    if key == "optiscaler.ini":
        return True
    if key in external.LICENSES:
        return external.LICENSES[key] in cleanup.header(path).lower()
    if key == external.FSR_MANIFEST:
        meta = json.loads(path.read_text(encoding="utf-8-sig"))
        return (isinstance(meta,dict) and meta.get("backups")==[] and meta.get("reshade") is False
                and str(meta.get("opti_build","")).lower().startswith("optiscaler"))
    if key == external.LEGACY_MARKER.lower():
        # Keep the original marker alongside INIs and launch options.
        return path.stat().st_size<=65536
    if key.startswith("optiscaler/"):
        key = key[len("optiscaler/"):]
        if key not in {"optiscaler.log","fakenvapi.log"}:
            return external.support_file(path,key)
    return key in {"optiscaler.log","fakenvapi.log"} and key[:-4].encode() in cleanup.header(path).lower()


def _inspect(root, app, replacement):
    if (root.is_symlink() or not root.is_dir() or root.is_mount()
            or not cleanup.regular(root,"restore.json")):
        return None
    manifest = root/"restore.json"
    if manifest.stat().st_size>256*1024:
        return None
    stamp = cleanup.tree_stamp(root)
    raw = manifest.read_bytes()
    doc = json.loads(raw)
    if (not isinstance(doc,dict) or set(doc)-{"files","folder","launch","retention"}
            or not isinstance(doc.get("launch"),str) or not isinstance(doc.get("folder"),str)
            or not isinstance(doc.get("files"),dict) or not 1<=len(doc["files"])<=256):
        return None
    # Unmarked legacy copies are available only in the explicit confirmation dialog.
    if "retention" in doc:
        if doc["retention"]!=app or not cleanup.regular(root,"complete"):
            return None
        if (root/"complete").read_bytes()!=hashlib.sha256(raw).digest():
            return None
    elif replacement is not None:
        return None
    if (not Path(doc["folder"]).is_absolute() or (replacement is not None and doc["folder"]!=replacement)
            or not any(name.casefold() in external.PROXIES for name in doc["files"])):
        return None
    expected = {Path("restore.json")}
    if "retention" in doc:
        expected.add(Path("complete"))
    remove = []
    size = 0
    for name,digest in doc["files"].items():
        if (not name or "\\" in name or ":" in name or Path(name).as_posix()!=name
                or not cleanup.safe(root/"files",name) or Path(name).is_absolute()):
            return None
        rel = Path("files")/name
        path = root/rel
        if (not cleanup.regular(root,rel) or not _known(path,name)
                or games.amd.sha256_file(path)!=digest):
            return None
        expected.update(rel.parents)
        expected.add(rel)
        if path.suffix.lower()!=".ini" and name.casefold()!=external.LEGACY_MARKER.casefold():
            remove.append(rel)
            stat = path.stat()
            size += stat.st_blocks*512 if hasattr(stat,"st_blocks") else stat.st_size
    expected.discard(Path("."))
    if (not remove or set(stamp)-{""}!=expected or cleanup.tree_stamp(root)!=stamp
            or any((root/p).is_symlink() or (root/p).is_mount() for p in expected)):
        return None
    return root,stamp,doc,remove,size


def _scan(cache, settings, only=None, replacement=None):
    base = cache/"external-backups"
    if base.is_symlink() or not base.is_dir():
        return []
    plans = []
    for root in sorted(base.iterdir()):
        match = re.fullmatch(r"([0-9]{1,10})-[a-z0-9_]{8}",root.name)
        if not match or (only and match[1]!=only) or _blocked(settings,match[1]):
            continue
        try:
            profile = settings/f"game-{match[1]}.json"
            if profile.is_symlink():
                continue
            if profile.exists():
                state = json.loads(profile.read_bytes())
                if (not isinstance(state,dict) or "pending_from" in state
                        or not all(isinstance(state.get(k),str) for k in ("original","written"))):
                    continue
                if state.get("opti") and replacement is None and diagnostics.health(cache,state["opti"])[0]:
                    continue
            plan = _inspect(root,match[1],replacement)
            if plan:
                plans.append(plan)
        except (ValueError,OSError,RecursionError,KeyError,TypeError):
            continue
    return plans


def _retire(plan, settings):
    root,stamp,doc,remove,_ = plan
    app = root.name.split("-")[0]
    if root.parent.is_symlink() or _blocked(settings,app) or cleanup.tree_stamp(root)!=stamp:
        raise ValueError("Backup changed")
    keep = {n:v for n,v in doc["files"].items() if Path("files")/n not in remove}
    # Stage individual files. Never recursively delete the source directory.
    with cleanup.FileSwap(root,root.parent,"backups") as swap:
        swap.begin()
        try:
            for rel in [*remove,Path("restore.json"),*([Path("complete")] if "retention" in doc else [])]:
                if not cleanup.regular(root,rel) or games._identity(root/rel)!=stamp[rel]:
                    raise ValueError("Backup changed")
                swap.save(rel)
            if keep:
                info = dict(files=keep,folder=doc["folder"],launch=doc["launch"])
                (swap.work/"new").mkdir()
                (swap.work/"new/preferences.json").write_bytes(json.dumps(info).encode())
                swap.publish("preferences.json")
        except Exception:
            swap.undo()
            raise
    dirs = {p for rel in remove for p in rel.parents if p.parts}
    cleanup.prune(root,sorted(dirs,key=lambda p:-len(p.parts)))
    cleanup.prune(root.parent,[root.name])


def manual(cache,settings,token):
    plans = _scan(cache,settings)
    snapshot = [(r.name,sorted((str(k),v) for k,v in stamp.items()),doc) for r,stamp,doc,_,_ in plans]
    current = hashlib.sha256(json.dumps(snapshot,sort_keys=True).encode()).hexdigest()
    if token:
        if not plans or token!=current:
            return dict(error="changed")
        for plan in plans:
            _retire(plan,settings)
    return dict(token=current,bytes=sum(p[-1] for p in plans),count=len(plans),
                apps=sorted({p[0].name.split("-")[0] for p in plans}))


def after_replacement(cache,settings,app,data):
    patch = data.get("opti")
    base = cache/"external-backups"
    if (not patch or "pending_from" in data or base.is_symlink() or not base.is_dir()
            or not any(base.glob(f"{app}-*/complete"))):
        return
    cleanup.check_pending(Path(patch["folder"]))
    if diagnostics.health(cache,patch)[0]:
        return
    for plan in _scan(cache,settings,app,patch["folder"]):
        _retire(plan,settings)
