import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "py_modules"))
from multifg import opti_wiki as wiki

SOURCE = """| Game | Compatibility | Inputs | OptiPatcher | Notes | Images |
| [Démo: One](Demo-One) | ➖ | DLSS | ✨ | **Linux**<br>See [notes](url) | |
| Two | ❌ | | | | |
## Upscaler mods support
| [Three](https://example.com) | ✅ | XeSS | Needs a mod | |
## Luma Unreal Engine
| Four | ✅ | DLSS | | |
## Unity Upscaler Bridge
| Two | ✅ | DLAA | Force TAA | DX11 | Test | |
"""


class WikiTests(unittest.TestCase):
    def test_tables(self):
        data = wiki.parse(SOURCE)
        first = data[wiki.key("DEMO ONE™")][0]
        self.assertEqual(first["status"], "partial")
        self.assertTrue(first["patcher"])
        self.assertEqual(first["name"], "Démo: One")
        self.assertEqual(first["notes"], "Linux\nSee notes")
        self.assertEqual(data["two"][0]["status"], "no")
        self.assertEqual(data["two"][1]["inputs"], "Force TAA")
        self.assertEqual(data["two"][1]["notes"], "Test")
        self.assertEqual(data["three"][0]["notes"], "Needs a mod")
        self.assertEqual(data["four"][0]["section"], "luma")

    def test_house_flipper_2(self):
        source = """| Game | Compatibility | Inputs | OptiPatcher | Notes | Images |
| House Flipper 2 | ✅ | DLSS | | -force-d3d12 | |
## Unity Upscaler Bridge
| House Flipper 2 | ✅ | Yes | DLSS, TAA | DX11 | Bridge notes | |
"""
        rows = wiki.parse(source)["houseflipper2"]
        self.assertEqual([(r["section"], r["inputs"], r["notes"]) for r in rows], [
            ("main", "DLSS", "-force-d3d12"), ("unity", "DLSS, TAA", "Bridge notes")])

    def test_cache(self):
        with tempfile.TemporaryDirectory() as work:
            folder = Path(work)
            fetch = Mock(side_effect=[OSError(), SOURCE + "".join(
                f"| Game {n} | ✅ | - | - | - | | |\n" for n in range(500)), SOURCE, OSError()])
            self.assertTrue(wiki.lookup(folder, "Two", fetch)["error"])
            self.assertEqual(len(wiki.lookup(folder, "Two", fetch)["rows"]), 2)
            self.assertEqual(wiki.lookup(folder, "Two Deluxe", fetch)["rows"], [])
            self.assertEqual(fetch.call_count, 2)
            os.utime(folder / "optiscaler-wiki.md", (1, 1))
            for _ in range(2):
                result = wiki.lookup(folder, "Two", fetch)
                self.assertTrue(result["stale"])
                self.assertEqual(len(result["rows"]), 2)
            fetch.assert_called_with(wiki.URL)
