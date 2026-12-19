"""FSR 4.1.2 fourni par la distribution stable officielle 0.9.5."""
import hashlib
import os
from pathlib import Path

UPSCALER = "amd_fidelityfx_upscaler_dx12.dll"
SHA412 = "aad4fccccb29084a655f9a4f9f613bd22c8c03fb4a0f8840148cc6543b4ccace"
CHUNK = 1 << 20


def verify_lite(folder):
    dll = folder / UPSCALER
    if not dll.is_file() or sha256_file(dll) != SHA412:
        raise ValueError("Bibliothèque FSR 4.1.2 Lite non reconnue. Installation précédente conservée.")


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
