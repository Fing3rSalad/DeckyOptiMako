"""Visual C++ prerequisite for ERSS-FG, run by Steam as the player."""
import hashlib
from pathlib import Path
import struct
import subprocess

APP = "1245620"
TARGET = (14, 52, 37025, 0)
SHA256 = "7aca0477c32519e54d888102ecf02495c8c05f83d61858a73bf75958ddc29835"
DLLS = ("msvcp140", "msvcp140_atomic_wait", "vcruntime140", "vcruntime140_1")
REDIST = "common/Steamworks Shared/_CommonRedist/vcredist/2022/VC_redist.x64.exe"


def version(path):
    """Read the fixed file version, independent of the PE resource language."""
    if not path.is_file() or not 64 <= path.stat().st_size <= 16 << 20:
        return ()
    data = path.read_bytes()
    pe = struct.unpack_from("<I", data, 60)[0]
    if data[:2] != b"MZ" or data[pe:pe+6] != b"PE\0\0\x64\x86":
        return ()
    # VS_FIXEDFILEINFO signature and structure version.
    pos = data.find(bytes.fromhex("bd04effe00000100"))
    if pos < 0 or pos + 16 > len(data):
        return ()
    minor, major, revision, build = struct.unpack_from("<4H", data, pos + 8)
    return major, minor, build, revision


def installer(data, env):
    roots = [data.parent.parent]
    if env.get("STEAM_COMPAT_CLIENT_INSTALL_PATH"):
        roots.append(Path(env["STEAM_COMPAT_CLIENT_INSTALL_PATH"])/"steamapps")
    roots.extend(Path(p) for p in env.get("STEAM_COMPAT_LIBRARY_PATHS", "").split(":") if p)
    for root in dict.fromkeys(roots):
        exe = root/REDIST
        if (root.is_absolute() and exe.is_file() and not exe.is_symlink()
                and exe.stat().st_size <= 64 << 20
                and hashlib.sha256(exe.read_bytes()).hexdigest() == SHA256):
            return exe
    raise ValueError("Visual C++ x64 14.52.37025 introuvable ou non vérifié dans Steamworks Shared.")


def proton_command(args):
    # Reuse Steam's selected tools without starting reaper, MAKO or the game.
    if len(args) < 2 or Path(args[-2]).name != "proton" or args[-1] not in ("run", "waitforexitandrun"):
        raise ValueError("Commande Proton inconnue.")
    command = [args[-2], "runinprefix"]
    if len(args) >= 5 and Path(args[-5]).name == "_v2-entry-point" and args[-3] == "--":
        command = [args[-5], "--verb=runinprefix", "--", *command]
    return command


def ensure(args, env):
    data = Path(env.get("STEAM_COMPAT_DATA_PATH", ""))
    prefix = data/"pfx"
    if (env.get("STEAM_COMPAT_APP_ID", env.get("SteamAppId")) != APP
            or env.get("SteamAppId", APP) != APP or not data.is_absolute()
            or data.parts[-2:] != ("compatdata", APP) or data.is_symlink()
            or prefix.is_symlink() or not (prefix/"system.reg").is_file()):
        raise ValueError("Lance d’abord Elden Ring sans mod depuis Steam pour initialiser son préfixe.")
    system = prefix/"drive_c/windows/system32"
    versions = [version(system/(dll+".dll")) for dll in DLLS]
    if min(versions) >= TARGET:
        return
    if max(versions) > TARGET:
        raise ValueError("Installation Visual C++ x64 plus récente et incomplète. Réparation requise.")
    exe = installer(data, env)
    clean = env.copy()
    for name in ("WINEDLLOVERRIDES", "PROTON_LOG", "PROTON_LOG_DIR", "WINEPREFIX"):
        clean.pop(name, None)
    clean["STEAM_COMPAT_DATA_PATH"] = str(data)
    verb = "/repair" if TARGET in versions else "/install"
    cmd = [*proton_command(args), str(exe), verb, "/quiet", "/norestart"]
    result = subprocess.run(cmd, cwd=exe.parent, env=clean)
    if result.returncode or any(version(system/(dll+".dll")) < TARGET for dll in DLLS):
        raise ValueError(f"Échec de la mise à jour Visual C++ x64 (Proton {result.returncode}).")
