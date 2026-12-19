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

from . import fsr4lite as amd

SOURCES = {"opti": "optiscaler/OptiScaler-nightly", "mako": "eugeniosegala/MAKO"}


def select(kind, releases):
    repo = SOURCES[kind]
    for release in releases:
        tag = release["tag_name"]
        if release.get("draft"):
            continue
        if kind == "mako":
            if release.get("prerelease") or not re.fullmatch(r"render-v\d+\.\d+\.\d+", tag):
                continue
            version = tag[8:]
            pattern = re.escape(f"MAKO-Renderer-v{version}-linux.tar.xz")
        else:
            if not re.fullmatch(r"nightly-\d{8}", tag):
                continue
            version = tag[8:]
            pattern = r"OptiScaler_[\w.-]+\.7z"
        for a in release["assets"]:
            name = a["name"]
            if not re.fullmatch(pattern, name, re.I):
                continue
            url = f"https://github.com/{repo}/releases/download/{tag}/{name}"
            digest = a.get("digest") or ""
            if url != a["browser_download_url"] or not re.fullmatch(r"sha256:[0-9a-f]{64}", digest):
                raise ValueError("Origine ou empreinte GitHub invalide.")
            return dict(version=version, url=url, sha=digest[7:], name=name)
    raise ValueError("Aucune archive compatible publiée.")


def _page(url):
    return subprocess.check_output(["curl","-fsSL","--compressed","--max-time","20",url],
                                   env=amd._env()).decode(errors="replace")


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
    try:
        for rel in release_list(repo):
            tag = rel["tag"]
            if re.fullmatch(r"render-v[0-9.]+|nightly-[0-9]+", tag):
                return select(kind,[dict(tag_name=tag, prerelease=rel["prerelease"],
                                         assets=release_assets(repo,tag))])
    except (RuntimeError, ValueError, subprocess.SubprocessError):
        pass
    return select(kind,json.loads(_page(f"https://api.github.com/repos/{repo}/releases?per_page=15")))


def configure(folder):
    ini = folder / "OptiScaler.ini"
    text = ini.read_text(encoding="utf-8-sig")
    for key, value in {"Dx12Upscaler":"ffx", "UpscalerIndex":"0", "Fsr4GpuSupport":"4",
                       "Fsr4Model":"3", "FGOutput":"nofg"}.items():
        text, count = re.subn(rf"(?mi)^{key}[ \t]*=.*$", f"{key}={value}", text)
        if count != 1:
            raise ValueError(f"OptiScaler incompatible avec le profil Lite ({key}).")
    ini.write_text(text, encoding="utf-8")


def prepare_opti(archive, folder, home, cache):
    folder.mkdir()
    subprocess.run(["7z","x","-y",f"-o{folder}",str(archive),"OptiScaler.dll","OptiScaler.ini",
                    "OptiScaler/*"], env=amd._env(), check=True, stdout=subprocess.DEVNULL, timeout=180)
    support = folder / "OptiScaler"
    if not (support / "amd_fidelityfx_upscaler_dx12.dll").is_file():
        raise ValueError("Structure de l’archive OptiScaler incompatible.")
    configure(folder)
    (folder / "OptiScaler.dll").rename(folder / "dxgi.dll")
    dll = amd.AMD_DLL["name"]
    amd.fetch_amd_dll(cache / dll, home / "fgmod/fsr4-lite-412" / dll)
    shutil.copyfile(cache / dll, support / dll)


def install_mako(archive, tmp, home, version):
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
    subprocess.run(["bash",str(folder / "Install MAKO Renderer"),"--install"], env=env,
                   cwd=folder, check=True, timeout=300, capture_output=True)


def install(kind, asset, home, cache):
    cache.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=cache) as tmp:
        tmp = Path(tmp)
        archive = tmp / asset["name"]
        subprocess.run(["curl","-fsSL","--retry","2","--max-time","300","-o",str(archive),asset["url"]],
                       env=amd._env(), check=True)
        if amd.sha256_file(archive) != asset["sha"]:
            raise ValueError("Empreinte incorrecte, installation annulée.")
        if kind == "mako":
            install_mako(archive, tmp, home, asset["version"])
            return
        folder = tmp / "bundle"
        prepare_opti(archive, folder, home, cache)
        (folder / "version").write_text(asset["version"])
        old = cache / "opti"
        if old.exists():
            old.rename(tmp / "previous")
        try:
            folder.rename(old)
        except Exception:
            if (tmp / "previous").exists():
                (tmp / "previous").rename(old)
            raise
