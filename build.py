"""Assemble et vérifie le ZIP installable par Decky Loader."""
import ast
import json
from pathlib import Path
import re
import sys
import tempfile
from zipfile import ZipFile, ZIP_DEFLATED, ZipInfo

# Explicit lists prevent a local profile, test script or cached component from
# leaking into the distributed archive. Keep these in sync with runtime imports.
MODULES = [
    "__init__.py",
    "cleanup.py",
    "compatibility.py",
    "daily.py",
    "defaults.json",
    "defaults.py",
    "shaders.py",
    "OptiMakoCel.fx",
    "diagnostics.py",
    "elden.py",
    "patreon.py",
    "elden_launch.py",
    "er_patcher_2.py",
    "elden_vc.py",
    "external.py",
    "fsr4lite.py",
    "games.py",
    "maintenance.py",
    "opti_cache.py",
    "opti_wiki.py",
    "optipatcher.json",
    "optipatcher.py",
    "plugin_update.py",
    "reframework.py",
    "releases.py",
    "restore.py",
    "retention.py",
    "shortcuts.py",
    "steam_library.py",
    "target.py",
    "unity_bridge.py",
    "unity_bridge.json"
]
NOTICES = [
    "bridge/UnityUpscalerBridge.asi",
    "bridge/source.zip",
    "licenses/Decky-Framegen (BSD-3-Clause).txt",
    "licenses/Decky-LGPL-2.1.txt",
    "licenses/DeckyHelixSRManager (Unlicense).txt",
    "licenses/FSR4Injector (BSD-3-Clause, not bundled).txt",
    "licenses/HelixSR (Freeware, not bundled).txt",
    "licenses/er-patcher.txt",
    "licenses/Lucide.txt",
    "licenses/MAKO (GPL-3.0-or-later).md",
    "licenses/OptiPatcher.txt",
    "licenses/REFramework.txt",
    "licenses/fsr4-shader-performance-overrides (not bundled).txt",
    "licenses/mako/ASSET_PROVENANCE.md",
    "licenses/mako/LICENSE.md",
    "licenses/mako/THIRD_PARTY_NOTICES.md",
    "licenses/react-icons.txt",
    "licenses/tslib.txt"
]


def package(bundle=None):
    version = json.loads(Path("package.json").read_text(encoding="utf8"))["version"]
    if not re.fullmatch(r"[0-9]+[.][0-9]+[.][0-9]+(?:beta[1-9][0-9]*)?", version):
        raise ValueError("Version de paquet invalide.")
    out = Path("out") / f"OptiMako-{version}.zip"
    out.parent.mkdir(exist_ok=True)
    files = ["plugin.json", "package.json", "main.py", "dist/index.js",
             "LICENSE", "CREDITS.md", "README.md", "GUIDE.md", *NOTICES]
    files.extend("py_modules/multifg/" + name for name in MODULES)
    with tempfile.TemporaryDirectory(dir=out.parent) as tmp:
        staged = Path(tmp) / out.name
        with ZipFile(staged, "w") as archive:
            for name in sorted(files):
                path = Path(name)
                generated = name == "dist/index.js" and bundle is not None
                if (not generated and not path.is_file()) or any(p.is_symlink() for p in (path, *path.parents)):
                    raise ValueError(f"Fichier manquant ou lien inattendu ({name}).")
                data = bundle if generated else path.read_bytes()
                if path.suffix == ".py":
                    ast.parse(data, filename=name, feature_version=(3, 10))
                elif path.suffix == ".json":
                    json.loads(data)
                elif name == "dist/index.js" and version.encode() not in data:
                    raise ValueError("Recompile l’interface avec la version courante.")
                entry = ZipInfo("OptiMako/" + name)
                entry.create_system = 3
                entry.external_attr = 0o100644 << 16
                archive.writestr(entry, data, compress_type=ZIP_DEFLATED)
        with ZipFile(staged) as archive:
            if archive.testzip() is not None or len(set(archive.namelist())) != len(files):
                raise ValueError("Archive invalide.")
        if bundle is None:
            staged.replace(out)
        else:
            target = Path("dist/index.js")
            target.parent.mkdir(exist_ok=True)
            with tempfile.TemporaryDirectory(dir=target.parent) as work:
                new = Path(work)/"index.js"
                old = Path(work)/"previous.js"
                new.write_bytes(bundle)
                if target.exists():
                    old.write_bytes(target.read_bytes())
                new.replace(target)
                try:
                    staged.replace(out)
                except OSError:
                    if old.exists():
                        old.replace(target)
                    else:
                        target.unlink()
                    raise
    return out


if __name__ == "__main__":
    print(package(sys.stdin.buffer.read() if sys.argv[1:] == ["--stdin"] else None))
