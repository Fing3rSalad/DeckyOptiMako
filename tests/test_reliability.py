"""Regression tests for interrupted changes and restoration of launch options."""
import asyncio
import sys
import tempfile
import types
import unittest
from pathlib import Path
from unittest.mock import patch

ROOT=Path(__file__).resolve().parents[1]
sys.path[:0]=[str(ROOT),str(ROOT/"py_modules")]
decky=sys.modules.setdefault("decky",types.SimpleNamespace())
with patch.multiple(decky,create=True,DECKY_USER_HOME=".",DECKY_PLUGIN_RUNTIME_DIR=".",
                    DECKY_PLUGIN_SETTINGS_DIR="."):
    import main
from multifg import games,shortcuts,steam_library
from main import records


class Reliability(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        home=self.home=Path(tmp.name)
        self.folder=home/"Game"
        self.folder.mkdir()
        (self.folder/"Game.exe").touch()
        self.game=dict(appid="45",name="Game",install_path=str(self.folder),install_found=True)
        self.bundle=home/"opti"
        (self.bundle/"OptiScaler").mkdir(parents=True)
        self.dll=self.bundle/"OptiScaler"/games.amd.UPSCALER
        self.dll.write_bytes(b"lite")
        (self.bundle/"dxgi.dll").write_bytes(b"proxy")
        (self.bundle/"version").write_text("0.9.5")
        (self.bundle/"OptiScaler.ini").write_text("Dx11Upscaler=auto")
        self.runner=home/".local/bin/mako-launch"
        self.runner.parent.mkdir(parents=True)
        self.runner.touch()
        self.conf=home/".config/mako-render"
        self.conf.mkdir(parents=True)
        self.file=home/"settings/game-45.json"
        for mock in (patch.multiple(main,HOME=home,CACHE=home,SETTINGS=self.file.parent),
                     patch.object(main,"records",return_value={"45":self.game}),
                     patch.object(games.amd,"SHA412",games.amd.sha256_file(self.dll)),
                     patch.object(games.Target,"_best_running_executable",return_value=None)):
            mock.start()
            self.addCleanup(mock.stop)

    def apply(self,line="",opti=True,mako=False,hook="dxgi.dll"):
        return main.apply("45",line,opti,mako,2,"balanced",hook=hook)["launch"]

    def fail_manifest(self):
        real=games.atomic_write
        def write(path,data):
            if path==self.file:
                raise OSError("disk full")
            real(path,data)
        return patch.object(games,"atomic_write",side_effect=write)

    def test_rollback_new_install_and_mako(self):
        conf=self.conf/"conf.toml"
        conf.write_bytes(b"prior")
        def update(*args,**kwargs):
            conf.write_bytes(b"new")
        with patch.object(games,"profile",side_effect=update),self.fail_manifest(),self.assertRaises(OSError):
            self.apply(mako=True)
        self.assertEqual(conf.read_bytes(),b"prior")
        self.assertFalse((self.conf/"optimako-45.conf").exists())
        self.assertFalse(self.file.exists())
        self.assertEqual(list(self.folder.iterdir()),[self.folder/"Game.exe"])

    def test_rollback_remove_or_rename(self):
        line=self.apply()
        before=self.file.read_bytes()
        for enabled in (True,False):
            with self.fail_manifest(),self.assertRaises(OSError):
                self.apply(line,opti=enabled,hook="winmm.dll")
            self.assertEqual(self.file.read_bytes(),before)
            self.assertEqual((self.folder/"dxgi.dll").read_bytes(),b"proxy")
            self.assertFalse((self.folder/"winmm.dll").exists())
            self.assertTrue((self.folder/"OptiScaler"/self.dll.name).exists())

    def test_changed_dll_survives_removal(self):
        line=self.apply()
        dll=self.folder/"OptiScaler"/self.dll.name
        dll.write_bytes(b"user")
        with self.assertRaises(ValueError):
            self.apply(line,False)
        self.assertEqual(dll.read_bytes(),b"user")

    def test_corrupt_cached_lite(self):
        self.dll.write_bytes(b"changed")
        with self.assertRaises(ValueError):
            self.apply()
        self.assertFalse(self.file.exists())

    def test_game_starts_during_staging(self):
        with patch.object(games.Target,"_is_game_running",side_effect=[False,True]),self.assertRaises(ValueError):
            self.apply()
        self.assertFalse((self.folder/"dxgi.dll").exists())

    def test_pending_retry_and_confirm(self):
        original='  env FLAG=1 %command% "a b"  '
        line=self.apply(original)
        self.assertEqual(self.apply(original),line)
        plugin=main.Plugin()
        self.assertFalse(asyncio.run(plugin.confirm_launch("45","other")))
        self.assertTrue(asyncio.run(plugin.game("45"))["unconfirmed"])
        self.assertTrue(asyncio.run(plugin.confirm_launch("45",line)))
        self.assertFalse(asyncio.run(plugin.game("45"))["unconfirmed"])
        self.assertEqual(self.apply(line,False),original)
        self.assertEqual(self.apply(line,False),original)

    def test_keep_manual_changes(self):
        with patch.object(games,"profile",side_effect=lambda *a,**kw:(self.conf/"conf.toml").touch()):
            line=self.apply("env FLAG=1 %command% --a",mako=True)
        self.assertEqual(self.apply(line+" --b",False),"env FLAG=1 %command% --a --b")

    def test_preserve_foreign_mako(self):
        line="MAKO_PROFILE=legion-555 /custom/mako-launch %command% --arg"
        self.assertEqual(self.apply(line,False),line)
        with self.assertRaises(ValueError):
            self.apply(line,False,True)

    def test_steam_update_in_progress(self):
        self.game["settled"]=False
        with self.assertRaises(ValueError):
            self.apply()

    def test_manifest_validation(self):
        steam=self.home/".local/share/Steam/steamapps"
        (steam/"common").mkdir(parents=True)
        f=steam/"appmanifest_45.acf"
        for app,folder in (("45",".."),("46","Game"),("45","../Game")):
            f.write_text(f'"appid" "{app}"\n"name" "Game"\n"installdir" "{folder}"')
            self.assertFalse(steam_library.installed_games(self.home,"45",[]))

    def test_deep_vdf(self):
        with self.assertRaises(ValueError):
            shortcuts.read_binary_vdf(b"\0a\0"*50)

    def test_concurrent_mako_edit_is_preserved(self):
        conf=self.conf/"conf.toml"
        conf.write_bytes(b"prior")
        def concurrent(*args,**kwargs):
            conf.write_bytes(b"external")
            raise ValueError("profile changed")
        with patch.object(games,"profile",side_effect=concurrent),self.assertRaises(ValueError):
            self.apply(mako=True)
        self.assertEqual(conf.read_bytes(),b"external")
        self.assertFalse((self.folder/"dxgi.dll").exists())

    def test_profile_preserves_following_tables(self):
        (self.runner.parent/"mako-cli").touch()
        conf=self.conf/"conf.toml"
        conf.write_text('[[profile]]\nname = "optimako-45"\nmultiplier = 3\n[other]\nkey = true\n')
        with patch.object(games.subprocess,"run") as run:
            run.return_value.returncode=0
            games.profile(self.home,"45",2,"balanced")
        self.assertIn("[other]\nkey = true",conf.read_text())
        self.assertEqual(conf.read_text().count("optimako-45"),1)

    def test_picker_does_not_probe_every_game(self):
        with patch.object(main.steam_library,"installed_games",return_value=[self.game]), \
                patch.object(shortcuts,"all_shortcuts",return_value=[]), \
                patch.object(main.compatibility,"is_native",return_value=False) as probe:
            self.assertEqual(list(records()),["45"])
            probe.assert_not_called()
            self.assertFalse(records("45")["45"]["native"])
            probe.assert_called_once()
