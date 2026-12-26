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

    def setup_patcher(self):
        from multifg import optipatcher as op
        exe=self.folder/"ES2-Win64-Shipping.exe"
        exe.touch()
        self.game["patcher"]=str(exe)
        (self.bundle/"OptiScaler.ini").write_text("[Plugins]\nLoadAsiPlugins=auto\n")
        cache=self.home/"patcher"
        cache.mkdir()
        file=cache/op.FILE
        file.write_bytes(b"fixture")
        (cache/"version").write_text("2026-12-14 18:15:56\n"+games.amd.sha256_file(file))
        return self.folder/"OptiScaler"/op.REL

    def test_channel_roundtrip_preserves_patcher_and_preferences(self):
        patcher = self.setup_patcher()
        support = self.bundle/"OptiScaler"
        cfg = self.bundle/"OptiScaler.ini"
        live = self.folder/"OptiScaler.ini"
        fake = support/"fakenvapi.ini"
        stable = cfg.read_text()+"[FSR]\nFsr4Update=true\nExtra=auto\n[Menu]\nShortcutKey=45\n"
        nightly = cfg.read_text()+"[FSR]\nFsr4GpuSupport=4\nFsr4Model=3\nExtra=auto\n[Menu]\nShortcutKey=45\n"
        import shutil
        cfg.write_text(stable)
        fake.write_text("Test=auto\n")
        other = self.home/"nightly"
        shutil.copytree(self.bundle,other)
        (other/"OptiScaler.ini").write_text(nightly)
        (other/"version").write_text("nightly-20261221-08d1e649")
        (other/"OptiScaler/fakenvapi.ini").unlink()
        (other/"OptiScaler/loader.dll").write_bytes(b"loader")
        def select(channel):
            return main.apply("45",line,True,False,2,"balanced",channel=channel)["launch"]
        line=self.apply("--launcher-skip")
        live.write_text(live.read_text().replace("Extra=auto","Extra=stable").replace("Key=45","Key=50"))
        aux=self.folder/"OptiScaler/fakenvapi.ini"
        aux.write_text("Test=yes\n")
        log=self.folder/"fakenvapi.log"
        log.write_text("FakeNVAPI log")
        with self.assertRaises(ValueError):
            select("nightly")
        with patch.dict(games.DRIVERS,{},clear=True):
            with self.fail_manifest(),self.assertRaises(OSError):
                select("nightly")
            self.assertTrue(aux.exists() and log.exists() and patcher.exists())
            self.assertEqual(select("nightly"),line)
            self.assertFalse(aux.exists() or log.exists())
            self.assertTrue(patcher.exists())
            self.assertIn("Extra=auto",live.read_text())
            self.assertIn("ShortcutKey=50",live.read_text())
            self.assertNotIn("Fsr4Update",live.read_text())
            live.write_text(live.read_text().replace("Extra=auto","Extra=night").replace("Fsr4Model=3","Fsr4Model=7"))
            select("stable")
            self.assertEqual(aux.read_text(),"Test=yes\n")
            self.assertIn("Extra=stable",live.read_text())
            self.assertNotIn("Fsr4Model",live.read_text())
            self.assertFalse((self.folder/"OptiScaler/loader.dll").exists())
            select("nightly")
            self.assertIn("Extra=night",live.read_text())
            self.assertIn("Fsr4Model=3",live.read_text())
            self.assertEqual(self.apply(line,False),"--launcher-skip")
            self.assertFalse((self.folder/"OptiScaler").exists())
            self.assertEqual(main.state("45")[1]["channel"],"nightly")
            self.assertEqual(cfg.read_text(),stable)
            self.assertEqual((other/"OptiScaler.ini").read_text(),nightly)
            self.apply("--launcher-skip")
            self.assertIn("Fsr4Model=3",live.read_text())

    def test_failed_switch_keeps_current_bundle_and_rollback(self):
        def install(kind,asset,home,cache):
            (self.bundle/"version").write_text(asset["version"])
        def fail(*args):
            raise OSError("offline")
        m=main.maintenance
        m.install("opti",dict(version="0.9.6"),self.home,self.home,"0.9.5",install)
        asset=dict(version="0.9.7")
        with self.assertRaises(OSError):
            m.install("opti",asset,self.home,self.home,"0.9.6",fail)
        self.assertEqual((self.bundle/"version").read_text(),"0.9.6")
        self.assertEqual(m.previous(self.home,"opti"),"0.9.5")
        with self.assertRaises(ValueError):
            m.install("opti",dict(version="nightly-20261221-08d1e649"),self.home,self.home,"0.9.6",install)

    def test_migrate_legacy_nightly(self):
        import json
        old="nightly-20261220-08d1e649"
        current="nightly-20261221-08d1e649"
        (self.bundle/"version").write_text(old)
        def installer(kind,asset,home,cache):
            (self.bundle/"version").write_text(asset["version"])
        m=main.maintenance
        m.split_channels(self.home)
        self.assertEqual(main.versions()["opti"],"")
        self.assertEqual(main.versions()["nightly"],old)
        self.bundle=self.home/"nightly"
        m.install("nightly",dict(version=current),self.home,self.home,old,installer)
        self.bundle.rename(self.home/"opti")
        (self.home/"previous-nightly").rename(self.home/"previous-opti")
        m.split_channels(self.home)
        m.split_channels(self.home)
        self.assertEqual(m.previous(self.home,"nightly"),old)
        self.assertEqual(m.previous(self.home,"opti"),"")
        self.assertEqual(main.releases.profile_channel({"opti":{"version":current}}),"nightly")
        self.assertEqual(main.releases.profile_channel({}),"stable")
        m.rollback("nightly",self.home,self.home,old)
        self.assertEqual(main.versions()["nightly"],old)
        path=self.home/"daily.json"
        path.write_text(json.dumps(dict(checked="2026-12-21",latest=dict(opti=current),notified=dict(opti=old))))
        check=main.daily.Daily(path)
        self.assertEqual(check.latest,{"nightly":current})
        self.assertEqual(check.notified,{"nightly":old})

    def test_nightly_source_and_daily(self):
        from multifg import releases,daily
        version="nightly-20261221-08d1e649"
        tag=version[:16]
        name="OptiScaler_v10.0.0-pre1_20261221_08d1e649.7z"
        url=f"https://github.com/{releases.NIGHTLY_REPO}/releases/download/{tag}/{name}"
        asset=dict(name=name,digest="sha256:"+"a"*64,browser_download_url=url)
        rel=dict(tag_name=tag,prerelease=True,assets=[asset])
        self.assertEqual(releases.select("nightly",[rel])["version"],version)
        asset["browser_download_url"]="https://example.com/"+name
        with self.assertRaises(ValueError):
            releases.select("nightly",[rel])
        self.assertEqual(daily.action("0.9.5",version,False),"unknown")
        last="nightly-20261220-08d1e649"
        check=daily.Daily(self.home/"daily.json")
        async def run():
            check.ensure(include_nightly=True)
            await check.task
        with patch.object(releases,"latest",side_effect=lambda key:dict(version=version if key=="nightly" else "1.0.0")) as latest:
            asyncio.run(run())
            latest.assert_any_call("nightly")
            self.assertEqual(check.claim({"nightly":last}),{"nightly":version})
            self.assertFalse(daily.Daily(check.path).claim({"nightly":last}))
            asyncio.run(run())
            self.assertEqual(latest.call_count,3)

    def test_nightly_config_and_bad_driver(self):
        from multifg import releases
        cfg=self.bundle/"OptiScaler.ini"
        cfg.write_text("[FrameGen]\nEnabled=auto\n[DLSS]\nEnabled=auto\n"+
                       "".join(k+"=auto\n" for k in releases.NIGHTLY_REQUIRED))
        releases.configure(self.bundle,True)
        self.assertIn("[FrameGen]\nEnabled=false\n[DLSS]\nEnabled=auto",cfg.read_text())
        self.assertIn("Dx11Upscaler=ffx_12",cfg.read_text())
        def invalid(args,**kw):
            Path(args[args.index("-o")+1]).write_bytes(b"bad")
        with patch.object(releases.subprocess,"run",side_effect=invalid), self.assertRaises(ValueError):
            releases.ensure_drivers(self.bundle,self.folder)

    def uninstalled(self):
        apps=self.home/".local/share/Steam/steamapps"
        root=apps/"common/Game"
        self.folder=root/"ES2/Binaries/Win64"
        self.folder.mkdir(parents=True)
        self.game["install_path"]=str(root)
        dest=self.setup_patcher()
        line=self.apply("--launcher-skip")
        (self.folder/"ES2-Win64-Shipping.exe").unlink()
        main.records.return_value={}
        return apps,dest,line

    def test_uninstalled_cleanup_and_steam_confirmation(self):
        apps,dest,line=self.uninstalled()
        plugin=main.Plugin()
        self.assertTrue(asyncio.run(plugin.library("45"))[0]["removalOnly"])
        orphan=lambda:asyncio.run(plugin.orphan_profiles())[0]
        self.assertTrue(orphan()["removalOnly"])
        self.assertTrue(asyncio.run(plugin.forget_profile("45",orphan()["token"])))
        mod=self.folder/"personal.lua"
        mod.write_bytes(b"mine")
        with self.fail_manifest(),self.assertRaises(OSError):
            self.apply(line,False)
        self.assertTrue(dest.exists())
        self.assertEqual(self.apply(line,False),"--launcher-skip")
        self.assertEqual(mod.read_bytes(),b"mine")
        self.assertFalse(dest.exists() or (self.folder/"dxgi.dll").exists())
        self.assertTrue(orphan()["removalOnly"])
        self.assertTrue(asyncio.run(plugin.confirm_launch("45","--launcher-skip")))
        self.assertFalse(orphan()["removalOnly"])

    def test_uninstalled_reset_when_game_files_already_removed(self):
        apps,dest,line=self.uninstalled()
        self.folder.rename(self.home/"removed")
        result=main.apply("45",line+" -custom",True,True,2,"balanced",reset=True)
        self.assertEqual(result["launch"],"%command% --launcher-skip -custom")
        self.assertFalse(self.folder.exists())

    def test_uninstalled_requires_mounted_library_and_no_install(self):
        apps,dest,line=self.uninstalled()
        before=self.file.read_bytes()
        with self.assertRaises(ValueError):
            self.apply(line)
        with patch.object(steam_library,"library_paths",return_value=[]),self.assertRaises(ValueError):
            self.apply(line,False)
        exe=self.folder/"new.EXE"
        exe.touch()
        with self.assertRaises(ValueError):
            self.apply(line,False)
        exe.unlink()
        (apps/"appmanifest_45.acf").touch()
        with self.assertRaises(ValueError):
            self.apply(line,False)
        self.assertTrue(dest.exists())
        self.assertEqual(before,self.file.read_bytes())

    def test_patcher_update_and_removal(self):
        dest=self.setup_patcher()
        line=self.apply("-custom")
        self.assertEqual(dest.read_bytes(),b"fixture")
        self.assertIn("LoadAsiPlugins=true",(self.folder/"OptiScaler.ini").read_text())
        self.assertEqual(asyncio.run(main.Plugin().game("45"))["patcherVersion"],"2026-12-14 18:15:56")
        src=self.home/"patcher"/dest.name
        src.write_bytes(b"updated")
        (src.parent/"version").write_text("2026-12-15 18:15:56\n"+games.amd.sha256_file(src))
        with self.fail_manifest(),self.assertRaises(OSError):
            self.apply(line)
        self.assertEqual(dest.read_bytes(),b"fixture")
        self.apply(line)
        self.assertEqual(dest.read_bytes(),b"updated")
        ini=self.folder/"OptiScaler.ini"
        ini.write_text("[Plugins]\nLoadAsiPlugins=false\n")
        self.assertTrue(asyncio.run(main.Plugin().game("45"))["repair"])
        self.apply(line)
        self.assertIn("LoadAsiPlugins=true",ini.read_text())
        personal=dest.with_name("personal.asi")
        personal.write_bytes(b"keep")
        self.assertEqual(self.apply(line,opti=False),"-custom")
        self.assertFalse(dest.exists())
        self.assertEqual(personal.read_bytes(),b"keep")

    def test_patcher_never_removes_replaced_file(self):
        dest=self.setup_patcher()
        line=self.apply()
        dest.write_bytes(b"personal")
        with self.assertRaises(ValueError):
            self.apply(line,opti=False)
        self.assertEqual(dest.read_bytes(),b"personal")
        dest.unlink()
        self.assertTrue(asyncio.run(main.Plugin().game("45"))["repair"])
        self.apply(line)
        self.assertEqual(dest.read_bytes(),b"fixture")
        self.apply(line,opti=False)
        self.assertFalse(dest.parent.exists())

    def test_patcher_checksum_failure_preserves_game(self):
        dest=self.setup_patcher()
        (self.home/"patcher"/dest.name).write_bytes(b"damaged")
        with self.assertRaises(ValueError):
            self.apply()
        self.assertFalse(dest.exists())
        self.assertFalse(self.file.exists())

    def test_broken_profile_kept_and_reported(self):
        self.file.parent.mkdir(exist_ok=True)
        for content in ("{", "[]", "{}", '{"written":"x","original":42}'):
            self.file.write_text(content)
            self.assertIn("error",asyncio.run(main.Plugin().game("45")))
            with self.assertRaises(ValueError):
                self.apply()
            self.assertEqual(self.file.read_text(),content)
            self.assertFalse((self.folder/"dxgi.dll").exists())

    def test_invalid_support_paths_are_rejected(self):
        for name in ("", ".", "../other", "/other", "D:/other", "D:other", r"sub\..\other", None):
            self.assertFalse(main.valid_relative_name(name))
        self.assertTrue(main.valid_relative_name(r"plugins\OptiPatcher.asi"))

    def test_malformed_request_does_not_deploy(self):
        for opti,factor,mode in [("false",2,"balanced"),(True,True,"balanced"),(True,2,"bad")]:
            with self.assertRaises(ValueError):
                main.apply("45","",opti,False,factor,mode)
            self.assertFalse(self.file.exists())
            self.assertFalse((self.folder/"dxgi.dll").exists())

    def test_external_profile_update_before_commit(self):
        self.file.parent.mkdir(exist_ok=True)
        def change(*args):
            if running.call_count==2:
                self.file.write_text('{"written":"external","original":"original"}')
            return False
        with patch.object(games.Target,"_is_game_running",side_effect=change) as running:
            with self.assertRaisesRegex(ValueError,"profil a changé"):
                self.apply()
        self.assertIn("external",self.file.read_text())
        self.assertFalse((self.folder/"dxgi.dll").exists())

    def test_case_variant_arrives_during_first_install(self):
        personal=self.folder/"DXGI.dll"
        def change(*args):
            if running.call_count==2:
                personal.write_bytes(b"mod")
            return False
        with patch.object(games.Target,"_is_game_running",side_effect=change) as running:
            with self.assertRaises(ValueError):
                self.apply()
        self.assertEqual(personal.read_bytes(),b"mod")
        self.assertFalse(self.file.exists())

    def test_auxiliary_executables_not_selected(self):
        (self.folder/"Game.exe").unlink()
        for name in ("CrashReportClient.exe","launcher.exe","UE4PrereqSetup_x64.exe","unins000.exe"):
            (self.folder/name).touch()
        with self.assertRaisesRegex(ValueError,"Exécutable"):
            self.apply()
        real=self.folder/"Beach.exe"
        real.touch()
        self.assertEqual(games.Target()._guess_patch_target(self.game)[1],real)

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

    def test_proton_to_native_can_remove_but_not_install(self):
        line=self.apply("-custom")
        self.game["native"]=True
        with self.assertRaises(ValueError):
            self.apply(line)
        self.assertEqual(self.apply(line,False),"-custom")
        self.assertFalse((self.folder/"dxgi.dll").exists())

    def test_proton_to_native_does_not_clean_a_moved_game(self):
        line=self.apply()
        self.game.update(native=True,install_path=str(self.home/"Other"))
        with self.assertRaises(ValueError):
            self.apply(line,False)
        self.assertTrue((self.folder/"dxgi.dll").exists())

    def test_missing_mako_launcher_or_config_and_recovery(self):
        with patch.object(games,"profile",side_effect=lambda *a,**kw:(self.conf/"conf.toml").touch()):
            line=self.apply("--skip",False,True)
            status=lambda:asyncio.run(main.Plugin().game("45"))
            self.assertFalse(status()["repair"])
            (self.conf/"optimako-45.conf").unlink()
            self.assertTrue(status()["repair"])
            self.assertEqual(self.apply(line,False,True),line)
            self.assertFalse(status()["repair"])
            self.runner.unlink()
            self.assertIn("MAKO",status()["note"])
            self.assertEqual(self.apply(line,False,False),"--skip")

    def test_manual_prefix_and_suffix_around_both_components(self):
        with patch.object(games,"profile",side_effect=lambda *a,**kw:(self.conf/"conf.toml").touch()):
            line=self.apply("--skip",mako=True)
        self.assertEqual(self.apply("MANGOHUD=1 "+line+" --v",False),"MANGOHUD=1 %command% --skip --v")

    def test_user_replaced_launch_options_survive_removal(self):
        self.apply()
        custom="WINEDLLOVERRIDES=example=n %command% --custom"
        self.assertEqual(self.apply(custom,False),custom)

    def test_ambiguous_launch_edit_preserves_profile(self):
        line=self.apply()
        before=self.file.read_bytes()
        with self.assertRaises(ValueError):
            self.apply(line.replace(" SteamDeck=0"," X=1 SteamDeck=0"),False)
        self.assertEqual(self.file.read_bytes(),before)
        self.assertTrue((self.folder/"dxgi.dll").exists())

    def test_flatpak_shortcuts(self):
        for line in ('run com.example.Game --fullscreen',
                     'env A=1 %command% run --command heroic com.heroicgameslauncher.hgl heroic://launch/foo',
                     '"run" "--branch=stable" "com.modrinth.ModrinthApp" --foo',
                     '%command% --user run app/org.example.Game/x86_64/stable'):
            with self.subTest(line=line):
                prepared,wrapper=games.flatpak_options(line,main.HOME,"/usr/bin/flatpak")
                self.assertFalse(wrapper)
                self.assertIn("--filesystem=~/.local/lib32/libmako-render.so:ro",prepared)
                self.assertEqual(prepared.replace(" "+games.flatpak_flags(main.HOME),""),line)
                self.assertEqual(games.flatpak_options(prepared,main.HOME,"flatpak")[0],prepared)
                self.assertEqual(games.flatpak_options(line,main.HOME,"/usr/bin/game")[0],line)
        for line in ("install org.example.Game","run","run 'org.example.Game"):
            self.assertEqual(games.flatpak_options(line,main.HOME,"flatpak")[0],line)

    def test_flatpak_export_launch_and_removal(self):
        exe=main.HOME/".local/share/flatpak/exports/bin/org.example.Game"
        exe.parent.mkdir(parents=True)
        exe.write_text('#!/bin/sh\nexec /usr/bin/flatpak run --branch=stable --arch=x86_64 org.example.Game "$@"\n')
        self.game.update(native=True,_shortcut_exe=str(exe))
        base='--launch "Game 2"'
        with patch.object(games,"profile",side_effect=lambda *a,**kw:(self.conf/"conf.toml").touch()):
            line=main.apply("45",base,False,True,2,"balanced")["launch"]
        self.assertIn('org.example.Game "$@"',line)
        self.assertTrue(line.endswith("%command% "+base))
        old=main.state("45")[1]
        self.assertEqual(games.original_options("45",line,old,main.HOME),base)
        self.assertEqual(games.original_options("45",line+" --extra",old,main.HOME),"%command% "+base+" --extra")
        exe.write_text("#!/bin/sh\nexec other-app")
        self.assertFalse(games.flatpak_export(str(exe),main.HOME))

    def test_prism_flatpak_launch_and_removal(self):
        self.game.update(native=True,_shortcut_exe="/usr/bin/flatpak")
        base='"run" "--branch=stable" "--command=prismlauncher" "--file-forwarding" "org.prismlauncher.PrismLauncher" "@@u" "@@" "--launch" "jp"'
        self.assertFalse(games.flatpak_run(base.replace("org.prismlauncher.PrismLauncher","other.app")))
        self.assertTrue(games.flatpak_run("%command% "+base))
        with patch.object(games,"profile",side_effect=lambda *a,**kw:(self.conf/"conf.toml").touch()):
            with patch.object(games,"flatpak_options",return_value=(base,"")):
                previous=main.apply("45",base,False,True,2,"balanced")["launch"]
        plugin=main.Plugin()
        self.assertTrue(asyncio.run(plugin.confirm_launch("45",previous)))
        self.assertTrue(asyncio.run(plugin.game("45",False,previous))["repair"])
        self.runner.write_text("enable_zink)")
        with patch.object(games,"profile",side_effect=lambda *a,**kw:(self.conf/"conf.toml").touch()):
            line=main.apply("45",previous,False,True,2,"balanced",zink=True)["launch"]
        self.assertIn('%command% "run" --filesystem=~/.local/share/mako-render/vulkan:ro',line)
        self.assertIn("--env=MAKO_CONFIG=",line)
        self.assertFalse(main.diagnostics.mako_health(main.HOME,"45",line))
        old=main.state("45")[1]
        self.assertEqual(games.original_options("45",line,old,main.HOME),base)
        self.assertEqual(games.original_options("45",line+" --extra",old,main.HOME),"%command% "+base+" --extra")

    def test_zink_requires_support_and_roundtrips(self):
        plugin=main.Plugin()
        with self.assertRaisesRegex(ValueError,"Zink"):
            main.apply("45","",False,True,2,"balanced",zink=True)
        self.runner.write_text("enable_zink)")
        with patch.object(games,"profile",side_effect=lambda *a,**kw:(self.conf/"conf.toml").touch()):
            result=asyncio.run(plugin.configure("45","",False,True,2,"balanced",zink=True))
        self.assertIn("MAKO_LAUNCH_CONFIG=",result["launch"])
        self.assertIn("enable_zink=1",(self.conf/"optimako-45.conf").read_text())
        self.assertTrue(asyncio.run(plugin.game("45",False,result["launch"]))["zink"])

    def test_bulk_removal_snapshot_retry_and_preferences(self):
        plugin=main.Plugin()
        with patch.object(games,"profile",side_effect=lambda *a,**kw:(self.conf/"conf.toml").touch()):
            launch=main.apply("45","--skip",True,True,4,"balanced",True,{"cap":45})["launch"]
        self.assertTrue(asyncio.run(plugin.confirm_launch("45",launch)))
        def items():
            return asyncio.run(plugin.integrations())
        target,=items()
        self.assertEqual(target["id"],"45")
        run=lambda line,token:asyncio.run(plugin.disable_profile("45",line,token))
        before=self.file.read_bytes()
        self.assertIn("error",run(launch+" --manual",target["token"]))
        self.assertIn("error",run(launch,"expired"))
        with patch.object(games,"live_session",return_value={"active":True}):
            self.assertIn("error",run(launch,target["token"]))
        self.assertEqual(before,self.file.read_bytes())
        self.assertTrue((self.folder/"dxgi.dll").exists())
        self.assertEqual(run(launch,target["token"]),{"launch":"--skip"})
        self.assertFalse((self.folder/"dxgi.dll").exists())
        data=main.state("45")[1]
        self.assertFalse(data["opti"] or data["mako"])
        self.assertEqual((data["factor"],data["settings"]["cap"],data["hdr"]),(4,45,True))
        self.assertIn("error",run(launch,target["token"]))
        self.assertEqual(run(launch,items()[0]["token"]),{"launch":"--skip"})
        self.assertTrue(asyncio.run(plugin.confirm_launch("45","--skip")))
        self.assertEqual(items(),[])
        self.assertTrue(self.file.exists())

    def test_bulk_ignores_disabled_and_reports_damaged_profiles(self):
        self.apply("",False)
        bad=self.file.with_name("game-74.json")
        bad.write_text("{")
        self.assertEqual(main.integration_list(),[{"id":"74","name":"Jeu 74","token":""}])
        with self.assertRaises(ValueError):
            main.disable_integration("74","","")
        self.assertEqual(bad.read_text(),"{")

    def test_bulk_uninstalled_game(self):
        apps,dest,line=self.uninstalled()
        row,=main.integration_list()
        self.assertEqual(main.disable_integration("45",line,row["token"]),{"launch":"--launcher-skip"})
        self.assertFalse(dest.exists())

    def third_party(self):
        proxy=self.folder/"winmm.dll"
        proxy.write_bytes(b"MZ...OptiScaler.dll...OptiScaler.ini")
        (self.folder/"OptiScaler.ini").write_bytes(b"settings")
        folder=self.folder/"OptiScaler"
        folder.mkdir()
        (folder/"libxess.dll").write_bytes(b"xess")
        return proxy

    def fsr_manifest(self):
        import json
        proxy=self.third_party()
        files={"OptiScaler.ini":b"; OptiScaler settings","OptiScaler/libxess.dll":b"MZxess",
               "OptiScaler/amdxcffx64.dll":b"MZamd","OptiScaler/amdvkffx64.dll":b"MZvk",
               "OptiScaler/amd_fidelityfx_loader_dx12.dll":b"MZdx12",
               "OptiScaler/amd_fidelityfx_loader_vk.dll":b"MZloader",
               "OptiScaler/custom/Custom Plugins README.txt":b"OptiScaler Plugin SDK",
               "Licenses/XeSS_LICENSE.txt":b"Intel Simplified Software License"}
        for n,b in files.items():
            (self.folder/n).parent.mkdir(exist_ok=True,parents=True)
            (self.folder/n).write_bytes(b)
        meta=dict(created=[proxy.name,*files],proxy=proxy.name,backups=[],reshade=False,
                  exe_name="Game.exe",opti_build="OptiScaler_v10")
        path=self.folder/".fsr4lite/manifest.json"
        path.parent.mkdir()
        path.write_text(json.dumps(meta))
        return path,meta

    def test_manifest_cleanup_and_exact_original(self):
        self.apply("--launcher-skip",False)
        before=self.file.read_bytes()
        manifest,meta=self.fsr_manifest()
        (self.folder/"OptiScaler.log").write_text("OptiScaler v10")
        line="WINEDLLOVERRIDES=winmm=n,b %command% --launcher-skip"
        preview=main.external_action("45",line,"opti","")
        self.assertEqual(preview["launch"],"--launcher-skip")
        self.assertEqual(set(preview["files"]),set(meta["created"]+["OptiScaler.log",".fsr4lite/manifest.json"]))
        self.assertTrue(manifest.exists())
        main.external_action("45",line,"opti",preview["token"])
        self.assertEqual(before,self.file.read_bytes())
        self.assertEqual([p.name for p in self.folder.iterdir()],["Game.exe"])
        backup,=(self.home/"external-backups").iterdir()
        self.assertTrue((backup/"files/.fsr4lite/manifest.json").is_file())
        self.assertFalse(main.external.inspect(self.game,"--launcher-skip",{}))
        self.assertIn("WINEDLLOVERRIDES",self.apply("--launcher-skip"))

    def test_manifest_rejects_bad_entries_or_unsupported_backups(self):
        import json
        path,meta=self.fsr_manifest()
        (self.folder/"personal.dll").write_bytes(b"MZpersonal")
        for update in (dict(created=meta["created"]+["personal.dll"]),dict(created=meta["created"]+["../other.dll"]),
                       dict(created=meta["created"]+["Game.exe"]),dict(created=meta["created"]+["winmm.dll"]),
                       dict(reshade=True),dict(backups=["dxgi.dll.bak"]),dict(exe_name="other.exe"),
                       dict(proxy="personal.dll"),dict(created=["OptiScaler.ini"])):
            with self.subTest(update=update):
                path.write_text(json.dumps(dict(meta,**update)))
                with self.assertRaises(ValueError):
                    main.external_action("45","","opti","")
        path.write_text("{")
        with self.assertRaises(ValueError):
            main.external_action("45","","opti","")
        self.assertTrue((self.folder/"winmm.dll").is_file())

    def test_manifest_user_files_untouched_and_stale_preview(self):
        manifest,_=self.fsr_manifest()
        mod=self.folder/"OptiScaler/custom/my.asi"
        mod.write_bytes(b"personal")
        native=self.folder/"amd_fidelityfx_loader_dx12.dll"
        native.write_bytes(b"MZnative")
        other=self.folder/"Licenses/other.txt"
        other.write_bytes(b"license")
        plan=main.external_action("45","","opti","")
        manifest.write_text(manifest.read_text()+" ")
        with self.assertRaises(ValueError):
            main.external_action("45","","opti",plan["token"])
        token=main.external_action("45","","opti","")["token"]
        main.external_action("45","","opti",token)
        for file in (mod,native,other):
            self.assertTrue(file.is_file())

    def test_known_launch_does_not_override_user_edits(self):
        self.apply("--skip",False)
        self.third_party()
        for suffix,expected in [("--skip","--skip"),("--skip -new","%command% --skip -new"),
                                ("--custom","%command% --custom"),("","")]:
            line=("WINEDLLOVERRIDES=winmm=n,b %command% "+suffix).strip()
            self.assertEqual(main.external_action("45",line,"opti","")["launch"],expected)
        self.assertEqual(main.external.restore_known("%command% -x","  -x  "),"  -x  ")
        self.assertEqual(main.external.restore_known("%command% -x",None),"%command% -x")

    def test_external_optiscaler_selective_recovery(self):
        proxy=self.third_party()
        mod=self.folder/"OptiScaler"/"private.lua"
        mod.write_bytes(b"mod")
        native=self.folder/"amd_fidelityfx_upscaler_dx12.dll"
        native.write_bytes(b"game")
        line='WINEDLLOVERRIDES="winmm=n,b;other=n" SteamDeck=0 MAKO_PROFILE=abc /tmp/mako-launch -- %command% --skip'
        check=asyncio.run(main.Plugin().game("45",False,line))
        self.assertEqual(check["external"],{"opti":True,"mako":True})
        with self.assertRaises(ValueError):
            self.apply()
        self.assertEqual(main.integration_list(),[])
        plan=main.external_action("45",line,"opti","")
        self.assertEqual(len(plan["files"]),3)
        self.assertTrue(proxy.exists())
        result=main.external_action("45",line,"opti",plan["token"])
        self.assertEqual(result["launch"],"WINEDLLOVERRIDES=other=n MAKO_PROFILE=abc /tmp/mako-launch -- %command% --skip")
        self.assertFalse(proxy.exists() or self.file.exists())
        self.assertEqual(mod.read_bytes(),b"mod")
        self.assertEqual(native.read_bytes(),b"game")
        backup,=(self.home/"external-backups").iterdir()
        self.assertEqual((backup/"files/OptiScaler.ini").read_bytes(),b"settings")
        self.assertEqual(main.external.rewrite(result["launch"],"mako"),"WINEDLLOVERRIDES=other=n %command% --skip")

    def test_external_layer_does_not_remove_other_layers(self):
        line="VK_INSTANCE_LAYERS=VK_LAYER_OTHER:VK_LAYER_MAKO_FG LD_PRELOAD=/a/libmako-fg.so:/other.so %command%"
        self.assertEqual(main.external.rewrite(line,"mako"),"VK_INSTANCE_LAYERS=VK_LAYER_OTHER LD_PRELOAD=/other.so %command%")
        self.assertEqual(main.external.rewrite(line,"opti"),line)

    def test_external_skips_another_optimako_profile(self):
        self.third_party()
        (self.folder/"OptiScaler/.optimako-owned").touch()
        with self.assertRaises(ValueError):
            main.external_action("45","","opti","")

    def test_external_stale_or_running(self):
        proxy=self.third_party()
        plan=main.external_action("45","","opti","")
        with patch.object(games.Target,"_is_game_running",return_value=True),self.assertRaises(ValueError):
            main.external_action("45","","opti",plan["token"])
        proxy.write_bytes(b"changed")
        with self.assertRaises(ValueError):
            main.external_action("45","","opti",plan["token"])
        self.assertEqual(proxy.read_bytes(),b"changed")

    def test_external_rollback(self):
        # A changed personal option forces a profile write after removal.
        self.apply("--previous",False)
        proxy=self.third_party()
        line="WINEDLLOVERRIDES=winmm=n,b SteamDeck=0 %command%"
        preview=main.external_action("45",line,"opti","")
        self.assertEqual(preview["launch"],"")
        with self.fail_manifest(),self.assertRaises(OSError):
            main.external_action("45",line,"opti",preview["token"])
        self.assertTrue(proxy.exists())
        self.assertEqual((self.folder/"OptiScaler.ini").read_bytes(),b"settings")

    def test_external_mako_wrappers(self):
        for wrapper in ['"/path with spaces/mako-launch" --','mako-run --profile game --',
                        'MAKO_PROFILE=game /path/mako-run','MAKO_LAUNCH_CONFIG="/a b" mako-launch',
                        'env MAKO_PROFILE=test bash "/other/mako-wrapper.sh" --']:
            line=wrapper+' %command% --skip "personal settings"'
            with self.assertRaises(ValueError):
                games.options(line,"45","mako-launch",False,True)
            self.assertEqual(main.external.rewrite(line,"mako"),'%command% --skip "personal settings"')
        self.assertEqual(main.external.rewrite("mako-run %command%","mako"),"")
        self.assertEqual(main.external.rewrite("MANGOHUD=1 mako-launch -- %command%","mako"),"MANGOHUD=1 %command%")
        self.assertEqual(main.external.rewrite("optiscaler.sh %command%","opti"),"")
        with self.assertRaises(ValueError):
            main.external.rewrite("mako-launch --other 1 %command%","mako")
        for value in ["%command% --title mako-run","/other/script %command%","WINEDLLOVERRIDES=dxgi=n,b %command%"]:
            self.assertEqual(main.external.rewrite(value,"opti"),value)
            self.assertEqual(main.external.rewrite(value,"mako"),value)

    def test_foreign_mako_and_managed_opti(self):
        original='MAKO_PROFILE=X /custom/mako-launch -- %command% --skip'
        line=self.apply(original)
        self.assertTrue(asyncio.run(main.Plugin().confirm_launch("45",line)))
        with self.assertRaises(ValueError):
            main.external_action("45",line,"opti","")
        preview=main.external_action("45",line,"mako","")
        result=main.external_action("45",line,"mako",preview["token"])
        self.assertEqual(result["launch"],games.override("dxgi.dll")+"%command% --skip")
        self.assertTrue((self.folder/"dxgi.dll").exists())
        self.assertEqual(self.apply(result["launch"],False),"%command% --skip")

    def test_foreign_opti_and_managed_mako(self):
        proxy=self.third_party()
        original='WINEDLLOVERRIDES=winmm=n,b SteamDeck=0 %command% --skip'
        with patch.object(games,"profile",side_effect=lambda *a,**kw:(self.conf/"conf.toml").touch()):
            line=self.apply(original,False,True)
        self.assertTrue(asyncio.run(main.Plugin().confirm_launch("45",line)))
        self.assertTrue(proxy.exists())
        preview=main.external_action("45",line,"opti","")
        result=main.external_action("45",line,"opti",preview["token"])
        self.assertIn("MAKO_PROFILE=",result["launch"])
        self.assertFalse(proxy.exists())
        self.assertEqual(self.apply(result["launch"],False),"%command% --skip")

    def test_external_renamed_proxy_or_unrelated_mod(self):
        alt=self.folder/"custom.dll"
        alt.write_bytes(b"MZ"+"OptiScaler.dll OptiScaler.ini".encode("utf-16le"))
        (self.folder/"version.dll").write_bytes(b"MZ ReShade mentions OptiScaler.ini")
        line="WINEDLLOVERRIDES=custom=n,b %command%"
        plan=main.external_action("45",line,"opti","")
        self.assertEqual(plan["files"],["custom.dll"])
        self.assertEqual(plan["launch"],"")
        self.assertFalse(main.external.is_proxy(self.folder/"version.dll"))

    def test_unreadable_shortcuts_are_not_proof_of_removal(self):
        path=self.home/".local/share/Steam/userdata/42/config/shortcuts.vdf"
        path.parent.mkdir(parents=True)
        path.write_bytes(b"\x00shortcuts\x00")
        with self.assertRaises(ValueError):
            shortcuts.all_shortcuts(self.home,strict=True)
        path.write_bytes(b"\x00shortcuts\x00\x08\x08")
        self.assertEqual(shortcuts.all_shortcuts(self.home,strict=True),[])

    def test_removed_windows_shortcut(self):
        app="3123456789"
        main.CACHE=self.home/"cache"
        main.CACHE.mkdir()
        self.bundle.rename(main.CACHE/"opti")
        self.game.update(appid=app,non_steam=True)
        main.records.return_value={app:self.game}
        main.apply(app,"--skip",True,False,2,"balanced")
        plugin=main.Plugin()
        main.records.return_value={}
        mod=self.folder/"private.lua"
        mod.write_bytes(b"mine")
        with patch.object(main.shortcuts,"all_shortcuts",return_value=[]),patch.object(steam_library,"installed_games",return_value=[]):
            row,=asyncio.run(plugin.orphan_profiles())
            self.assertTrue(row["shortcutCleanup"])
            self.assertTrue(asyncio.run(plugin.forget_profile(app,row["token"])))
            self.assertTrue(asyncio.run(plugin.cleanup_shortcut(app,"stale")))
            main.records.return_value={app:self.game}
            self.assertTrue(asyncio.run(plugin.cleanup_shortcut(app,row["token"])))
            main.records.return_value={}
            self.assertEqual(asyncio.run(plugin.cleanup_shortcut(app,row["token"])),"")
            self.assertFalse((self.folder/"dxgi.dll").exists())
            self.assertTrue(mod.is_file())
            self.assertFalse(main.state(app)[1]["opti"])
            self.assertFalse(asyncio.run(plugin.orphan_profiles())[0]["shortcutCleanup"])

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

    def test_non_rt_blocked_before_modifying_files(self):
        for app in ("883710","952060","418370"):
            game=dict(self.game,appid=app,ref_mode=main.ref.plan(app),branch="dx11_non-rt")
            with self.subTest(app=app), patch.object(main,"records",return_value={app:game}):
                self.assertIn("non-RT",main.diagnostics.preflight(self.home,app,"",{},True,False,"dxgi.dll",main.records))
                with self.assertRaisesRegex(ValueError,"non-RT"):
                    main.apply(app,"",True,False,2,"balanced")
                self.assertFalse((main.SETTINGS/f"game-{app}.json").exists())
                self.assertEqual(list(self.folder.iterdir()),[self.folder/"Game.exe"])

    def test_picker_does_not_probe_every_game(self):
        with patch.object(main.steam_library,"installed_games",return_value=[self.game]), \
                patch.object(shortcuts,"all_shortcuts",return_value=[]), \
                patch.object(main.compatibility,"is_native",return_value=False) as probe:
            self.assertEqual(list(records()),["45"])
            probe.assert_not_called()
            self.assertFalse(records("45")["45"]["native"])
            probe.assert_called_once()

    def test_missing_and_changed_dll(self):
        line=self.apply()
        dll=self.folder/"OptiScaler"/self.dll.name
        def status():
            return asyncio.run(main.Plugin().game("45"))
        self.assertFalse(status()["note"])
        dll.unlink()
        self.assertTrue(status()["repair"])
        self.assertEqual(self.apply(line),line)
        self.assertFalse(status()["note"])
        dll.write_bytes(b"mine")
        self.assertFalse(status()["repair"])
        self.assertIn(dll.name,status()["note"])

    def test_preflight_leaves_game_untouched(self):
        (self.folder/"dxgi.dll").write_bytes(b"mine")
        async def check(line,hook):
            return await main.Plugin().preflight("45",line,True,False,hook)
        self.assertIn("dxgi.dll",asyncio.run(check("","dxgi.dll")))
        self.assertIn("Conflit",asyncio.run(check("WINEDLLOVERRIDES=x=n %command%","version.dll")))
        self.assertIn("Conflit possible",asyncio.run(check("","version.dll")))
        self.assertFalse(self.file.exists())

    def test_reset_one_game(self):
        ini=self.bundle/"OptiScaler.ini"
        ini.write_text("Sharpness=auto\n")
        line=self.apply("--launcher-skip")
        (self.folder/"OptiScaler.ini").write_text("Sharpness=0.8\n")
        other=self.file.parent/"game-88.json"
        other.write_text("untouched")
        restored=main.apply("45",line,True,True,4,"quality",True,reset=True)["launch"]
        self.assertEqual(restored,"--launcher-skip")
        profile=asyncio.run(main.Plugin().game("45"))
        self.assertFalse(profile["opti"] or profile["mako"] or profile["hdr"])
        self.assertEqual((profile["factor"],profile["mode"]),(2,"balanced"))
        self.apply(restored)
        self.assertEqual((self.folder/"OptiScaler.ini").read_text(),"Sharpness=auto\n")
        self.assertEqual(other.read_text(),"untouched")

    def test_runtime_snapshot(self):
        proc=self.home/"proc"
        (proc/"99").mkdir(parents=True)
        (proc/"99/cmdline").write_bytes(b"S:\\folder\\Game.exe\0")
        (proc/"99/maps").write_text("abcd r-x 0 0 0 "+str((self.folder/"dxgi.dll").resolve()).replace("\\","/")+"\n")
        if sys.platform!="win32":
            self.assertEqual(main.diagnostics.mapped(self.folder,["dxgi.dll"],proc),{"dxgi.dll"})
        self.apply()
        data=main.state("45")[1]
        data["mako"]=True
        active=dict(frame_generation_active=True,applied=dict(frame_generation_enabled=True,multiplier=2))
        with patch.object(main.diagnostics,"mapped",return_value={"dxgi.dll"}),patch.object(games,"live_session",return_value=active):
            snapshot=main.diagnostics.inspect(self.home,self.home,"45",data,True)
            self.assertEqual(snapshot["loaded"],["MAKO","OptiScaler"])
            self.assertEqual(snapshot["indicators"],{"OptiScaler":True,"FSR 4 Lite":False})
            live=snapshot["live"]
            self.assertIn("MAKO ×2",live)
            self.assertIn("OptiScaler chargé",live)

        lite="OptiScaler/"+main.diagnostics.amd.UPSCALER
        with patch.object(main.diagnostics,"mapped",return_value={"dxgi.dll",lite}) as scan,patch.object(games,"live_session",return_value={"applied":{}}):
            snapshot=main.diagnostics.inspect(self.home,self.home,"45",data,True)
            self.assertIn(lite,scan.call_args.args[1])
            self.assertEqual(snapshot["loaded"],["MAKO","FSR 4 Lite chargé"])
            self.assertEqual(snapshot["indicators"],{"OptiScaler":True,"FSR 4 Lite":True})
            scan.assert_called_once()
            self.assertFalse(snapshot["issues"])
        with patch.object(main.diagnostics,"mapped",return_value=set()),patch.object(games,"live_session",return_value={}):
            snapshot=main.diagnostics.inspect(self.home,self.home,"45",data,True)
            self.assertFalse(snapshot["loaded"])
            self.assertEqual(snapshot["indicators"],{"OptiScaler":False,"FSR 4 Lite":False})
            self.assertEqual(snapshot["issues"],["OptiScaler non détecté","MAKO non détecté"])

    def test_hook_change_revalidates_installed_dll(self):
        line=self.apply()
        dll=self.folder/"OptiScaler"/self.dll.name
        dll.write_bytes(b"personal")
        with self.assertRaises(ValueError):
            self.apply(line,hook="winmm.dll")
        self.assertEqual(dll.read_bytes(),b"personal")
        self.assertTrue((self.folder/"dxgi.dll").exists())

    def test_update_preserves_late_changes(self):
        line=self.apply()
        manifest=self.file.read_bytes()
        (self.bundle/"version").write_text("0.9.6")
        for name in ("OptiScaler/new-mod.dll","OptiScaler.ini","dxgi.dll"):
            with self.subTest(name=name):
                target=self.folder/name
                prior=target.read_bytes() if target.exists() else None
                def late_change(*args):
                    if running.call_count==2:
                        target.write_bytes(b"personal")
                    return False
                with patch.object(games.Target,"_is_game_running",side_effect=late_change) as running:
                    with self.assertRaises(ValueError):
                        self.apply(line)
                self.assertEqual(target.read_bytes(),b"personal")
                self.assertEqual(self.file.read_bytes(),manifest)
                if prior is None:
                    target.unlink()
                else:
                    target.write_bytes(prior)

    def test_repair_does_not_remove_new_hook(self):
        line=self.apply()
        proxy=self.folder/"dxgi.dll"
        proxy.unlink()
        def restore(*args):
            if running.call_count==2:
                proxy.write_bytes(b"personal")
            return False
        with patch.object(games.Target,"_is_game_running",side_effect=restore) as running:
            with self.assertRaises(ValueError):
                self.apply(line)
        self.assertEqual(proxy.read_bytes(),b"personal")

    def test_uninstall_preserves_late_replacement(self):
        line=self.apply()
        dll=self.folder/"OptiScaler"/self.dll.name
        def replace(*args):
            if running.call_count==2:
                dll.write_bytes(b"personal")
            return False
        with patch.object(games.Target,"_is_game_running",side_effect=replace) as running:
            with self.assertRaises(ValueError):
                self.apply(line,False)
        self.assertEqual(dll.read_bytes(),b"personal")

    def test_profile_validation_preserves_other_profile_tables(self):
        (self.runner.parent/"mako-cli").touch()
        conf=self.conf/"conf.toml"
        conf.write_text("[[profile]]\nname = 'optimako-45'\nmultiplier = 3\n[[profile]]\nname = 'other'\n")
        with patch.object(games.subprocess,"run") as run:
            run.return_value.returncode=0
            games.profile(self.home,"45",2,"balanced")
        self.assertIn("name = 'other'",conf.read_text())
        self.assertEqual(conf.read_text().count("optimako-45"),1)

    def test_hook_arriving_during_migration_is_preserved(self):
        line=self.apply()
        target=self.folder/"winmm.dll"
        def migrate(*args):
            target.write_bytes(b"personal")
            return False
        with patch.object(games,"enable_dx11",side_effect=migrate),self.assertRaises(ValueError):
            self.apply(line,hook="winmm.dll")
        self.assertEqual(target.read_bytes(),b"personal")
        self.assertEqual((self.folder/"dxgi.dll").read_bytes(),b"proxy")

    def test_failed_hook_commit_keeps_concurrent_ini_edit(self):
        line=self.apply()
        ini=self.folder/"OptiScaler.ini"
        ini.write_text("Dx11Upscaler=auto")
        def fail(*args,**kwargs):
            ini.write_bytes(b"personal")
            raise OSError("disk full")
        with patch.object(main,"save_profile",side_effect=fail),self.assertRaises(OSError):
            self.apply(line,hook="winmm.dll")
        self.assertEqual(ini.read_bytes(),b"personal")
        self.assertEqual((self.folder/"dxgi.dll").read_bytes(),b"proxy")

    def test_failed_hook_commit_rolls_back_own_ini_edit(self):
        line=self.apply()
        ini=self.folder/"OptiScaler.ini"
        ini.write_text("Dx11Upscaler=auto")
        with self.fail_manifest(),self.assertRaises(OSError):
            self.apply(line,hook="winmm.dll")
        self.assertEqual(ini.read_text(),"Dx11Upscaler=auto")

    def test_refresh_tracks_display_without_overwriting_adaptive_target(self):
        with patch.object(main.maintenance,"refresh_rate",return_value=90) as read:
            self.assertEqual(asyncio.run(main.Plugin().game("45"))["settings"]["target"],90)
            main.apply("45","",False,False,2,"balanced",settings={"target":75})
            read.return_value=120
            settings=asyncio.run(main.Plugin().game("45"))["settings"]
            self.assertEqual((settings["target"],settings["refresh"]),(75,120))

    def test_refresh_modes(self):
        for text,expected in [("gamescope connected\n  1920x1200    143.89*+",144),
                              ("eDP connected\n  900x800 60*\nDP connected primary\n  900x800 120.0 89.99*+",90),
                              ("eDP connected\n  1200x900 60.0 119.9*+",120),("",144)]:
            with patch.object(main.maintenance.subprocess,"check_output",return_value=text):
                self.assertEqual(main.maintenance.refresh_rate(),expected)

    def test_render_evidence(self):
        import os
        log=self.folder/"OptiScaler.log"
        dispatch="FSR31FeatureDx12::Evaluate Dispatch!!\n"
        log.write_text("FSR 4 loaded\n"+dispatch)
        self.assertFalse(main.diagnostics.rendering(self.folder))
        log.write_text(dispatch*4)
        for age,expected in [(-5,False),(-0.2,True),(1,True),(15,True),(16,False)]:
            with patch.object(main.diagnostics.time,"time",return_value=log.stat().st_mtime+age):
                self.assertEqual(main.diagnostics.rendering(self.folder),expected)
        os.utime(log,(1,1))
        self.assertFalse(main.diagnostics.rendering(self.folder))
        log.write_text(dispatch*4+"FSR31FeatureDx12::Evaluate _dispatch error: 1")
        with patch.object(main.diagnostics.time,"time",return_value=log.stat().st_mtime+1):
            self.assertFalse(main.diagnostics.rendering(self.folder))

    def test_injectors(self):
        (self.folder/"ReShade.ini").touch()
        self.assertIn("ReShade",main.diagnostics.preflight(self.home,"45","",{},True,False,"dxgi.dll",main.records))

    def test_repair_after_build_change(self):
        self.game["build"]="100"
        line=self.apply()
        asyncio.run(main.Plugin().confirm_launch("45",line))
        proxy=self.folder/"dxgi.dll"
        proxy.write_bytes(b"new")
        self.assertFalse(asyncio.run(main.Plugin().game("45"))["repair"])
        self.game["build"]="101"
        check=asyncio.run(main.Plugin().game("45"))
        self.assertTrue(check["repair"])
        self.assertEqual(proxy.read_bytes(),b"new")
        with self.assertRaises(ValueError):
            self.apply(line)
        with self.fail_manifest(),self.assertRaises(OSError):
            main.apply("45",line,True,False,2,"balanced",confirmed=check["replaced"])
        self.assertEqual(proxy.read_bytes(),b"new")
        main.apply("45",line,True,False,2,"balanced",confirmed=check["replaced"])
        self.assertEqual(proxy.read_bytes(),b"proxy")
        self.assertTrue(all(f.read_bytes()==b"new" for f in (self.home/"preserved").glob("*/dxgi.dll")))
        self.assertFalse(asyncio.run(main.Plugin().game("45"))["repair"])

    def test_no_repair_if_changed_again(self):
        line=self.apply()
        dll=self.folder/"OptiScaler"/self.dll.name
        dll.write_bytes(b"custom")
        confirmed=main.diagnostics.replacements(self.home,main.state("45")[1]["opti"])
        dll.write_bytes(b"custom2")
        with self.assertRaises(ValueError):
            main.apply("45",line,True,False,2,"balanced",confirmed=confirmed)
        self.assertEqual(dll.read_bytes(),b"custom2")

    def test_orphans_recheck_and_only_remove_selected(self):
        m=main.maintenance
        self.apply("",False)
        other=self.file.with_name("game-74.json")
        other.write_text('{"name":"other"}')
        launcher=self.conf/"optimako-45.conf"
        launcher.write_text("mock")
        conf=self.conf/"conf.toml"
        conf.write_text('[[profile]]\nname = "optimako-45"\n[[profile]]\nname = "optimako-74"\n')
        (self.runner.parent/"mako-cli").touch()
        with patch.object(m.steam_library,"installed_games",return_value=[]):
            get=lambda:m.orphans(self.home,self.file.parent,lambda:{"74":{}})
            rows=get()
            self.assertEqual([x["id"] for x in rows],["45"])
            self.assertTrue(launcher.exists())
            with self.assertRaises(ValueError):
                m.forget(self.home,self.file.parent,lambda:{"45":{}},"45",rows[0]["token"])
            with patch.object(games.subprocess,"run") as run:
                run.return_value.returncode=0
                m.forget(self.home,self.file.parent,lambda:{},"45",rows[0]["token"])
        self.assertFalse(launcher.exists() or self.file.exists())
        self.assertTrue(other.exists())
        self.assertIn("optimako-74",conf.read_text())
        self.assertNotIn("optimako-45",conf.read_text())

    def test_opti_rollback_and_rotation(self):
        m=main.maintenance
        def install(kind,asset,home,cache):
            (self.bundle/"version").write_text(asset["version"])
            (self.bundle/"dxgi.dll").write_text(asset["version"])
        for old,new in (("0.9.5","0.9.6"),("0.9.6","0.9.7")):
            m.install("opti",dict(version=new),self.home,self.home,old,install)
            self.assertEqual(m.previous(self.home,"opti"),old)
        m.rollback("opti",self.home,self.home,"0.9.6")
        self.assertEqual((self.bundle/"version").read_text(),"0.9.6")
        self.assertEqual((self.bundle/"dxgi.dll").read_text(),"0.9.6")
        self.assertFalse(m.previous(self.home,"opti"))

    def test_mako_rollback_scope(self):
        m=main.maintenance
        root=self.home/".local"
        (root/m.FILES).parent.mkdir(parents=True)
        def install(kind,version,home,cache):
            self.runner.write_text(version)
            (root/m.ACTIVE).write_text('{"version":"'+version+'"}')
            (root/m.FILES).write_text(games.amd.sha256_file(self.runner)+"  bin/mako-launch\n")
        install("mako","5.9.0",None,None)
        extra=self.conf/"conf.toml"
        extra.write_text("personal")
        m.install("mako","5.10.0",self.home,self.home,"5.9.0",install)
        self.runner.write_text("personal")
        with self.assertRaises(ValueError):
            m.rollback("mako",self.home,self.home,"5.9.0")
        self.runner.write_text("5.10.0")
        m.rollback("mako",self.home,self.home,"5.9.0")
        self.assertEqual(self.runner.read_text(),"5.9.0")
        self.assertEqual(extra.read_text(),"personal")
        for bad in ("../outside","bin/not-mako","bin/mako-x/../../oops","/bin/mako-cli"):
            self.assertFalse(m.allowed("mako",bad))

    def test_failed_update_keeps_previous(self):
        m=main.maintenance
        def install(*args):
            (self.bundle/"version").write_text("0.9.6")
        m.install("opti",{},self.home,self.home,"0.9.5",install)
        def offline(*args):
            raise OSError("offline")
        with self.assertRaises(OSError):
            m.install("opti",{},self.home,self.home,"0.9.6",offline)
        self.assertEqual(m.previous(self.home,"opti"),"0.9.5")
