"""Merge per-game preferences into a fresh, validated bundle before deployment."""
import re
from . import cleanup, fsr4lite as amd, reframework as ref, releases

KEY = re.compile(r"^([ \t]*([A-Za-z0-9_.-]+)[ \t]*=[ \t]*)(.*)$")


def read(source, name):
    if not cleanup.regular(source,name):
        return ""
    path = source/name
    if path.stat().st_size>1024*1024:
        return ""
    try:
        text = path.read_bytes().decode("utf-8-sig")
    except UnicodeError:
        return ""
    return "" if "\0" in text else text


def entries(text):
    section = ""
    for index,line in enumerate(text.splitlines()):
        if line.strip().startswith("["):
            section = line.strip().casefold()
        elif match := KEY.fullmatch(line):
            yield index,(section,match[2].casefold()),match[1],match[3]


def merge_ini(path, saved, locked):
    """Only carry settings still present in the same section of the new template."""
    if not saved or not path.is_file() or path.is_symlink():
        return
    values = {key:value for _,key,_,value in entries(saved)}
    text = path.read_text(encoding="utf-8-sig")
    lines = text.splitlines()
    for i,key,prefix,_ in entries(text):
        section,name = key
        if (key in values and name not in locked and not name.endswith("path")
                and section not in ("[libraries]","[plugins]","[processfilter]")):
            lines[i] = prefix+values[key]
    updated = "\n".join(lines)+("\n" if text.endswith("\n") else "")
    if updated!=text:
        path.write_text(updated,encoding="utf-8")


def apply(cache, app, folder, staged, old, mode, bg3, info, modified):
    # For in-place component updates the live INIs are newer than any archive.
    sources = [folder] if old else cleanup.archives(cache,app)
    if not sources:
        return ()
    source = sources[0]
    locked = {k.casefold() for k in releases.REQUIRED}
    if mode=="rise":
        locked.update(k.casefold() for k in ref.RISE_KEYS)
    if bg3:
        locked.add("usefsr2dx11inputs")
    aux = "OptiScaler/fakenvapi.ini"
    for name in ("OptiScaler.ini",aux):
        if not old or name in modified:
            merge_ini(staged/name,read(source,name),locked if name!=aux else set())
    if old:
        return ()
    added = restore_ref(source,folder,staged) if mode else ()
    # Remember which values came from the archive, including forced overrides.
    info["restored"] = {name:[amd.sha256_file(source/name),amd.sha256_file(staged/name)]
                        for name in ("OptiScaler.ini",aux,ref.CONFIG,*added)
                        if cleanup.regular(source,name) and cleanup.regular(staged,name)
                        and (source/name).stat().st_size<=1024*1024}
    return added


def unchanged(cache, app, folder, old, names):
    restored = old.get("restored",{})
    if not names or not all(n in restored for n in names):
        return False
    sources = cleanup.archives(cache,app)
    if not sources:
        return False
    source = sources[0]
    return all(cleanup.regular(source,n) and cleanup.regular(folder,n) and
               restored[n]==[amd.sha256_file(source/n),amd.sha256_file(folder/n)]
               for n in names)


def restore_ref(source,folder,staged):
    cfg = staged/ref.CONFIG
    if not cfg.is_file():
        return ()
    # REFramework has no full template. Its staged keys enforce startup
    # behavior and the Rise aspect ratio. Keep all other saved preferences.
    saved = read(source,ref.CONFIG)
    required = cfg.read_text(encoding="utf-8")
    if all(marker in saved.encode() for marker in cleanup.TEXT[ref.CONFIG]):
        prefs = {key:prefix+value for _,key,prefix,value in entries(saved) if not key[0]}
        for _,key,prefix,value in entries(required):
            if key[1]=="reframeworkconfig_menukey_v2" and key in prefs:
                if prefs[key].split("=",1)[1].strip()!="45":
                    continue
            prefs[key] = prefix+value
        newline = "\r\n" if "\r\n" in saved else "\n"
        cfg.write_bytes("".join(line+newline for line in prefs.values()).encode())
    ui = "ref_ui.ini"
    if any(p.name.casefold()==ui for p in folder.iterdir()):
        return ()
    layout = read(source,ui)
    if "[Window][REFramework" in layout:
        (staged/ui).write_bytes(layout.encode())
        return (ui,)
    return ()
