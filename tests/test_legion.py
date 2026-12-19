import sys
import types
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"py_modules"))
sys.modules.setdefault("decky",types.SimpleNamespace())
from multifg import games, releases


class LegionTests(unittest.TestCase):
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

    def test_legacy(self):
        old = games.OPTI + "/home/user/.local/bin/mako-run %command% --launcher-skip"
        self.assertEqual(games.legacy_options("292030",old),"--launcher-skip")
        self.assertEqual(games.legacy_options("1128920",""),"")
        self.assertEqual(games.legacy_options("1128920",games.OPTI+"%command%"),"")
        self.assertEqual(games.legacy_options("292030",old+" -custom"),old+" -custom")
        self.assertEqual(games.legacy_options("123",old),old)

    def test_options(self):
        base="MANGOHUD=1 %command% -dx12"
        both=games.options(base,"123","/bin/mako-launch",True,True)
        self.assertIn("MAKO_PROFILE=legion-123",both)
        self.assertIn("/bin/mako-launch %command% -dx12",both)
        self.assertEqual(both.count("%command%"),1)
        with self.assertRaises(ValueError):
            games.options("WINEDLLOVERRIDES=x=n %command%","123",None,True,False)

    def test_lite(self):
        with tempfile.TemporaryDirectory() as wd:
            wd=Path(wd)
            ini=wd/"OptiScaler.ini"
            ini.write_text("Dx12Upscaler=auto\nUpscalerIndex=auto\nFsr4Update=auto\nFsr4ForceEnableInt8=auto\nOptiDllPath=auto\nFGOutput=auto")
            releases.configure(wd)
            for s in ("Fsr4Update=true","Fsr4ForceEnableInt8=3","Dx12Upscaler=fsr31","OptiDllPath=OptiScaler","UpscalerIndex=0","FGOutput=nofg"):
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
            for n in ("dxgi.dll","version","OptiScaler.ini"):
                (bundle/n).write_text("v1")
            proxy=root/"dxgi.dll"
            proxy.write_text("original")
            with self.assertRaises(ValueError):
                games.deploy(game,bundle,None,True)
            self.assertEqual(proxy.read_text(),"original")
            proxy.unlink()
            info=games.deploy(game,bundle,None,True)
            (bundle/"dxgi.dll").write_text("v2")
            info=games.deploy(game,bundle,info,True)
            self.assertEqual(proxy.read_text(),"v2")
            games.deploy(game,bundle,info,False)
            self.assertFalse(proxy.exists())
            self.assertTrue((root/"Demo.exe").exists())
