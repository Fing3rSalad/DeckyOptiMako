"""Extraction AMD 4.1.2 adaptée de FSR4 Injector (BSD-3-Clause)."""
import hashlib
import os
import shutil
import subprocess

from pathlib import Path

AMD_DLL = {
    "name": "amdxcffx64.dll",
    "driver": "Adrenalin 26.10.1",
    "fsr": "4.1.2",
    "url": "https://drivers.amd.com/drivers/whql-amd-software-adrenalin-edition-26.10.1-win11-c.exe",
    "referer": "https://www.amd.com/",
    "packed_offset": 857273233,  # an LZMA2 dictionary-reset chunk in the installer's 7z, absolute file offset
    "packed_size": 44843008,  # bytes from that chunk until the DLL is decoded completely
    "packed_sha256": "820aeb5ad7e077e5a380551d9e604d0cae413c08c3576fa9002dfedf33b84be7",
    "unpacked_offset": 1610612736,  # the chunk's position in the block's decoded stream (the BCJ filter needs it)
    "dict_size": 2 ** 24,
    "dll_offset": 124861144,  # where the DLL starts, counted from the chunk
    "dll_size": 85684104,
    "sha256": "c33a287f3048bf02311cae430b6a977500b94ca7b315cd7bff751e6b03e483e3",
}
EULA_URL = "https://www.amd.com/en/legal/eula/amd-software-eula.html"

USER_AGENT = "Mozilla/5.0"
CHUNK = 1 << 20


class LiteError(Exception):
    pass


def _env() -> dict:
    env = os.environ.copy()
    env["LD_LIBRARY_PATH"] = env.pop("LD_LIBRARY_PATH_ORIG", "")
    return env


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(CHUNK), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _valid(path: Path, size: int, sha256: str) -> bool:
    try:
        return path.is_file() and path.stat().st_size == size and sha256_file(path) == sha256
    except OSError:
        return False


def amd_dll_valid(path: Path) -> bool:
    return _valid(path, AMD_DLL["dll_size"], AMD_DLL["sha256"])


def _curl(url: str, dest: Path, extra: list[str], timeout: int = 1800) -> None:
    result = subprocess.run(["curl", "-fL", "--max-filesize", str(AMD_DLL["packed_size"]), "--retry", "3", "-A", USER_AGENT, *extra, "-o", str(dest), url],
                            capture_output=True, text=True, env=_env(), timeout=timeout)
    if result.returncode != 0:
        dest.unlink(missing_ok=True)
        raise LiteError(f"Download failed: {(result.stderr or '').strip()[-200:]}")


def decode_amd_dll(packed: Path, dest: Path, recipe: dict = AMD_DLL) -> None:
    """The DLL decoded out of the packed range into dest; dest only appears when its SHA-256 matches."""
    try:
        import lzma
    except ImportError as exc:
        raise LiteError("This Decky Loader's Python has no lzma module, so AMD's file can't be decoded") from exc
    decoder = lzma.LZMADecompressor(lzma.FORMAT_RAW, filters=[
        {"id": lzma.FILTER_X86, "start_offset": recipe["unpacked_offset"] % 2 ** 32},
        {"id": lzma.FILTER_LZMA2, "dict_size": recipe["dict_size"]},
    ])
    skip, size, got, digest = recipe["dll_offset"], recipe["dll_size"], 0, hashlib.sha256()
    tmp = dest.with_name(dest.name + ".part")
    try:
        with open(packed, "rb") as src, open(tmp, "wb") as out:
            while got < size:
                chunk = src.read(CHUNK)
                if not chunk:
                    raise LiteError("AMD's download ended before the file was complete")
                try:
                    data = decoder.decompress(chunk)
                except lzma.LZMAError as exc:
                    raise LiteError("AMD's installer doesn't match what was expected") from exc
                if skip:
                    cut = min(skip, len(data))
                    skip -= cut
                    data = data[cut:]
                data = data[:size - got]
                got += len(data)
                digest.update(data)
                out.write(data)
        if digest.hexdigest() != recipe["sha256"]:
            raise LiteError("AMD's file doesn't match its checksum (AMD changed the installer)")
        tmp.replace(dest)
    finally:
        tmp.unlink(missing_ok=True)


def fetch_amd_dll(dest: Path, reuse: Path | None = None) -> str:
    """AMD's FSR 4.1.2 DLL at dest: kept if already right, copied from reuse (FSR4 Injector's copy) when that one is
    right, otherwise fetched from AMD. Returns where it came from."""
    if amd_dll_valid(dest):
        return "cached"
    dest.parent.mkdir(parents=True, exist_ok=True)
    if reuse and amd_dll_valid(reuse):
        tmp = dest.with_name(dest.name + ".part")
        shutil.copyfile(reuse, tmp)
        tmp.replace(dest)
        return "local"
    first, size = AMD_DLL["packed_offset"], AMD_DLL["packed_size"]
    packed = dest.with_name(dest.name + ".packed")
    try:
        _curl(AMD_DLL["url"], packed, ["-r", f"{first}-{first + size - 1}", "-e", AMD_DLL["referer"]])
        if packed.stat().st_size != size or sha256_file(packed) != AMD_DLL["packed_sha256"]:
            raise LiteError("AMD's download doesn't match its checksum (AMD changed the installer)")
        decode_amd_dll(packed, dest)
    finally:
        packed.unlink(missing_ok=True)
    return "amd"
