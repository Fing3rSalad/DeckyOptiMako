import hashlib
import lzma
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import sys
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"py_modules"))


from multifg import fsr4lite


def _recipe(payload: bytes, before: bytes) -> tuple[bytes, dict]:
    """A packed stream made like AMD's installer (BCJ x86 + LZMA2) holding payload after some other bytes."""
    packed = lzma.compress(before + payload, format=lzma.FORMAT_RAW, filters=[
        {"id": lzma.FILTER_X86}, {"id": lzma.FILTER_LZMA2, "dict_size": 2 ** 20}])
    return packed, {"unpacked_offset": 0, "dict_size": 2 ** 20, "dll_offset": len(before), "dll_size": len(payload),
                    "sha256": hashlib.sha256(payload).hexdigest()}


class DecodeTests(unittest.TestCase):
    def test_keeps_only_the_checked_dll(self):
        payload = b"MZ" + bytes(range(256)) * 400
        packed, recipe = _recipe(payload, b"other file" * 1000)
        with tempfile.TemporaryDirectory() as d:
            src, dest = Path(d) / "packed", Path(d) / "amdxcffx64.dll"
            src.write_bytes(packed + b"trailing")
            fsr4lite.decode_amd_dll(src, dest, recipe)
            self.assertEqual(dest.read_bytes(), payload)

    def test_wrong_checksum_leaves_nothing(self):
        packed, recipe = _recipe(b"MZ" * 5000, b"x" * 100)
        recipe["sha256"] = "0" * 64
        with tempfile.TemporaryDirectory() as d:
            src, dest = Path(d) / "packed", Path(d) / "amdxcffx64.dll"
            src.write_bytes(packed)
            with self.assertRaises(fsr4lite.LiteError):
                fsr4lite.decode_amd_dll(src, dest, recipe)
            self.assertEqual(sorted(p.name for p in Path(d).iterdir()), ["packed"])

    def test_fsr4_injector_copy_is_reused_without_downloading(self):
        with tempfile.TemporaryDirectory() as d:
            reuse, dest = Path(d) / "theirs.dll", Path(d) / "cache" / "amdxcffx64.dll"
            reuse.write_bytes(b"amd")
            with mock.patch.object(fsr4lite, "amd_dll_valid", side_effect=lambda p: p.is_file()), \
                    mock.patch.object(fsr4lite, "_curl", side_effect=AssertionError("downloaded")):
                self.assertEqual(fsr4lite.fetch_amd_dll(dest, reuse), "local")
            self.assertEqual(dest.read_bytes(), b"amd")
