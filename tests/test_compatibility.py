import sys
import tempfile
import types
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"py_modules"))
sys.modules.setdefault("decky",types.SimpleNamespace())
from multifg import compatibility as compat, shortcuts
from multifg.target import Target


class PlatformTests(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root=Path(tmp.name)

    def put(self,name,data=b""):
        path=self.root/name
        path.parent.mkdir(parents=True,exist_ok=True)
        path.write_bytes(data)
        return path

    def test_native_elf_with_windows_utilities(self):
        self.put("Game/Binaries/Linux/Example",b"\x7fELF")
        self.put("UnityCrashHandler64.exe")
        self.put("_CommonRedist/install.exe")
        self.put("setup.exe")
        self.assertTrue(compat.is_native(self.root))

    def test_native_appimage(self):
        self.put("My Game.AppImage")
        self.assertTrue(compat.is_native(self.root))

    def test_linux_script_and_graphics(self):
        self.put("run.sh")
        self.put("lib/libvulkan.so.1")
        self.assertTrue(compat.is_native(self.root))
        self.put("lib/d3d12core.dll")
        self.assertFalse(compat.is_native(self.root))

    def test_windows_without_graphics_and_uppercase(self):
        exe=self.put("Some Game/Binaries/Win64/GAME.EXE",b"MZ")
        self.assertFalse(compat.is_native(self.root))
        self.assertIn(exe,Target()._candidate_executables(self.root))
        self.put("vulkan-1.dll")
        self.assertFalse(compat.is_native(self.root))

    def test_ambiguous_platform(self):
        self.assertFalse(compat.is_native(self.root))
        self.put("game.x86_64",b"\x7fELF")
        self.put("Game.exe",b"MZ")
        self.assertFalse(compat.is_native(self.root))
        self.assertFalse(compat.is_native(self.root,"Proton-GE Latest"))
        self.assertTrue(compat.is_native(self.root,"SteamLinuxRuntime_sniper"))

    def test_steam_choices_only(self):
        self.put(".local/share/Steam/config/config.vdf",b'"CompatToolMapping" { "0" { "name" "proton" } "42" { "config" "" "name" "Proton-GE Latest" } "44" { "name" "SteamLinuxRuntime" } } "123" { "name" "other" }')
        self.assertEqual(compat.steam_tools(self.root),{"42":"proton-ge latest","44":"steamlinuxruntime"})

    def test_heroic_uses_nested_game(self):
        sc=dict(appid="3999999999",name="Demo",exe="heroic",launch="heroic://launch/game",start_dir="")
        with patch.object(shortcuts,"heroic_folder",return_value=str(self.root)):
            self.put("project/Binaries/Win64/Game.exe",b"MZ")
            self.assertFalse(shortcuts.picker_record(self.root,sc)["native"])
