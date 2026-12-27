import os
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch
from zipfile import ZipFile

sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import build


class PackageTests(unittest.TestCase):
    def test_bad_bundle_and_publication_failure_preserve_previous_outputs(self):
        with tempfile.TemporaryDirectory() as work:
            previous = Path.cwd()
            os.chdir(work)
            try:
                for name in ("plugin.json","main.py","LICENSE","README.md","GUIDE.md","CREDITS.md"):
                    Path(name).write_text("{}")
                Path("package.json").write_text('{"version":"1.0.1"}')
                with patch.multiple(build,MODULES=[],NOTICES=[]):
                    target = Path("dist/index.js")
                    archive = build.package(b"old 1.0.1")
                    original = archive.read_bytes()
                    with self.assertRaises(ValueError):
                        build.package(b"wrong version")
                    replace = Path.replace
                    def fail_publish(source,destination):
                        if destination == archive:
                            raise OSError("publication interrupted")
                        return replace(source,destination)
                    with patch.object(Path,"replace",fail_publish),self.assertRaises(OSError):
                        build.package(b"new 1.0.1")
                    self.assertEqual(archive.read_bytes(),original)
                    self.assertEqual(target.read_bytes(),b"old 1.0.1")
                    build.package(b"new 1.0.1")
                    with ZipFile(archive) as result:
                        self.assertEqual(result.read("OptiMako/dist/index.js"),target.read_bytes())
            finally:
                os.chdir(previous)
