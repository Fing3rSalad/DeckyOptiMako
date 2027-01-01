"""Detect external integrations without loading DLLs or executing shell commands."""
from functools import lru_cache
import hashlib
import json
import os
from pathlib import Path
import re
import shlex
import shutil
import tempfile
from . import cleanup, fsr4lite as amd, elden_launch
from .defaults import HOOKS
from .target import Target

PROXIES = set(HOOKS) | {"d3d11.dll","d3d9.dll","dinput8.dll","xinput1_3.dll","xinput1_4.dll",
                        "nvngx.dll","optiscaler.dll","dbgcore.dll","winhttp.dll","winmm.dll"}
EXTRAS = {"optiscaler.ini","optiscaler.log","optiscaler.dll","optipatcher.asi","fakenvapi.dll",
          "fakenvapi.ini","fakenvapi.log","dlssg_to_fsr3_amd_is_better.dll","libxell.dll",
          "libxess.dll","libxess_dx11.dll","libxess_fg.dll","d3d12_optiscaler/d3d12core.dll",
          "plugins/optipatcher.asi","optipatcher/optipatcher.asi",
          *("amd_fidelityfx_"+part+api+".dll" for part in ("","framegeneration_","upscaler_")
            for api in ("dx12","vk"))}
WORD = re.compile(r'''(?:[^\s"'\\]|\\.|"[^"\\]*(?:\\.[^"\\]*)*"|'[^']*')+''')
WRAPPER = {
    "mako": re.compile(r"mako(?:[-_](?:run|launch|wrapper|launcher))?(?:\.sh)?$",re.I),
    "opti": re.compile(r"optiscaler(?:[-_](?:run|launch|wrapper|launcher))?(?:\.sh)?$",re.I),
}
ENV = {"mako":re.compile(r"MAKO_[A-Z0-9_]+="),"opti":re.compile(r"OPTISCALER_[A-Z0-9_]+=")}
AMBIGUOUS = "Commande complexe. Utilise le gestionnaire d’origine ou les propriétés Steam."


def words(line):
    tokens=[]
    end=0
    for match in WORD.finditer(line):
        if line[end:match.start()].strip():
            raise ValueError(AMBIGUOUS)
        values=shlex.split(match[0])
        if len(values)!=1:
            raise ValueError(AMBIGUOUS)
        tokens.append((values[0],match.start(),match.end()))
        end=match.end()
    if line[end:].strip():
        raise ValueError(AMBIGUOUS)
    return tokens


def strip_override(value,hooks):
    keep=[]
    changed=False
    known=set(hooks)|{"optiscaler"}
    for entry in value.split("=",1)[1].split(";"):
        names,sep,mode=entry.partition("=")
        group=names.split(",")
        rest=[n for n in group if n.casefold().removesuffix(".dll") not in known]
        if sep and mode.lower() in ("n,b","n","native,builtin","native") and len(rest)!=len(group):
            changed=True
            if rest:
                keep.append(",".join(rest)+"="+mode)
        else:
            keep.append(entry)
    if not changed:
        return None
    if any(c in value for c in "$\\\x60"):
        raise ValueError(AMBIGUOUS)
    remaining=";".join(keep).strip(";")
    return "WINEDLLOVERRIDES="+shlex.quote(remaining) if remaining else ""


def rewrite(line,kind,hooks=(),*,probe=False):
    """Edit only complete tokens before %command%, preserving other arguments verbatim."""
    tokens=words(line)
    values=[t[0] for t in tokens]
    stop=values.index("%command%") if "%command%" in values else len(tokens)
    edits={}
    for i,value in enumerate(values[:stop]):
        if ENV[kind].match(value):
            edits[i]=""
        elif value.startswith(("LD_PRELOAD=","VK_INSTANCE_LAYERS=")):
            key,raw=value.split("=",1)
            parts=re.split(r"[: ]+" if key=="LD_PRELOAD" else ":",raw)
            def belongs(part):
                name=part.rsplit("/",1)[-1].lower()
                if kind=="mako":
                    return name.startswith("vk_layer_mako_") or bool(re.fullmatch(r"libmako[-_][\w.-]+\.so(?:\.\d+)*",name))
                return bool(re.fullmatch(r"(?:lib)?optiscaler(?:[-_][\w.-]+)?\.so",name))
            rest=[p for p in parts if not belongs(p)]
            if rest!=parts:
                if any(c in raw for c in "$\\\x60"):
                    raise ValueError(AMBIGUOUS)
                edits[i]=key+"="+shlex.quote(":".join(rest)) if rest else ""
        elif "=" not in value and WRAPPER[kind].fullmatch(value.rsplit("/",1)[-1]):
            if probe:
                return None
            if stop==len(tokens):
                raise ValueError(AMBIGUOUS)
            edits[i]=""
            if i and values[i-1] in ("bash","sh","/bin/bash","/bin/sh"):
                edits[i-1]=""
            j=i+1
            while j<stop:
                opt=values[j]
                if opt=="--":
                    edits[j]=""
                    break
                if opt in ("--profile","--config","--launch-config","--mode","--multiplier"):
                    if j+1>=stop or values[j+1].startswith("-"):
                        raise ValueError(AMBIGUOUS)
                    edits[j]=edits[j+1]=""
                    j+=2
                elif re.fullmatch(r"--(?:profile|config|launch-config|mode|multiplier)=.+",opt):
                    edits[j]=""
                    j+=1
                elif opt.startswith("-"):
                    raise ValueError(AMBIGUOUS)
                else:
                    break
        elif kind=="opti" and value.startswith("WINEDLLOVERRIDES="):
            replacement=strip_override(value,hooks)
            if replacement is not None:
                edits[i]=replacement
                if i+1<stop and values[i+1]=="SteamDeck=0":
                    edits[i+1]=""
                elif i>0 and values[i-1]=="SteamDeck=0":
                    edits[i-1]=""
    if not edits:
        return line
    if probe:
        return None
    if line.count("%command%")>1 or any(c in line for c in ("\n","\r","\x60","$(","&&","|",">","<")):
        raise ValueError(AMBIGUOUS)
    if any(";" in token and not token.startswith("WINEDLLOVERRIDES=") for token in values):
        raise ValueError(AMBIGUOUS)
    if any("%command%" in v and v!="%command%" for v in values):
        raise ValueError(AMBIGUOUS)
    if any(v in ("sh","bash","/bin/sh","/bin/bash") and i+1<stop and values[i+1]=="-c" for i,v in enumerate(values)):
        raise ValueError(AMBIGUOUS)
    if values and values[0] in ("env","/usr/bin/env") and all(edits.get(j)=="" for j in range(1,stop)):
        edits[0]=""
    for i,replacement in sorted(edits.items(),reverse=True):
        _,a,b=tokens[i]
        if not replacement:
            while b<len(line) and line[b].isspace():
                b+=1
        line=line[:a]+replacement+line[b:]
    return "" if line.strip()=="%command%" else line.strip()


def detected(line,kind,hooks=()):
    try:
        return rewrite(line,kind,hooks,probe=True) is None
    except ValueError:
        return bool(re.search(r"(?i)mako[-_]" if kind=="mako" else r"(?i)optiscaler",line))


PROXY_BLOCK = 128 * 1024
_SIGNATURES = tuple(tuple(s.encode(enc) for enc in ("ascii","utf-16le"))
                    for s in ("optiscaler.ini","optiscaler.dll","optiscaler.pdb"))
_PREFIXES = (b"optiscaler.", "optiscaler.".encode("utf-16le"))
_OVERLAP = max(len(sig) for pair in _SIGNATURES for sig in pair)-1


def _proxy_signatures(path):
    with path.open("rb") as f:
        if f.read(2)!=b"MZ":
            return False
        f.seek(max(0,os.fstat(f.fileno()).st_size-4*1024*1024))
        tail = b""
        found = set()
        remaining = 4*1024*1024
        while remaining:
            block = f.read(min(PROXY_BLOCK,remaining))
            if not block:
                break
            remaining -= len(block)
            data = (tail + block).lower()
            tail = data[-_OVERLAP:]
            for encoding,prefix in enumerate(_PREFIXES):
                if prefix not in data:
                    continue
                for index,pair in enumerate(_SIGNATURES):
                    if index not in found and pair[encoding] in data:
                        found.add(index)
                        if len(found)==2:
                            return True
    return False


@lru_cache(maxsize=128)
def _preview_proxy(path,identity):
    return _proxy_signatures(path)


def is_proxy(path, *, preview=False):
    if path.is_symlink() or not path.is_file():
        return False
    if preview:
        st = path.stat()
        return _preview_proxy(path,(st.st_dev,st.st_ino,st.st_size,st.st_mtime_ns,st.st_ctime_ns))
    return _proxy_signatures(path)


FSR_MANIFEST = ".fsr4lite/manifest.json"
LEGACY_MARKER = "FRAMEGEN_PATCH"
UNSAFE_LEGACY = "FRAMEGEN_PATCH incompatible ou sauvegardes à restaurer. Utilise le gestionnaire d’origine."
EXTRA_DLLS = {"amd_fidelityfx_loader_dx12.dll","amd_fidelityfx_loader_vk.dll",
              "amdxcffx64.dll","amdvkffx64.dll"}
SDK_README = "custom/custom plugins readme.txt"
LICENSES = {
    "licenses/directx_license.txt": b"microsoft software license terms",
    "licenses/fidelityfx_v1_license.md": b"advanced micro devices",
    "licenses/fidelityfx_v2_license.md": b"advanced micro devices",
    "licenses/xess_license.txt": b"intel simplified software license",
}
UNSAFE_MANIFEST = "Manifeste FSR4Lite incomplet ou incompatible. Utilise le gestionnaire d’origine."


def support_file(path,relative):
    if relative in EXTRAS:
        if relative.endswith((".dll",".asi")):
            return path.is_file() and not path.is_symlink() and cleanup.header(path).startswith(b"MZ")
        return True
    if relative not in EXTRA_DLLS and relative!=SDK_README:
        return False
    if not path.is_file() or path.is_symlink():
        return False
    marker=b"MZ" if relative in EXTRA_DLLS else b"OptiScaler Plugin SDK"
    return cleanup.header(path).startswith(marker)


def manifest_inventory(folder):
    """Treat the external manifest as claims, never as arbitrary paths to remove."""
    path=folder/FSR_MANIFEST
    if not cleanup.regular(folder,FSR_MANIFEST) or path.stat().st_size>65536:
        raise ValueError(UNSAFE_MANIFEST)
    try:
        meta=json.loads(path.read_text(encoding="utf-8-sig"))
    except (ValueError,RecursionError) as exc:
        raise ValueError(UNSAFE_MANIFEST) from exc
    if not isinstance(meta,dict) or meta.get("backups")!=[] or meta.get("reshade") is not False:
        raise ValueError(UNSAFE_MANIFEST)
    proxy,exe,created=meta.get("proxy"),meta.get("exe_name"),meta.get("created")
    if (not isinstance(proxy,str) or proxy.casefold() not in PROXIES
            or not isinstance(exe,str) or Path(exe).name!=exe or not exe.lower().endswith(".exe")
            or any(c in exe for c in "/\\:\0") or not cleanup.safe(folder,exe) or not (folder/exe).is_file()
            or not isinstance(meta.get("opti_build"),str) or not meta["opti_build"].lower().startswith("optiscaler")
            or not isinstance(created,list) or not 1<=len(created)<=128):
        raise ValueError(UNSAFE_MANIFEST)
    if any(not isinstance(n,str) or any(c in n for c in "\\:\0") or Path(n).as_posix()!=n
           or not cleanup.regular(folder,n) for n in created):
        raise ValueError(UNSAFE_MANIFEST)
    names={n.casefold() for n in created}
    if (len(names)!=len(created) or proxy not in created or "optiscaler.ini" not in names
            or not is_proxy(folder/proxy)):
        raise ValueError(UNSAFE_MANIFEST)
    for n in created:
        key=n.casefold()
        file=folder/n
        if n==proxy:
            continue
        if key=="optiscaler.ini":
            valid=b"optiscaler" in cleanup.header(file).lower()
        elif key in LICENSES:
            valid=LICENSES[key] in cleanup.header(file).lower()
        elif key.startswith("optiscaler/"):
            valid=support_file(file,key.removeprefix("optiscaler/"))
            if key.endswith((".dll",".asi")):
                valid=valid and cleanup.header(file).startswith(b"MZ")
        else:
            valid=False
        if not valid:
            raise ValueError(UNSAFE_MANIFEST)
    files=[*created,FSR_MANIFEST]
    # The log is generated on first launch, outside the installer's inventory.
    if cleanup.regular(folder,"OptiScaler.log") and b"optiscaler" in cleanup.header(folder/"OptiScaler.log").lower():
        files.append("OptiScaler.log")
    return True,{proxy.casefold()[:-4]},sorted(files)


def check_legacy(folder,name,appid):
    """Verify ownership of the marker only. Its file list is not proof of DLL ownership."""
    path=folder/name
    if not cleanup.regular(folder,name) or path.stat().st_size>65536:
        raise ValueError(UNSAFE_LEGACY)
    try:
        meta=json.loads(path.read_text(encoding="utf-8-sig"))
        if not isinstance(meta,dict):
            raise ValueError
        target=meta.get("target_dir")
        proxy=meta.get("dll_name")
        version=meta.get("optiscaler_version")
        if (not appid or str(meta.get("appid"))!=str(appid) or meta.get("backed_up_files")!=[]
                or not isinstance(version,str) or not version.strip()
                or not isinstance(proxy,str) or proxy.casefold() not in PROXIES
                or not isinstance(target,str) or not Path(target).is_absolute()
                or Path(target).resolve(strict=True)!=folder.resolve(strict=True)):
            raise ValueError
    except (ValueError,OSError,RuntimeError) as exc:
        raise ValueError(UNSAFE_LEGACY) from exc


def inventory(folder,full=False,extra=(),*,preview=False,appid=None):
    paths=list(folder.iterdir())
    found,hooks,files=opti_inventory(folder,paths,full,extra,preview=preview)
    markers=[p.name for p in paths if p.name.casefold()==LEGACY_MARKER.casefold()]
    if not markers:
        return found,hooks,files
    if full:
        if len(markers)!=1:
            raise ValueError(UNSAFE_LEGACY)
        check_legacy(folder,markers[0],appid)
    return True,hooks,sorted(files+markers)


def opti_inventory(folder,paths,full,extra,*,preview):
    marker=folder/".fsr4lite"
    if marker.is_symlink() or (folder/FSR_MANIFEST).is_symlink() or (folder/FSR_MANIFEST).exists():
        return manifest_inventory(folder) if full else (True,set(),[])
    hooks=set()
    files=[]
    found=False
    for path in paths:
        name=path.name.casefold()
        if (name in PROXIES or name in extra) and is_proxy(path,preview=preview and not full):
            hooks.add(name[:-4])
            files.append(path.name)
            found=True
        elif name in ("optiscaler.ini","optiscaler.log","optiscaler.dll"):
            found |= name!="optiscaler.log"
            if name!="optiscaler.dll":
                files.append(path.name)
        elif name=="optiscaler":
            found=True
            if full and (path.is_symlink() or not path.is_dir()):
                raise ValueError("Dossier OptiScaler inattendu. Utilise le gestionnaire d’origine.")
            if full and path.is_dir() and not path.is_symlink():
                for p in path.rglob("*"):
                    relative=p.relative_to(path).as_posix().casefold()
                    if support_file(p,relative) and (relative!="optiscaler.dll" or is_proxy(p)):
                        files.append(p.relative_to(folder).as_posix())
    if not found:
        return False,set(),[]
    if full and not hooks:
        raise ValueError("Éléments OptiScaler ambigus. Aucune DLL de chargement reconnue. Vérifie le dossier du jeu avec le gestionnaire d’origine.")
    if full and any(not cleanup.regular(folder,n) for n in files):
        raise ValueError("Lien ou fichier partagé détecté. Utilise le gestionnaire d’origine.")
    return True,hooks,sorted(files)


def scan(game,line,full=False,*,preview=False):
    if not game or game.get("native") or not game.get("install_found"):
        return False,None,set(),[]
    root=Path(game["install_path"]).resolve()
    candidates=game.get("_executables")
    folders=[root]
    if candidates is None:
        folder=locate(game)
        if folder and folder!=root:
            folders.append(folder)
    else:
        for exe in candidates:
            if len(folders)>=16:
                break
            if (str(game.get("appid"))=="1245620" and elden_launch.SESSION.fullmatch(exe.parent.name)
                    and exe.parent.parent.resolve()==root/"Game"):
                continue
            parent=exe.parent.resolve()
            if parent not in folders and not Target()._is_bad_exe(exe):
                folders.append(parent)
    extra=set()
    for entry in re.findall(r"(?i)([\w.,-]+)=(?:n,b|native,builtin|native|n)\b",line):
        extra.update(n.removesuffix(".dll")+".dll" for n in entry.lower().split(","))
    result=None
    for folder in folders:
        if not folder.is_dir() or folder.resolve()!=folder or not folder.is_relative_to(root):
            continue
        found,hooks,files=inventory(folder,full,extra,preview=preview,appid=game.get("appid"))
        if found:
            if result and full:
                raise ValueError("Plusieurs installations détectées. Utilise leur gestionnaire d’origine.")
            result=True,folder,hooks,files
            if not full:
                return result
    return result or (False,None,set(),[])


def locate(game):
    if not game or game.get("native") or not game.get("install_found"):
        return None
    folder,exe=Target()._guess_patch_target(game)
    root=Path(game["install_path"]).resolve()
    if not exe or not folder.resolve().is_relative_to(root):
        return None
    return folder.resolve()


def inspect(game,line,data):
    if not game:
        return {}
    result={}
    if not data.get("mako") and detected(line,"mako"):
        result["mako"]=True
    if not data.get("opti") and not game.get("native"):
        found,_,hooks,_=scan(game,line,preview=True)
        if found or detected(line,"opti",hooks):
            result["opti"]=True
    return result


def restore_known(cleaned,previous):
    # Only undo the placeholder added by a launcher. Never discard newer arguments.
    if not isinstance(previous,str):
        return cleaned
    base=previous.strip()
    wrapped=base if "%command%" in base else ("%command% "+base).strip()
    if cleaned in (base,wrapped) or (not cleaned and wrapped=="%command%"):
        return previous
    return cleaned


def plan(game,line,data,kind):
    if kind not in ("opti","mako") or not game or data.get(kind) or "pending_from" in data:
        raise ValueError("Profil indisponible ou déjà géré. Rouvre le panneau.")
    if not game.get("settled",True):
        raise ValueError("Attends la fin de l’installation Steam.")
    _,folder,hooks,names=scan(game,line,True) if kind=="opti" else (False,None,set(),[])
    if folder and any((folder/"OptiScaler"/marker).exists() for marker in (".optimako-owned",".legion-owned")):
        raise ValueError("Dossier attribué à OptiMako. Vérifie les autres profils avant le retrait.")
    launch=rewrite(line,kind,hooks)
    marker_only=len(names)==1 and names[0].casefold()==LEGACY_MARKER.casefold()
    if kind=="opti" and folder and not hooks and not marker_only and "WINEDLLOVERRIDES=" in line and launch==line:
        raise ValueError("DLL de chargement non identifiée. Vérifie les options Steam avec le gestionnaire d’origine.")
    if not names and launch==line:
        raise ValueError("Aucun élément identifiable avec certitude. Utilise le gestionnaire d’origine.")
    if data.get("opti") or data.get("mako"):
        if line!=data["written"] and launch!=data["written"]:
            raise ValueError("Options Steam modifiées. Vérifie le profil actif avant le nettoyage.")
        original=rewrite(data["original"],kind,hooks)
        if launch!=line:
            launch=restore_known(launch,data["written"])
    else:
        if launch!=line and data.get("written")==data.get("original"):
            launch=restore_known(launch,data.get("original"))
        original=launch
    files={n:amd.sha256_file(folder/n) for n in names}
    payload=[game["appid"],kind,str(folder),files,line,launch,data]
    token=hashlib.sha256(json.dumps(payload,sort_keys=True).encode()).hexdigest()
    return dict(token=token,launch=launch,original=original,folder=folder,files=files)


def restore_file(backup,folder,name,digest):
    source=backup/"files"/name
    target=folder/name
    if folder.is_symlink() or not cleanup.safe(folder,name) or not cleanup.regular(backup,"files/"+name):
        raise ValueError("Chemin de récupération inattendu.")
    if target.exists():
        if cleanup.regular(folder,name) and amd.sha256_file(target)==digest:
            return
        raise ValueError("Fichier réapparu entre-temps.")
    # Publish a verified copy on the game's filesystem without replacing a concurrent file.
    with tempfile.TemporaryDirectory(dir=target.parent,prefix=".optimako-recover-") as tmp:
        staged=Path(tmp)/"copy"
        shutil.copy2(source,staged)
        if amd.sha256_file(staged)!=digest or not cleanup.safe(folder,name):
            raise ValueError("Copie de récupération non vérifiée.")
        if os.name=="nt":
            staged.rename(target)  # On Windows rename refuses an existing destination.
        else:
            os.link(staged,target)
    if not cleanup.regular(folder,name) or amd.sha256_file(target)!=digest:
        raise ValueError("Fichier restauré non vérifié.")


def preserve(cache,app,folder,files,line,commit,record=None):
    """Store a verified recovery copy before removing individual recognized files."""
    base=cache/"external-backups"
    if base.is_symlink():
        raise ValueError("Dossier de sauvegarde inattendu.")
    base.mkdir(parents=True,exist_ok=True)
    backup=Path(tempfile.mkdtemp(dir=base,prefix=app+"-"))
    inventory=json.dumps(dict(folder=str(folder or ""),files=files,launch=line,retention=app)).encode()
    (backup/"restore.json").write_bytes(inventory)
    removed=[]
    for n,sha in files.items():
        dest=backup/"files"/n
        dest.parent.mkdir(parents=True,exist_ok=True)
        if not cleanup.regular(folder,n):
            raise ValueError("Fichier modifié. Réessaie.")
        shutil.copy2(folder/n,dest)
        if amd.sha256_file(dest)!=sha:
            raise ValueError("Copie de récupération non vérifiée.")
    if record:
        record(backup.name)
    try:
        for n,sha in files.items():
            if not cleanup.regular(folder,n) or amd.sha256_file(folder/n)!=sha:
                raise ValueError("Le dossier a changé. Réessaie.")
            (folder/n).unlink()
            removed.append(n)
        commit()
    except Exception as cause:
        failures=[]
        for n in removed:
            try:
                restore_file(backup,folder,n,files[n])
            except Exception as exc:
                failures.append(f"{n} ({exc})")
        if failures:
            raise ValueError(f"Nettoyage interrompu ({cause}). Restauration incomplète. "
                             f"Vérifie external-backups/{backup.name}/files/ · "+", ".join(failures)) from cause
        raise
    if files:
        dirs={p for n in files for p in Path(n).parents if p.parts}
        cleanup.prune(folder,[str(p) for p in sorted(dirs,key=lambda p:-len(p.parts))])
        # Without a completion receipt the backup must be kept for recovery.
        try:
            with (backup/"complete").open("xb") as receipt:
                receipt.write(hashlib.sha256(inventory).digest())
        except OSError:
            pass

