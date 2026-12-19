import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"py_modules"))
from multifg import fsr4lite, releases


class StableTests(unittest.TestCase):
    def test_refuses_unverified_library(self):
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp)
            (path / fsr4lite.UPSCALER).write_bytes(b"unknown")
            with self.assertRaises(ValueError):
                fsr4lite.verify_lite(path)

    def test_rejects_preview_channels(self):
        for tag,flag in [("nightly",False),("nightly-20261219",False),("v0.9.5",True),
                         ("v0.9.5-rc1",False),("v0.9.5-beta",False)]:
            with self.subTest(tag=tag),self.assertRaises(ValueError):
                releases.select("opti",[dict(tag_name=tag,prerelease=flag)])

    def test_rejects_preview_files(self):
        for name in ("Optiscaler_0.9.5-pre1.7z","OptiScaler_nightly.7z"):
            with self.assertRaises(ValueError):
                releases.select("opti",[dict(tag_name="v0.9.5",assets=[dict(name=name)])])
