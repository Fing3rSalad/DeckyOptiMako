import hashlib
from pathlib import Path
import struct
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"py_modules"))
from multifg import elden_vc as vc


class EldenVC(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        root = Path(tmp.name)
        data = root/"steamapps/compatdata"/vc.APP
        self.system = data/"pfx/drive_c/windows/system32"
        self.system.mkdir(parents=True)
        (data/"pfx/system.reg").touch()
        self.env = dict(STEAM_COMPAT_APP_ID=vc.APP, STEAM_COMPAT_DATA_PATH=str(data),
                        WINEDLLOVERRIDES="winmm,d3d12=n,b", PROTON_LOG="1")
        self.args = ["mako-launch", "reaper", "/SD Card/_v2-entry-point",
                     "--verb=waitforexitandrun", "--", "/GE Latest/proton", "waitforexitandrun"]
        self.exe = root/"steamapps"/vc.REDIST
        self.exe.parent.mkdir(parents=True)
        self.exe.write_bytes(b"fixture")
        fake = patch.object(vc,"SHA256",hashlib.sha256(b"fixture").hexdigest())
        fake.start()
        self.addCleanup(fake.stop)
        self.fill(28)

    def fill(self, minor):
        data = b"MZ"+bytes(58)+struct.pack("<I",64)+b"PE\0\0\x64\x86"
        data += bytes.fromhex("bd04effe00000100")+struct.pack("<4H",minor,14,0,37025)
        for name in vc.DLLS:
            (self.system/(name+".dll")).write_bytes(data)

    def test_update_once_then_skip_newer(self):
        def install(cmd,cwd,env):
            self.assertEqual(cmd,[self.args[2],"--verb=runinprefix","--",self.args[-2],
                                  "runinprefix",str(self.exe),"/install","/quiet","/norestart"])
            self.assertEqual(cwd,self.exe.parent)
            self.assertNotIn("WINEDLLOVERRIDES",env)
            self.assertNotIn("PROTON_LOG",env)
            self.fill(52)
            return vc.subprocess.CompletedProcess(cmd,0)
        with patch.object(vc.subprocess,"run",side_effect=install) as run:
            vc.ensure(self.args,self.env)
            self.exe.unlink()
            vc.ensure(self.args,self.env)
            self.fill(53)
            vc.ensure(self.args,self.env)
            run.assert_called_once()

    def test_repair_must_verify_dlls(self):
        self.fill(52)
        (self.system/"msvcp140.dll").unlink()
        with patch.object(vc.subprocess,"run") as run:
            run.return_value.returncode = 0
            with self.assertRaises(ValueError):
                vc.ensure(self.args,self.env)
            self.assertIn("/repair",run.call_args.args[0])

    def test_wrong_game_command_or_changed_installer(self):
        with patch.object(vc.subprocess,"run") as run:
            for env in (dict(self.env,SteamAppId="42"),dict(self.env,STEAM_COMPAT_DATA_PATH="/tmp")):
                with self.assertRaises(ValueError):
                    vc.ensure(self.args,env)
            with self.assertRaises(ValueError):
                vc.ensure(["other","run"],self.env)
            self.exe.write_bytes(b"unexpected")
            with self.assertRaises(ValueError):
                vc.ensure(self.args,self.env)
            run.assert_not_called()
