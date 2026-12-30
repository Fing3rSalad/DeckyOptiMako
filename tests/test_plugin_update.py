import hashlib
import io
import json
import sys
import tempfile
import unittest
import zipfile
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "py_modules"))
from multifg import plugin_update as update


class PluginUpdateTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.home = Path(tmp.name)
        (self.home / ".config").mkdir()
        (self.home / ".config/user-dirs.dirs").write_text('XDG_DOWNLOAD_DIR="$HOME/Téléchargements"\n', encoding="utf8")
        buf = io.BytesIO()
        with zipfile.ZipFile(buf, "w") as archive:
            for name in ("plugin.json", "main.py", "dist/index.js"):
                archive.writestr("OptiMako/" + name, "test")
            archive.writestr("OptiMako/package.json", '{"version":"0.1.100"}')
        self.content = buf.getvalue()
        tag = "optimako-v0.1.100"
        name = "OptiMako-0.1.100.zip"
        self.path = self.home / "Téléchargements" / name
        self.asset = dict(name=name, digest="sha256:" + hashlib.sha256(self.content).hexdigest(),
                          browser_download_url=f"https://github.com/{update.REPO}/releases/download/{tag}/{name}")
        self.release = dict(tag_name=tag, assets=[self.asset])
        api = patch.object(update.releases, "_page", side_effect=lambda url: json.dumps(self.release))
        api.start()
        self.addCleanup(api.stop)

    def test_confirm_then_save_and_reuse(self):
        with patch.object(update.subprocess, "run") as curl:
            result = update.run(self.home, "0.1.83")
            self.assertEqual(result["status"], "available")
            self.assertFalse(self.path.exists())
            curl.assert_not_called()
            curl.side_effect = lambda cmd, **kw: Path(cmd[-2]).write_bytes(self.content)
            saved = update.run(self.home, "0.1.83", result["token"])
            self.assertEqual(saved["status"], "saved")
            self.assertEqual(self.path.read_bytes(), self.content)
            self.assertEqual(update.run(self.home, "0.1.83"), saved)
            curl.assert_called_once()

    def test_notes_follow_the_verified_release(self):
        self.release["body"] = " ## Changes\n- **Fixed** HDR\n"
        preview = update.run(self.home, "0.1.99")
        self.assertEqual(preview["notes"], "## Changes\n- **Fixed** HDR")
        self.path.parent.mkdir()
        self.path.write_bytes(self.content)
        self.assertEqual(update.run(self.home, "0.1.99")["notes"], preview["notes"])
        self.release["body"] = None
        self.assertEqual(update.run(self.home, "0.1.99")["notes"], "")

    def test_installed_beta_can_upgrade_to_stable(self):
        self.assertEqual(update.run(self.home, "0.1.100beta1")["status"], "available")
        self.assertEqual(update.run(self.home, "1.0.0beta1")["status"], "current")

    def test_no_downgrade(self):
        for current in ("0.1.100", "0.2.0"):
            self.assertEqual(update.run(self.home, current)["status"], "current")

    def test_reject_unexpected_asset_and_changed_release(self):
        token = update.run(self.home, "0.1.83")["token"]
        self.asset["digest"] = "sha256:" + "0" * 64
        with self.assertRaises(ValueError):
            update.run(self.home, "0.1.83", token)
        self.asset["browser_download_url"] = "https://example.org/source.zip"
        with self.assertRaises(ValueError):
            update.run(self.home, "0.1.83")

    def test_no_overwrite(self):
        self.path.parent.mkdir()
        self.path.write_bytes(b"existing")
        self.release["body"] = "Fixes"
        result = update.run(self.home, "0.1.83")
        self.assertEqual(result["status"], "conflict")
        self.assertEqual(result["notes"], "Fixes")
        self.assertNotIn("token", result)
        self.assertEqual(self.path.read_bytes(), b"existing")

    def test_bad_download_never_published(self):
        token = update.run(self.home, "0.1.83")["token"]
        with patch.object(update.subprocess, "run", side_effect=lambda cmd, **kw: Path(cmd[-2]).write_bytes(b"bad")):
            with self.assertRaises(ValueError):
                update.run(self.home, "0.1.83", token)
        self.assertEqual(list(self.path.parent.iterdir()), [])

    def test_fallback_skips_prereleases(self):
        items = [dict(tag="v0.2.0", prerelease=True), dict(tag=self.release["tag_name"], prerelease=False)]
        with patch.object(update.releases, "_page", return_value=""), patch.object(update.releases, "release_list", return_value=items), patch.object(update.releases, "release_assets", return_value=[self.asset]):
            self.assertEqual(update.run(self.home, "0.1.83")["version"], "0.1.100")
