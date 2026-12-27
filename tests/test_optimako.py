import sys
import types
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"py_modules"))
sys.modules.setdefault("decky",types.SimpleNamespace())
from multifg import games, releases, shortcuts


class OptiMakoTests(unittest.TestCase):
    def test_components(self):
        for kind, tag, name in [
            ("opti","v0.9.5","Optiscaler_0.9.5-final.20261116.7z"),
            ("mako","render-v5.8.0","MAKO-Renderer-v5.8.0-linux.tar.xz")
        ]:
            url=f"https://github.com/{releases.SOURCES[kind]}/releases/download/{tag}/{name}"
            asset=dict(name=name,browser_download_url=url,digest="sha256:"+"a"*64)
            items=[dict(tag_name="plugin-v5.8.0"),dict(tag_name=tag,assets=[asset])]
            self.assertEqual(releases.select(kind,items)["url"],url)
            asset["digest"]=None
            with self.assertRaises(ValueError):
                releases.select(kind,items)
            asset.update(digest="sha256:"+"a"*64,browser_download_url="https://example.com/")
            with self.assertRaises(ValueError):
                releases.select(kind,items)

    def test_patcher_catalogue(self):
        from multifg import optipatcher as op
        for exe in ("ES2-Win64-Shipping.exe","FSD-Win64-Shipping.exe","HogwartsLegacy.exe",
                    "RDR2.exe","Witchfire-WinGDK-Shipping.exe","Remnant2-Win64-Shipping.exe"):
            self.assertTrue(op.matches({},Path(exe)),exe)
            self.assertFalse(op.matches({"native":True},Path(exe)))
        for exe in ("Unknown-Win64-Shipping.exe","Game-Win64-Shipping.exe","RDR2.exe.bak","NotRDR2.exe"):
            self.assertFalse(op.matches(dict(name="Palworld"),Path(exe)))
        exe=Path("Palworld-Win64-Shipping.exe")
        self.assertTrue(op.matches(dict(appid=op.PALWORLD),exe))
        self.assertFalse(op.matches(dict(appid="45"),exe))
        self.assertTrue(op.matches(dict(non_steam=True),exe))

    def test_patcher_release(self):
        from multifg import daily
        a=dict(name="OptiPatcher.asi",updated_at="2026-12-14T18:15:56Z",digest="sha256:"+"a"*64,
               browser_download_url="https://github.com/optiscaler/OptiPatcher/releases/download/rolling/OptiPatcher.asi")
        release=dict(tag_name="rolling",assets=[a],body="**Build commit:** "+"b"*40)
        version=releases.select("patcher",[release])["version"]
        self.assertEqual(daily.action(version,"2026-12-15 01:00:00",False),"update")
        self.assertEqual(daily.action(version,version,False),"current")
        for field in ("digest","updated_at","browser_download_url","name"):
            with self.assertRaises(ValueError):
                releases.select("patcher",[dict(release,assets=[dict(a,**{field:"bad"})])])

    def test_palworld_dx12(self):
        for base in ("","-foo","MANGOHUD=1 %command% -foo","-dx12"):
            line=games.options(base,"1623730","mako-launch",True,True)
            self.assertEqual(line.count("-dx12"),1)
            self.assertEqual(games.original_options("1623730",line,dict(written=line,original=base),Path(".")),base)
        self.assertNotIn("-dx12",games.options("-dx11","1623730",None,True,False))
        self.assertNotIn("-dx12",games.options("","1623730","mako-launch",False,True))

    def test_no_manifest_no_ownership(self):
        for app, extra in (("292030"," --launcher-skip"),("1128920","")):
            line = games.override("dxgi.dll")+"/home/user/.local/bin/mako-run %command%"+extra
            self.assertEqual(games.original_options(app,line,{},Path("/home/user")),line)

    def test_palworld_preserves_manual_edits(self):
        for original,expected in [("%command%","%command%"),("%command% -dx12","%command% -dx12")]:
            line=games.options(original,"1623730",None,True,False)
            old=dict(original=original,written=line,opti=dict(hook="dxgi.dll"))
            self.assertEqual(games.original_options("1623730",line+" -custom",old,Path(".")),expected+" -custom")
        old=dict(original="",written=line,opti=dict(hook="dxgi.dll"))
        manual=line.replace("-dx12","-dx12custom")
        self.assertEqual(games.original_options("1623730",manual,old,Path(".")),"%command% -dx12custom")

    def test_options(self):
        base="MANGOHUD=1 %command% -dx12"
        both=games.options(base,"123","/bin/mako-launch",True,True)
        self.assertIn("MAKO_PROFILE=optimako-123",both)
        self.assertIn("/bin/mako-launch %command% -dx12",both)
        self.assertEqual(both.count("%command%"),1)
        with self.assertRaises(ValueError):
            games.options("WINEDLLOVERRIDES=x=n %command%","123",None,True,False)

    @patch.object(games.Target,"_best_running_executable",return_value=None)
    def test_hook_switch_and_conflicts(self,_):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)
            game={"install_found":True,"install_path":tmp,"name":"Demo"}
            (root/"Demo.exe").touch()
            bundle=root/"bundle"
            (bundle/"OptiScaler").mkdir(parents=True)
            dll=bundle/"OptiScaler"/games.amd.UPSCALER
            dll.write_bytes(b"fixture")
            sha=patch.object(games.amd,"SHA412",games.amd.sha256_file(dll))
            sha.start()
            self.addCleanup(sha.stop)
            for name in ("dxgi.dll","version","OptiScaler.ini"):
                (bundle/name).write_text("v1")
            games.opti_cache.seal(bundle)
            old=games.deploy(game,bundle,None,True)
            old.pop("hook")
            (root/"WINMM.dll").write_text("original")
            for bad in ("winmm.dll","../invalid.dll"):
                with self.assertRaises(ValueError):
                    games.deploy(game,bundle,old,True,bad)
                self.assertEqual((root/"dxgi.dll").read_text(),"v1")
            self.assertEqual((root/"WINMM.dll").read_text(),"original")
            (root/"WINMM.dll").unlink()
            for hook in games.HOOKS:
                old=games.deploy(game,bundle,old,True,hook)
                self.assertEqual((root/hook).read_text(),"v1")
                self.assertEqual(len(list(root.glob("*.dll"))),1)
                launch=games.options("--launcher-skip","1","/bin/mako-launch",True,True,hook=hook)
                self.assertTrue(launch.startswith("WINEDLLOVERRIDES="+hook[:-4]+"=n,b "))
                self.assertTrue(launch.endswith("%command% --launcher-skip"))
            (root/"dxgi.dll").write_text("original")
            games.deploy(game,bundle,old,False)
            self.assertFalse((root/hook).exists())
            self.assertEqual((root/"dxgi.dll").read_text(),"original")

    def test_lite(self):
        with tempfile.TemporaryDirectory() as wd:
            wd=Path(wd)
            ini=wd/"OptiScaler.ini"
            ini.write_text("Dx11Upscaler=auto\nDx12Upscaler=auto\nUpscalerIndex=auto\nFsr4Update=auto\nFsr4ForceEnableInt8=auto\nOptiDllPath=auto\nFGOutput=auto")
            releases.configure(wd)
            for s in ("Dx11Upscaler=fsr31_12","Fsr4Update=true","Fsr4ForceEnableInt8=3","Dx12Upscaler=fsr31","OptiDllPath=OptiScaler","UpscalerIndex=0","FGOutput=nofg"):
                self.assertIn(s,ini.read_text())
            ini.write_text("Fsr4Model=auto")
            with self.assertRaises(ValueError):
                releases.configure(wd)

    @patch.object(games.Target,"_best_running_executable",return_value=None)
    def test_game(self,_):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)
            game={"install_found":True,"install_path":tmp,"name":"Demo"}
            (root/"Demo.exe").touch()
            bundle=root/"bundle"
            (bundle/"OptiScaler").mkdir(parents=True)
            dll=bundle/"OptiScaler"/games.amd.UPSCALER
            dll.write_bytes(b"fixture")
            sha=patch.object(games.amd,"SHA412",games.amd.sha256_file(dll))
            sha.start()
            self.addCleanup(sha.stop)
            for n in ("dxgi.dll","version","OptiScaler.ini"):
                (bundle/n).write_text("v1")
            games.opti_cache.seal(bundle)
            proxy=root/"dxgi.dll"
            proxy.write_text("original")
            with self.assertRaises(ValueError):
                games.deploy(game,bundle,None,True)
            self.assertEqual(proxy.read_text(),"original")
            proxy.unlink()
            info=games.deploy(game,bundle,None,True)
            log=root/"OptiScaler/fakenvapi.log"
            log.write_text("runtime")
            with patch.object(games.shutil,"copytree",side_effect=AssertionError("unnecessary redeploy")):
                self.assertEqual(games.deploy(game,bundle,info,True),info)
            self.assertEqual(log.read_text(),"runtime")
            extra=root/"OptiScaler/other-mod.dll"
            extra.write_text("preserve")
            games.deploy(game,bundle,info,False)
            self.assertEqual(extra.read_text(),"preserve")
            self.assertFalse(proxy.exists())
            extra.unlink()
            extra.parent.rmdir()
            info=games.deploy(game,bundle,None,True)
            (bundle/"dxgi.dll").write_text("v2")
            (bundle/games.opti_cache.MANIFEST).unlink()
            games.opti_cache.seal(bundle)
            info=games.deploy(game,bundle,info,True)
            self.assertEqual(proxy.read_text(),"v2")
            games.deploy(game,bundle,info,False)
            self.assertFalse(proxy.exists())
            self.assertTrue((root/"Demo.exe").exists())

    def test_witcher_mako_switch(self):
        opts=games.options("--launcher-skip","292030","/home/user/.local/bin/mako-launch",True,True)
        self.assertEqual(opts, games.override("dxgi.dll")+"MAKO_PROFILE=optimako-292030 /home/user/.local/bin/mako-launch %command% --launcher-skip")

    def test_zink_per_game(self):
        with tempfile.TemporaryDirectory() as tmp:
            home=Path(tmp)
            target=games.launcher_config(home,"1",False,True)
            self.assertIn("enable_zink=1",target.read_text())
            self.assertNotIn("enable_zink",games.launcher_config(home,"1",False,False).read_text())
            source=target.parent/"launcher.conf"
            original="version=1\nenable_zink = 1\nzink_gamescope_composition=0\n"
            source.write_text(original)
            self.assertTrue(games.default_zink(home))
            config=games.launcher_config(home,"2",True,False).read_text()
            self.assertEqual(config.count("enable_zink"),1)
            self.assertIn("enable_zink=0",config)
            self.assertIn("zink_gamescope_composition=0",config)
            self.assertIn("disable_hdr_exposure=0",config)
            self.assertEqual(source.read_text(),original)

    def test_hdr_per_game(self):
        with tempfile.TemporaryDirectory() as tmp:
            home=Path(tmp)
            folder=home/".config/mako-render"
            folder.mkdir(parents=True)
            original="version=1\ndisable_hdr_exposure = 1\ndisable_steam_overlay=0\n"
            (folder/"launcher.conf").write_text(original)
            on=games.launcher_config(home,"292030",True)
            off=games.launcher_config(home,"1128920",False)
            self.assertIn("disable_hdr_exposure=0",on.read_text())
            self.assertIn("disable_hdr_exposure=1",off.read_text())
            self.assertEqual(on.read_text().count("disable_hdr_exposure"),1)
            self.assertIn("disable_steam_overlay=0",on.read_text())
            self.assertEqual((folder/"launcher.conf").read_text(),original)
            opts=games.options("--launcher-skip","292030","/bin/mako-launch",True,True,on)
            self.assertIn("MAKO_LAUNCH_CONFIG=",opts)
            self.assertTrue(opts.endswith("/bin/mako-launch %command% --launcher-skip"))
            self.assertNotIn("MAKO_LAUNCH_CONFIG",games.options("","292030",None,True,False,on))

    def test_native_shortcuts(self):
        for exe,args in [("env",'DESKTOPINTEGRATION=0 "/games/Native Game.AppImage"'),
                         ("/games/play.appimage","--fullscreen"),("/games/linux-game","")]:
            sc=dict(appid="3999999999",name="Demo",exe=exe,launch=args,start_dir="")
            rec=shortcuts.picker_record(Path("/tmp"),sc)
            self.assertTrue(rec["native"])
            self.assertTrue(rec["non_steam"])
            line=games.options(args,sc["appid"],"/bin/mako-launch",False,True)
            self.assertIn("MAKO_PROFILE=optimako-3999999999",line)
            self.assertTrue(line.endswith(("%command% "+args).strip()))
            self.assertNotIn("WINEDLLOVERRIDES",line)

    def test_windows_shortcut(self):
        with tempfile.TemporaryDirectory() as tmp:
            exe=Path(tmp)/"Demo.exe"
            exe.touch()
            sc=dict(appid="3999999998",name="Demo",exe=str(exe),launch="",start_dir=tmp)
            self.assertFalse(shortcuts.picker_record(Path(tmp),sc)["native"])

    def test_existing_dx11(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)
            ini=root/"OptiScaler.ini"
            ini.write_bytes(b"Dx11Upscaler=auto\r\nDx12Upscaler=fsr31\r\nUseFsr2Dx11Inputs=auto\r\n")
            self.assertTrue(releases.enable_dx11(root))
            self.assertEqual(ini.read_bytes(),b"Dx11Upscaler=fsr31_12\r\nDx12Upscaler=fsr31\r\nUseFsr2Dx11Inputs=auto\r\n")
            self.assertFalse(releases.enable_dx11(root))
            ini.write_text("Dx11Upscaler=xess")
            self.assertFalse(releases.enable_dx11(root))

    def test_bg3_dx11(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)
            (root/"bin").mkdir()
            (root/"Launcher.exe").touch()
            (root/"bin/bg3_dx11.exe").touch()
            game=dict(appid="1086940",install_path=tmp,name="Baldur",install_found=True)
            folder,exe=games.Target()._guess_patch_target(game)
            self.assertEqual(exe.name,"bg3_dx11.exe")
            ini=folder/"OptiScaler.ini"
            ini.write_text("Dx11Upscaler=auto\nUseFsr2Dx11Inputs=auto")
            releases.enable_dx11(folder,True)
            self.assertIn("UseFsr2Dx11Inputs=true",ini.read_text())
