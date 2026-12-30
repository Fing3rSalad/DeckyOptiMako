import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"py_modules"))
from multifg import patreon as p, elden


class Patreon(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.home = Path(tmp.name)
        self.start = self.home/p.START
        self.script = self.home/p.SCRIPT
        self.link = self.home/"Téléchargements"/p.LINK
        self.link.parent.mkdir()

    def test_shortcut_only(self):
        for _ in range(2):
            self.assertTrue(p.prepare(self.home))
        self.assertIn("URL=https://www.patreon.com/collection/170306?view=expanded",self.link.read_text())
        self.assertNotIn("Exec=",self.link.read_text())
        self.assertFalse(self.script.exists() or self.start.exists())

    def test_upgrade(self):
        self.link.write_bytes(p.OLD_LINK)
        self.start.parent.mkdir(parents=True)
        self.start.write_bytes(p.entry(self.home))
        p.retire_beta12(self.home)
        self.assertFalse(self.start.exists())
        self.assertTrue(p.prepare(self.home))
        self.assertEqual(self.link.read_bytes(),p.LINK_DATA)

    def test_conflicts(self):
        self.start.parent.mkdir(parents=True)
        self.start.write_text("custom")
        self.link.write_text("mine")
        self.assertFalse(p.prepare(self.home))
        p.reset(self.home)
        self.assertEqual(self.start.read_text(),"custom")
        self.assertEqual(self.link.read_text(),"mine")

    def test_reset_and_downloads(self):
        config = self.home/".config/user-dirs.dirs"
        config.parent.mkdir()
        config.write_text('XDG_DOWNLOAD_DIR="$HOME/My Files"')
        p.prepare(self.home)
        folder = self.home/"My Files"
        archive = folder/"ERSS-FG-v4.15.0-Releases.7z"
        archive.write_bytes(b"fixture")
        self.assertTrue((folder/p.LINK).exists())
        self.assertIn(archive.name,elden.available(self.home))
        p.reset(self.home)
        self.assertFalse(self.start.exists() or self.script.exists() or (folder/p.LINK).exists())
        self.assertTrue(archive.exists())
