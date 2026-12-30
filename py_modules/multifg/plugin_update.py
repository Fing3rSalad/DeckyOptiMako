"""Manual OptiMako updates. Only save the release ZIP, never install it."""
import json
import os
import re
import subprocess
import tempfile
import zipfile
from pathlib import Path

from . import releases, fsr4lite as amd

REPO = "Fing3rSalad/DeckyOptiMako"
TAG = re.compile(r"(?:optimako-v|v)?([0-9]+\.[0-9]+\.[0-9]+)")
LIMIT = 32 * 1024 * 1024


def downloads(home):
    config = home / ".config/user-dirs.dirs"
    if config.is_file():
        for line in config.read_text(encoding="utf-8").splitlines():
            match = re.fullmatch(r'\s*XDG_DOWNLOAD_DIR="([^"]+)"\s*', line)
            if match:
                value = match[1]
                folder = home / value[6:] if value.startswith("$HOME/") else Path(value)
                if folder.is_absolute():
                    return folder
    for name in ("Téléchargements", "Downloads"):
        if (home / name).is_dir():
            return home / name
    return home / "Downloads"


def latest():
    try:
        release = json.loads(releases._page(f"https://api.github.com/repos/{REPO}/releases/latest"))
    except (subprocess.CalledProcessError, ValueError):
        # The unauthenticated API quota is shared with the component checks.
        for item in releases.release_list(REPO):
            tag = item["tag"]
            if not item["prerelease"] and TAG.fullmatch(tag):
                return tag, releases.release_assets(REPO, tag), ""
        raise ValueError("Aucune version stable publiée.")
    if release.get("prerelease") or release.get("draft"):
        raise ValueError("Aucune version stable publiée.")
    body = release.get("body")
    notes = body.strip()[:65536] if isinstance(body, str) else ""
    return release.get("tag_name", ""), release.get("assets", []), notes


def verify(path, version, digest):
    if path.is_symlink() or not path.is_file() or path.stat().st_size > LIMIT or amd.sha256_file(path) != digest:
        raise ValueError("Le ZIP ne correspond pas à l’empreinte GitHub.")
    try:
        with zipfile.ZipFile(path) as archive:
            required = {"OptiMako/main.py", "OptiMako/plugin.json", "OptiMako/dist/index.js"}
            package = archive.getinfo("OptiMako/package.json")
            if (not required.issubset(archive.namelist()) or package.file_size > 65536
                    or json.loads(archive.read(package)).get("version") != version):
                raise ValueError
    except (ValueError, KeyError, zipfile.BadZipFile, AttributeError) as exc:
        raise ValueError("Archive Decky incompatible.") from exc


def run(home, current, confirmed=""):
    tag, assets, notes = latest()
    match = TAG.fullmatch(tag)
    installed = re.fullmatch(TAG.pattern + r"(beta[1-9][0-9]*)?", current)
    if not match or not installed:
        raise ValueError("Numéro de version OptiMako invalide.")
    version = match[1]
    if (tuple(map(int, version.split("."))) < tuple(map(int, installed[1].split(".")))
            or (version == installed[1] and not installed[2])):
        return {"status": "current", "version": version}
    name = f"OptiMako-{version}.zip"
    url = f"https://github.com/{REPO}/releases/download/{tag}/{name}"
    asset = next((a for a in assets if a.get("name") == name and a.get("browser_download_url") == url), {})
    digest = asset.get("digest") or ""
    if not re.fullmatch(r"sha256:[0-9a-f]{64}", digest):
        raise ValueError("ZIP installable ou empreinte SHA-256 absent de la publication GitHub.")
    dest = downloads(home) / name
    result = dict(version=version, path=str(dest), notes=notes)
    if dest.exists() or dest.is_symlink():
        try:
            verify(dest, version, digest[7:])
        except ValueError:
            return dict(result, status="conflict")
        return dict(result, status="saved")
    if not confirmed:
        return dict(result, status="available", token=version + digest)
    if confirmed != version + digest:
        raise ValueError("La publication a changé. Relance la vérification.")
    dest.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=dest.parent) as tmp:
        staged = Path(tmp) / name
        subprocess.run(["curl", "-q", "-fsSL", "--proto", "=https", "--max-time", "120",
                        "--max-filesize", str(LIMIT), "-o", str(staged), url], check=True, env=amd._env())
        verify(staged, version, digest[7:])
        # Windows rename fails if the destination exists. POSIX rename replaces it.
        if os.name == "nt":
            staged.rename(dest)
        else:
            os.link(staged, dest)
    return dict(result, status="saved")
