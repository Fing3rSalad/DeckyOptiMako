"""Détecter la plateforme installée sans exécuter de programme du jeu."""
from collections import deque
import os
from pathlib import Path
import re

from .steam_library import steam_root_candidates


def steam_tools(home):
    """Read per-app choices only. Entry 0 is the global fallback, not a forced tool."""
    for root in steam_root_candidates(home):
        try:
            text = (root/"config/config.vdf").read_text(encoding="utf-8", errors="replace")
        except OSError:
            continue
        block = re.search(r'"CompatToolMapping"\s*\{((?:[^{}]|\{[^{}]*\})*)\}', text, re.I)
        if block:
            result = {}
            for app, fields in re.findall(r'"(\d+)"\s*\{([^{}]*)\}', block[1]):
                name = re.search(r'"name"\s*"([^"]+)"', fields, re.I)
                if app != "0" and name:
                    result[app] = name[1].casefold()
            return result
    return {}


_SKIP = {"_commonredist","redist","_redist","directx","vcredist","prereqs","support",
         "dotnet","__installer","crashreporter","easyanticheat","optiscaler","mono","cef"}
_AUX = re.compile(r"^(?:unins\d*|uninstall.*|(?:dx)?setup|vc_redist.*|vcredist.*|"
                  r"unitycrashhandler.*|crashreport.*|crashpad_handler|unrealcefsubprocess|"
                  r"ue[45]prereq.*|easyanticheat.*|eosbootstrapper|redprelauncher|launcher|updater)$")
_WIN_LIBS = {"d3d11.dll","d3d12.dll","d3d12core.dll","dxgi.dll","vulkan-1.dll",
             "nvngx_dlss.dll","libxess.dll","ffx_fsr2_api_dx12_x64.dll","unityplayer.dll"}
_LINUX_LIBS = ("libvulkan.so","libgl.so","libglx.so","libegl.so","unityplayer.so","libsteam_api.so")
_PRIORITY = {"bin","binaries","win64","win32","linux","linux64","x64","game","x86_64"}


def _scan(root, executables=None):
    # Bound work on SD cards and skip symlinks, assets and redistributables.
    folders = deque([(Path(root),0)])
    linux = windows = win_lib = linux_lib = script = False
    budget = 6000
    probes = 48
    for _ in range(96):
        if not folders or budget <= 0:
            break
        folder,level = folders.popleft()
        try:
            with os.scandir(folder) as entries:
                for entry in entries:
                    budget -= 1
                    if budget < 0:
                        break
                    name = entry.name.casefold()
                    if entry.is_symlink() or name in _SKIP:
                        continue
                    if entry.is_dir(follow_symlinks=False):
                        if level < 5:
                            push = folders.appendleft if name in _PRIORITY else folders.append
                            push((entry.path,level+1))
                        continue
                    if not entry.is_file(follow_symlinks=False):
                        continue
                    if name in _WIN_LIBS:
                        win_lib = True
                    elif name.startswith(_LINUX_LIBS):
                        linux_lib = True
                    elif name.endswith(".exe"):
                        if not _AUX.fullmatch(name[:-4]):
                            windows = True
                            if executables is not None:
                                executables.append(Path(entry.path))
                    elif name.endswith(".appimage"):
                        linux = True
                    elif name.endswith(".sh"):
                        script = True
                    elif (probes and not linux and not _AUX.fullmatch(name)
                          and ("." not in name or name.endswith((".x86_64",".x86",".bin",".linux",".amd64")))):
                        probes -= 1
                        try:
                            with open(entry.path,"rb") as f:
                                header = f.read(4)
                            linux |= header == b"\x7fELF"
                            script |= header.startswith(b"#!")
                        except OSError:
                            pass
        except OSError:
            continue
    return linux,windows,linux_lib,win_lib,script


def is_native(root, tool="", shortcut=False, *, executables=None):
    """A missing DirectX/upscaling DLL never excludes a Windows game."""
    tool = tool.casefold()
    proton = "proton" in tool or "wine" in tool
    runtime = tool.startswith(("steamlinuxruntime","steam linux runtime","scout","soldier","sniper"))
    linux, windows, linux_lib, win_lib, script = _scan(root,executables)
    if windows:
        # Mixed installations default to Windows unless the Linux runtime is explicit.
        return linux and runtime and not proton
    if linux and not (proton and win_lib):
        return True
    if proton or win_lib:
        return False
    if runtime or (script and linux_lib):
        return True
    # Keep uncertain Steam installations visible. A Linux launcher alone does
    # not provide an installable Windows target for a non-Steam shortcut.
    return shortcut
