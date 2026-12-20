import hashlib
import sys
import tempfile
import types
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"py_modules"))
sys.modules.setdefault("decky",types.SimpleNamespace())
from multifg import games, reframework as ref


class RefTests(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        base=Path(tmp.name)
        self.root=base/"game"
        self.root.mkdir()
        (self.root/"MonsterHunterRise.exe").touch()
        self.game=dict(install_found=True,install_path=str(self.root),name="Monster Hunter Rise",
                       appid=ref.RISE,ref_mode=ref.plan(ref.RISE))
        self.bundle=base/"opti"
        (self.bundle/"OptiScaler").mkdir(parents=True)
        (self.bundle/"OptiScaler/fakenvapi.dll").touch()
        (self.bundle/"version").write_text("0.9.5")
        (self.bundle/"dxgi.dll").write_bytes(b"proxy")
        (self.bundle/"OptiScaler.ini").write_text("Dxgi=auto\nRestoreComputeSignature=auto\nLoadReshade=auto\nDx12Upscaler=fsr31\n")
        (self.bundle/"OptiScaler"/ref.amd.UPSCALER).write_bytes(b"fixture")
        self.dll=base/"dinput8.dll"
        self.dll.write_bytes(b"fixture")
        for mock in (patch.object(games.Target,"_is_game_running",return_value=False),
                     patch.object(games.Target,"_best_running_executable",return_value=None),
                     patch.object(ref.amd,"SHA412",hashlib.sha256(b"fixture").hexdigest()),
                     patch.object(ref,"DLL",hashlib.sha256(b"fixture").hexdigest()),
                     patch.object(ref,"download",return_value=self.dll)):
            mock.start()
            self.addCleanup(mock.stop)

    def deploy(self,old=None,enable=True,hook="d3d12.dll"):
        return games.deploy(self.game,self.bundle,old,enable,hook)

    def test_rise(self):
        old=self.deploy()
        self.assertTrue((self.root/"ReShade64.dll").is_file())
        self.assertFalse((self.root/"dinput8.dll").exists())
        self.assertIn("Graphics_UltrawideFix=true",(self.root/ref.CONFIG).read_text())
        ini=(self.root/"OptiScaler.ini").read_text()
        for key in ("Dxgi=auto","LoadReshade=true","RestoreComputeSignature=true","Dx12Upscaler=fsr31"):
            self.assertIn(key,ini)
        self.assertEqual(self.deploy(old),old)
        self.assertEqual(games.options("",ref.RISE,None,True,False,None,"d3d12.dll","rise"),
                         "WINEDLLOVERRIDES=d3d12=n,b SteamDeck=0 %command%")
        self.deploy(old,False)
        self.assertEqual([p.name for p in self.root.iterdir()],["MonsterHunterRise.exe"])

    def test_standard_and_changed_config(self):
        self.game.update(appid="2246340",ref_mode=ref.plan("2246340"))
        old=self.deploy(hook="dxgi.dll")
        self.assertTrue((self.root/"dinput8.dll").is_file())
        line=games.options("--foo","2246340","/bin/mako-launch",True,True,None,"dxgi.dll","standard")
        self.assertIn("WINEDLLOVERRIDES=dxgi,dinput8=n,b",line)
        self.assertTrue(line.endswith("mako-launch %command% --foo"))
        (self.root/ref.CONFIG).write_text("custom")
        self.deploy(old,False)
        self.assertEqual((self.root/ref.CONFIG).read_text(),"custom")
        self.assertFalse((self.root/"dinput8.dll").exists())

    def test_protect_mods(self):
        for name in ("ReShade64.DLL","DINPUT8.dll"):
            path=self.root/name
            path.write_bytes(b"other")
            with self.assertRaises(ValueError):self.deploy()
            self.assertEqual(path.read_bytes(),b"other")
            self.assertFalse((self.root/"d3d12.dll").exists())
            path.unlink()
        (self.root/ref.CONFIG).write_text("custom")
        old=self.deploy()
        self.assertEqual((self.root/ref.CONFIG).read_text(),"custom")
        (self.root/"ReShade64.dll").write_bytes(b"other")
        with self.assertRaises(ValueError):self.deploy(old,False)
        self.assertTrue((self.root/"d3d12.dll").exists())

    def test_integrity_failure_and_other_games(self):
        self.dll.write_bytes(b"wrong")
        with self.assertRaises(ValueError):self.deploy()
        self.assertFalse((self.root/"d3d12.dll").exists())
        self.assertFalse(ref.plan("692890"))
        self.assertEqual(ref.plan("999","MonsterHunterRise.EXE"),"rise")
        self.game["ref_mode"]=""
        with patch.object(ref,"download",side_effect=AssertionError):
            self.deploy(hook="dxgi.dll")
        self.assertFalse((self.root/"ReShade64.dll").exists())


class ProtonTests(unittest.TestCase):
    def test_proton_drive(self):
        from multifg.target import Target
        exe=Path("/home/user/steamapps/common/MonsterHunterRise/MonsterHunterRise.exe")
        with patch("multifg.target.subprocess.run") as ps:
            ps.return_value.stdout=r"S:\steamapps\common\MonsterHunterRise\MonsterHunterRise.exe"
            self.assertEqual(Target()._best_running_executable([exe]),exe)
