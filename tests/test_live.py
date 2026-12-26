import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"py_modules"))
from multifg import games


class LiveTests(unittest.TestCase):
    def test_active_profile_and_pid_reuse(self):
        with tempfile.TemporaryDirectory() as tmp:
            home = Path(tmp)
            folder = home/".config/mako-render/runtime-state"
            folder.mkdir(parents=True)
            proc = home/"proc"
            (proc/"42").mkdir(parents=True)
            (proc/"42/stat").write_text("42 (Game (test)) S "+"0 "*18+"123")
            state = dict(pid=42,process_start_ticks=123,applied=dict(name="legion-692890"))
            f = folder/"42-frame-generation-1.json"
            f.write_text(json.dumps(state))
            self.assertEqual(games.live_session(home,"692890",proc),state)
            self.assertFalse(games.live_session(home,"292030",proc))
            state["process_start_ticks"]=124
            f.write_text(json.dumps(state))
            self.assertFalse(games.live_session(home,"692890",proc))
            (home/".var/app"/"org.example.Game").mkdir(parents=True)
            host = proc/"158036"
            (host/"root").mkdir(parents=True)
            (host/"stat").write_text("158036 (java) S "+"0 "*18+"124")
            (host/"status").write_text("NSpid:\t158036\t42\n")
            (host/"root/.flatpak-info").write_text("[Application]\nname="+"org.example.Game"+"\n")
            self.assertEqual(games.live_session(home,"692890",proc),state)
            (host/"status").write_text("NSpid:\t158036\t43\n")
            self.assertFalse(games.live_session(home,"692890",proc))

    def test_tuning(self):
        opts=games.tuning(dict(cap=48,adaptive=True,target=144,reserve=10))
        applied=dict(base_fps_cap=48,adaptive=True,adaptive_max_multiplier=3,
                     target_fps=144,gpu_headroom_percent=10)
        self.assertTrue(games.matches(applied,3,opts))
        self.assertFalse(games.matches(applied,2,opts))
        self.assertEqual(games.tuning(dict(cap=144))["cap"],144)
        for bad in [dict(cap=145),dict(cap=-1),dict(reserve=7),dict(adaptive=1),
                    dict(target=29),dict(target=241),dict(other=10)]:
            with self.assertRaises(ValueError):
                games.tuning(bad)

    def test_pause_resume_and_validation(self):
        with tempfile.TemporaryDirectory() as tmp, patch.object(games.subprocess,"run") as run:
            home = Path(tmp)
            cli = home/".local/bin/mako-cli"
            cli.parent.mkdir(parents=True)
            cli.touch()
            run.return_value.returncode=0
            path = home/".config/mako-render/conf.toml"
            games.profile(home,"1",2,"balanced",legacy=True)
            self.assertIn('name = "legion-1"',path.read_text())
            other=path.read_text().strip()
            games.profile(home,"2",0,"performance")
            self.assertIn("frame_generation_enabled = false",path.read_text())
            self.assertIn("frame_generation_provisioned = true",path.read_text().split("optimako-2")[1])
            games.profile(home,"2",5,"quality")
            self.assertIn(other,path.read_text())
            self.assertIn("multiplier = 5",path.read_text())
            self.assertNotIn("frame_generation_enabled = false",path.read_text())
            saved=path.read_text()
            for factor,mode in [(1,"quality"),(6,"quality"),(2,"invalid"),(False,"quality")]:
                with self.assertRaises(ValueError):
                    games.profile(home,"2",factor,mode)
            run.return_value.returncode=1
            with self.assertRaises(ValueError):
                games.profile(home,"2",2,"balanced")
            self.assertEqual(path.read_text(),saved)
