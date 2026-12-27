"""Téléchargements officiels, vérification des empreintes et préparation hors jeu."""
import html
import json
import os
import re
import shutil
import subprocess
import tarfile
import tempfile
from pathlib import Path

from . import fsr4lite as amd, reframework as ref, optipatcher as op, opti_cache

SOURCES = {"patcher":"optiscaler/OptiPatcher","ref":"praydog/REFramework-nightly","opti": "optiscaler/OptiScaler", "mako": "eugeniosegala/MAKO"}


NIGHTLY_REPO = "optiscaler/OptiScaler-nightly"
SOURCES["nightly"] = NIGHTLY_REPO
OPTI_KINDS = ("opti", "nightly")


def is_nightly(version):
    return isinstance(version,str) and bool(re.fullmatch(r"nightly-\d{8}-[0-9a-f]{8}",version))


def profile_channel(data):
    patch = data.get("opti")
    if patch:
        return "nightly" if is_nightly(patch.get("version")) else "stable"
    return "nightly" if data.get("channel")=="nightly" else "stable"


def cache_key(channel):
    if channel not in ("stable","nightly"):
        raise ValueError("Canal OptiScaler invalide.")
    return "nightly" if channel=="nightly" else "opti"


def cached_version(root):
    path = root/"version"
    try:
        if not root.is_symlink() and not path.is_symlink() and path.is_file():
            return path.read_text().strip()
    except (OSError,ValueError):
        pass
    return ""


def matches_kind(kind,version):
    if kind=="nightly":
        return is_nightly(version)
    return kind=="opti" and bool(re.fullmatch(r"\d+\.\d+\.\d+",version))


def select(kind, releases):
    repo = SOURCES[kind]
    for release in releases:
        tag = release["tag_name"]
        if release.get("draft"):
            continue
        if kind == "patcher":
            if tag!="rolling":
                continue
            pattern = re.escape(op.FILE)
        elif kind == "nightly":
            if not re.fullmatch(r"nightly-\d{8}",tag):
                continue
            pattern = rf"OptiScaler_v10\.\d+\.\d+(?:-[a-z0-9.]+)?_{tag[8:]}_([a-f0-9]{{8}})\.7z"
        elif kind == "ref":
            version = ref.version(tag)
            if not version:
                continue
            pattern = r"REFramework\.zip"
        elif kind == "mako":
            if release.get("prerelease") or not re.fullmatch(r"render-v\d+\.\d+\.\d+", tag):
                continue
            version = tag[8:]
            pattern = re.escape(f"MAKO-Renderer-v{version}-linux.tar.xz")
        else:
            if release.get("prerelease") or not re.fullmatch(r"v\d+\.\d+\.\d+", tag):
                continue
            version = tag[1:]
            pattern = rf"OptiScaler_{re.escape(version)}-final[.\w-]*\.7z"
        for a in release["assets"]:
            name = a["name"]
            match = re.fullmatch(pattern, name, re.I)
            if not match:
                continue
            if kind=="nightly":
                version = tag+"-"+match[1].lower()
            url = f"https://github.com/{repo}/releases/download/{tag}/{name}"
            digest = a.get("digest") or ""
            if url != a["browser_download_url"] or not re.fullmatch(r"sha256:[0-9a-f]{64}", digest):
                raise ValueError("Origine ou empreinte GitHub invalide.")
            if kind=="patcher":
                stamp = a.get("updated_at","")
                if not re.fullmatch(r"\d{4}-\d\d-\d\dT\d\d:\d\d:\d\dZ",stamp):
                    raise ValueError("Date de publication OptiPatcher invalide.")
                version = stamp[:-1].replace("T"," ")
            result = dict(version=version, url=url, sha=digest[7:], name=name)
            if kind=="patcher":
                result["commit"] = op.revision(release.get("body"))
            if kind=="ref":
                result["build"] = tag
            return result
    raise ValueError("Aucune archive compatible publiée.")


PAGE_LIMIT = 4 * 1024 * 1024


def _page(url):
    # curl decompresses before writing stdout. Bound this stream even without
    # Content-Length, and never parse a truncated response.
    command = ["curl","-q","-fsSL","--proto","=https","--compressed","--max-time","20",url]
    with subprocess.Popen(command,stdout=subprocess.PIPE,env=amd._env()) as child:
        try:
            data = bytearray()
            while True:
                chunk = child.stdout.read(min(65536,PAGE_LIMIT+1-len(data)))
                if not chunk:
                    break
                if len(data)+len(chunk)>PAGE_LIMIT:
                    raise ValueError("Réponse GitHub trop volumineuse.")
                data.extend(chunk)
            code = child.wait(timeout=5)
            if code:
                raise subprocess.CalledProcessError(code,command)
        finally:
            if child.poll() is None:
                child.kill()
    return data.decode(errors="replace")


_SECTION = re.compile(r"<section\b[^>]*data-release-anchor=", re.I)
_SIZE_UNITS = {"b": 1, "byte": 1, "bytes": 1, "kb": 1024, "mb": 1024 ** 2, "gb": 1024 ** 3}


def parse_release_list(page: str, repo: str) -> list[dict]:
    """The releases on a github.com/<repo>/releases page: [{tag, prerelease, published_at}], as listed (newest first).
    Drafts are never on it."""
    out = []
    for part in _SECTION.split(page)[1:]:
        m = re.search(rf'href="/{re.escape(repo)}/releases/tag/([^"?#]+)"', part, re.I)
        if not m:
            continue
        tag = html.unescape(m.group(1))
        if any(r["tag"] == tag for r in out):
            continue
        when = re.search(r'<relative-time[^>]*\bdatetime="([^"]+)"', part)
        out.append({"tag": tag, "prerelease": bool(re.search(r">\s*Pre-release\s*<", part)),
                    "published_at": when.group(1) if when else None})
    return out


def parse_release_assets(page: str, repo: str, tag: str) -> list[dict]:
    """A release's files from github.com/<repo>/releases/expanded_assets/<tag>, shaped like the API's assets:
    [{name, browser_download_url, size (rounded, as the page shows it), digest}]. Source archives are left out."""
    prefix = f"/{repo}/releases/download/{tag}/"
    out = []
    for item in re.split(r"<li\b", page)[1:]:
        m = re.search(rf'href="({re.escape(prefix)}([^"]+))"', item, re.I)
        if not m:
            continue
        name = html.unescape(m.group(2))
        digest = re.search(r"sha256:[0-9a-fA-F]{64}", item)
        size = re.search(r">\s*([\d.]+)\s*(bytes?|[KMG]B)\s*<", item, re.I)
        out.append({"name": name, "browser_download_url": "https://github.com" + html.unescape(m.group(1)),
                    "size": int(float(size.group(1)) * _SIZE_UNITS[size.group(2).lower()]) if size else None,
                    "digest": digest.group(0).lower() if digest else None})
    return out


def release_list(repo: str, pages: int = 1) -> list[dict]:
    """Published releases from github.com's releases pages (10 a page), newest first."""
    out: list[dict] = []
    for n in range(1, pages + 1):
        listed = parse_release_list(_page(f"https://github.com/{repo}/releases?page={n}"), repo)
        out += [r for r in listed if all(r["tag"] != o["tag"] for o in out)]
        if len(listed) < 10:
            break
    if not out:
        raise RuntimeError("GitHub's releases page had no releases on it")
    return out


def release_assets(repo: str, tag: str) -> list[dict]:
    return parse_release_assets(_page(f"https://github.com/{repo}/releases/expanded_assets/{tag}"), repo, tag)


def latest(kind):
    repo = SOURCES[kind]
    if kind=="patcher":
        return select(kind,[json.loads(_page(f"https://api.github.com/repos/{repo}/releases/tags/rolling"))])
    if kind in ("ref","nightly"):
        return select(kind,json.loads(_page(f"https://api.github.com/repos/{repo}/releases?per_page=5")))
    try:
        for rel in release_list(repo):
            tag = rel["tag"]
            if not rel["prerelease"] and re.fullmatch(r"render-v[0-9.]+" if kind=="mako" else r"v\d+\.\d+\.\d+", tag):
                return select(kind,[dict(tag_name=tag, prerelease=rel["prerelease"],
                                         assets=release_assets(repo,tag))])
    except (RuntimeError, ValueError, subprocess.SubprocessError):
        pass
    return select(kind,json.loads(_page(f"https://api.github.com/repos/{repo}/releases?per_page=15")))


def enable_dx11(folder, bg3=False):
    """Update an existing template or managed game without resetting other keys."""
    ini = folder / "OptiScaler.ini"
    if not ini.is_file() or ini.is_symlink():
        return False
    before = ini.read_bytes()
    after = re.sub(rb"(?mi)^Dx11Upscaler[ \t]*=[ \t]*auto[ \t]*(?=\r?$)",
                   b"Dx11Upscaler=ffx_12" if re.search(rb"(?mi)^Fsr4GpuSupport\s*=",before)
                   else b"Dx11Upscaler=fsr31_12", before)
    if bg3:
        after = re.sub(rb"(?mi)^UseFsr2Dx11Inputs[ \t]*=[ \t]*auto[ \t]*(?=\r?$)",
                       b"UseFsr2Dx11Inputs=true", after)
    if after == before:
        return False
    with tempfile.NamedTemporaryFile(dir=folder, delete=False) as tmp:
        tmp.write(after)
    temp = Path(tmp.name)
    try:
        shutil.copymode(ini, temp)
        temp.replace(ini)
    finally:
        temp.unlink(missing_ok=True)
    return True


REQUIRED = {"Dx11Upscaler":"fsr31_12", "Dx12Upscaler":"fsr31", "UpscalerIndex":"0", "OptiDllPath":"OptiScaler",
                       "Fsr4Update":"true", "Fsr4ForceEnableInt8":"3", "FGOutput":"nofg"}


NIGHTLY_REQUIRED = {
    "Dx11Upscaler":"ffx_12", "Dx12Upscaler":"ffx", "VulkanUpscaler":"ffx_12",
    "UpscalerIndex":"0", "OptiDllPath":"OptiScaler", "Fsr4GpuSupport":"4",
    "Fsr4Model":"3", "FGOutput":"nofg", "UseFakenvapi":"true",
}


def configure(folder, nightly=False):
    ini = folder / "OptiScaler.ini"
    text = ini.read_text(encoding="utf-8-sig")
    if nightly:
        text, count = re.subn(r"(?mi)^(\[FrameGen\][^\[]*?^Enabled[ \t]*=).*$",r"\g<1>false",text)
        if count != 1:
            raise ValueError("Section FrameGen incompatible.")
    for key, value in (NIGHTLY_REQUIRED if nightly else REQUIRED).items():
        text, count = re.subn(rf"(?mi)^{key}[ \t]*=.*$", f"{key}={value}", text)
        if count != 1:
            raise ValueError(f"OptiScaler incompatible avec le profil Lite ({key}).")
    ini.write_text(text, encoding="utf-8")


def ensure_lite(support, previous):
    """Prefer the verified 4.1.2 library, independently of the stable wrapper."""
    target = support/amd.UPSCALER
    if target.is_file() and amd.sha256_file(target)==amd.SHA412:
        return
    cached = previous/amd.UPSCALER
    if cached.is_file() and not cached.is_symlink() and amd.sha256_file(cached)==amd.SHA412:
        shutil.copyfile(cached,target)
    else:
        with tempfile.TemporaryDirectory(dir=support.parent) as tmp:
            archive = Path(tmp)/"lite.7z"
            url = "https://github.com/optiscaler/OptiScaler/releases/download/v0.9.5/Optiscaler_0.9.5-final.20261116.7z"
            subprocess.run(["curl","-q","-fsSL","--proto","=https","--max-time","300","-o",str(archive),url],
                           check=True,env=amd._env(),timeout=310)
            if amd.sha256_file(archive)!="77e3ed76bed04e1fb32bacb5a72799ff172f3da22ed5231c0cf3e84fe6761662":
                raise ValueError("Archive source FSR Lite non reconnue.")
            subprocess.run(["7z","e","-y",f"-o{tmp}",str(archive),amd.UPSCALER],
                           check=True,env=amd._env(),timeout=120,stdout=subprocess.DEVNULL)
            amd.verify_lite(Path(tmp))
            shutil.copyfile(Path(tmp)/amd.UPSCALER,target)
    amd.verify_lite(support)


# FSR 4.1.2 driver libraries omitted from the v10 distribution.
DRIVERS = {
    "amdxcffx64.dll": "c33a287f3048bf02311cae430b6a977500b94ca7b315cd7bff751e6b03e483e3",
    "amdvkffx64.dll": "80e761f7c8c0ec8ead7b321df01911baaf917defae51388d29eaecb1d6bc58bd",
}
MIRRORS = ("https://gitlab.com/db1261/fsr4-files/-/raw/main/",
           "https://pub-b170628a8d834de98909a5878680e8d8.r2.dev/fsr4/")


def ensure_drivers(support, previous):
    for name, digest in DRIVERS.items():
        dest = support/name
        cached = previous/name
        if not previous.is_symlink() and not cached.is_symlink() and cached.is_file() and amd.sha256_file(cached)==digest:
            shutil.copyfile(cached,dest)
            continue
        for base in MIRRORS:
            try:
                subprocess.run(["curl","-q","-fsSL","--proto","=https","--max-filesize","90000000",
                                "--max-time","180","-o",str(dest),base+name],
                               env=amd._env(), check=True, timeout=190)
            except subprocess.SubprocessError:
                continue
            if amd.sha256_file(dest)==digest:
                break
        else:
            raise ValueError(f"{name} indisponible ou empreinte incorrecte. Canal conservé.")


def prepare_opti(archive, folder, previous, nightly=False):
    support = folder / "OptiScaler"
    support.mkdir(parents=True)
    root = folder if nightly else support
    files = (["OptiScaler.dll","OptiScaler.ini","OptiScaler/*.dll","OptiScaler/D3D12_OptiScaler/D3D12Core.dll"]
             if nightly else ["*.dll","*.ini","D3D12_Optiscaler/*"])
    subprocess.run(["7z","x","-y",f"-o{root}",str(archive),*files],
                   env=amd._env(), check=True, stdout=subprocess.DEVNULL, timeout=180)
    if any(p.is_symlink() or not (p.is_dir() or p.is_file()) for p in folder.rglob("*")):
        raise ValueError("Archive OptiScaler incompatible.")
    if nightly:
        for name in ("amd_fidelityfx_loader_dx12.dll","amd_fidelityfx_loader_vk.dll",
                     "amd_fidelityfx_upscaler_vk.dll","D3D12_OptiScaler/D3D12Core.dll"):
            if not (support/name).is_file():
                raise ValueError(f"Nightly incomplète ({name}).")
    else:
        (support / "OptiScaler.ini").rename(folder / "OptiScaler.ini")
    (root / "OptiScaler.dll").rename(folder / "dxgi.dll")
    configure(folder,nightly)
    ensure_lite(support,previous)
    if nightly:
        ensure_drivers(support,previous)


def install_mako(archive, tmp, home, version, before_install=None):
    from . import games
    folder = tmp / "renderer"
    with tarfile.open(archive, "r:xz") as tar:
        for item in tar:
            if not (item.isfile() or item.isdir()) or Path(item.name).is_absolute() or ".." in Path(item.name).parts:
                raise ValueError("Archive MAKO incompatible.")
            tar.extract(item, folder, **({"filter":"data"} if hasattr(tarfile,"data_filter") else {}))
    if (folder / "MAKO-Renderer-version.txt").read_text().strip() != version:
        raise ValueError("La version de MAKO ne correspond pas.")
    if os.geteuid() == 0 or home.stat().st_uid != os.geteuid():
        raise PermissionError("MAKO nécessite une session Decky sans privilèges.")
    env = dict(amd._env(), HOME=str(home), MAKO_INSTALL_PREFIX=str(home / ".local"),
               MAKO_INSTALLER_ASSUME_YES="1", MAKO_INSTALLER_NO_LAUNCH="1")
    fd=before_install() if before_install else None
    games.require_idle_mako(home)
    subprocess.run(["bash",str(folder / "Install MAKO Renderer"),"--install"], env=env,
                   pass_fds=() if fd is None else (fd,),
                   cwd=folder, check=True, timeout=300, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)


def install(kind, asset, home, cache):
    cache.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=cache) as tmp:
        tmp = Path(tmp)
        archive = tmp / asset["name"]
        subprocess.run(["curl","-q","-fsSL","--proto","=https","--retry","2","--max-time","300","-o",str(archive),asset["url"]],
                       env=amd._env(), check=True)
        if amd.sha256_file(archive) != asset["sha"]:
            raise ValueError("Empreinte incorrecte, installation annulée.")
        if kind == "mako":
            install_mako(archive, tmp, home, asset["version"],asset.get("before_install"))
            return
        if kind=="ref":
            ref.install(archive,cache/"reframework",asset)
            return
        folder = tmp / "bundle"
        if kind=="patcher":
            commit = asset["commit"]
            if not re.fullmatch(op.REVISION,commit):
                raise ValueError("Révision OptiPatcher invalide.")
            url = f"https://raw.githubusercontent.com/{SOURCES[kind]}/{commit}/OptiPatcher/dllmain.cpp"
            source = subprocess.check_output(["curl","-q","-fsSL","--proto","=https","--max-filesize","2097152",
                                              "--max-time","25",url],env=amd._env()).decode("utf-8-sig")
            op.prepare(archive,folder,asset,source,op.catalogue(cache)[0])
            return op.publish(folder,cache/kind)
        else:
            if not matches_kind(kind,asset["version"]):
                raise ValueError("Canal OptiScaler incohérent.")
            prepare_opti(archive, folder, cache/kind/"OptiScaler",kind=="nightly")
            (folder / "version").write_text(asset["version"])
            opti_cache.seal(folder)
        old = cache / kind
        if old.is_symlink() or (old.exists() and not old.is_dir()):
            raise ValueError("Cache OptiScaler inattendu.")
        expected = asset.get("previous_inventory")
        if old.exists()!=bool(expected) or (expected and opti_cache.verified(old)!=expected):
            raise ValueError("Cache OptiScaler modifié pendant le téléchargement. Mise à jour annulée.")
        if expected:
            op.exchange_bundle(folder,old)
        else:
            folder.rename(old)
