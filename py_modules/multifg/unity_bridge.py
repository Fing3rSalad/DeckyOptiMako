"""UnityUpscalerBridge presets for supported Steam games running under Proton."""
import hashlib
import json
import re
import secrets
import time
from io import BytesIO
from pathlib import Path
import subprocess
import tempfile
from zipfile import ZipFile

from . import fsr4lite, optipatcher

PROFILES = json.loads(Path(__file__).with_suffix(".json").read_text(encoding="utf-8"))
VERSION = "0.5.2"
ARCHIVE = f"UnityUpscalerBridge-{VERSION}-fc63235.zip"
URL = f"https://github.com/cdozdil/UnityUpscalerBridge/releases/download/v{VERSION}/{ARCHIVE}"
SHA = "907200e6e9cb5430c0fee8f3e2852a0ffca3bacf6470b80c8864b9d021c20616"
ASI = "plugins/UnityUpscalerBridge.asi"
INI = "plugins/UnityUpscalerBridge.ini"
LOG = "plugins/UnityUpscalerBridge.log"
LIVE_SHA = "f54919b6205610b074771db02ddb8fe504a42ca639f8d03a439d2770a0a594d8"


def scalable(app):
    return "UrpRenderScale" in PROFILES.get(str(app), {})


def valid_scale(percent):
    if type(percent) is not int or percent not in range(50,101,5):
        raise ValueError("Échelle de rendu invalide.")
    return percent


def live_ready(patch):
    return (patch.get("unityBridge")==VERSION and patch.get("hashes",{}).get(ASI)==LIVE_SHA
            and INI in patch.get("files",()))


def change_scale(data, percent):
    valid_scale(percent)
    if len(data)>65536:
        raise ValueError("Configuration UnityUpscalerBridge incompatible.")
    token = secrets.token_hex(8)
    data = re.sub(rb"^; OptiMako [0-9a-f]{16} [0-9]+\r?\n", b"", data)
    value = f"UrpRenderScale={percent/100:.2f}".encode()
    data, count = re.subn(rb"(?mi)^UrpRenderScale=[^\r\n]*", value, data)
    if count!=1:
        raise ValueError("Configuration UnityUpscalerBridge incompatible.")
    return f"; OptiMako {token} {percent}\r\n".encode()+data, token


def confirmed(folder, token, percent):
    from . import cleanup
    expected = f"OptiMako scale {token} {percent}".encode()
    for _ in range(15):
        time.sleep(0.1)
        try:
            if cleanup.regular(folder,LOG):
                with (folder/LOG).open("rb") as stream:
                    stream.seek(max(0,stream.seek(0,2)-65536))
                    if expected in stream.read(65536):
                        return True
        except OSError:
            pass
    return False


def matches(game):
    return (not game.get("non_steam") and not game.get("native")
            and str(game.get("appid")) in PROFILES)


def configure(data, profile):
    # Only change the pinned release's defaults, never the shared download.
    for key in ("ForceTaa", "UrpRenderScale"):
        if key in profile:
            old = (key + "=auto").encode()
            if data.splitlines().count(old) != 1:
                raise ValueError("Configuration UnityUpscalerBridge incompatible.")
            data = data.replace(old, (key + "=" + profile[key]).encode())
    return data


def verified(path):
    if path.is_symlink() or not path.is_file():
        return None
    with path.open("rb") as stream:
        data = stream.read(4194305)
    return data if hashlib.sha256(data).hexdigest() == SHA else None


def stage(cache, staged, app, percent=75):
    profile = PROFILES[str(app)]
    if scalable(app):
        profile = dict(profile, UrpRenderScale=f"{valid_scale(percent)/100:.2f}")
        local = Path(__file__).resolve().parents[2]/"bridge"
        binary = (local/"UnityUpscalerBridge.asi").read_bytes()
        if hashlib.sha256(binary).hexdigest()!=LIVE_SHA:
            raise ValueError("Empreinte de UnityUpscalerBridge incorrecte.")
        with ZipFile(local/"source.zip") as src:
            template = src.read("UnityUpscalerBridge.ini")
        dest = staged/"OptiScaler"
        (dest/ASI).parent.mkdir(exist_ok=True)
        for name,content in ((ASI,binary),(INI,configure(template,profile))):
            with (dest/name).open("xb") as file:
                file.write(content)
        optipatcher.enable_asi(staged, "UnityUpscalerBridge")
        return
    archive = cache/ARCHIVE
    data = verified(archive)
    if data is None:
        with tempfile.TemporaryDirectory(dir=cache) as tmp:
            path = Path(tmp)/ARCHIVE
            try:
                subprocess.run(["curl","-q","-fsSL","--proto","=https","--max-filesize","4194304",
                                "--max-time","60","-o",str(path),URL],
                               check=True, env=fsr4lite._env(), timeout=65)
            except (OSError, subprocess.SubprocessError) as exc:
                raise ValueError("Téléchargement de UnityUpscalerBridge impossible. Vérifie la connexion.") from exc
            data = verified(path)
            if data is None:
                raise ValueError("Empreinte de UnityUpscalerBridge incorrecte.")
            path.replace(archive)
    with ZipFile(BytesIO(data)) as bundle:
        for name in (ASI, INI):
            dest = staged/"OptiScaler"/name
            dest.parent.mkdir(exist_ok=True)
            with dest.open("xb") as output:
                content = bundle.read(dest.name)
                output.write(configure(content, profile) if name == INI else content)
    optipatcher.enable_asi(staged, "UnityUpscalerBridge")
