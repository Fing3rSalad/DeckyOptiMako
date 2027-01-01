import json
import sys
import tempfile
import types
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"py_modules"))
sys.modules.setdefault("decky",types.SimpleNamespace())
from multifg import games


class LiveTests(unittest.TestCase):
    @unittest.skipUnless(games.tomllib,"requires TOML parser")
    def test_profile_children_stay_with_owner(self):
        first = '[[profile]]\nname="mako"\n# [[profile]]\nvalues=[\n  [1],\n  [2]\n]\n'
        target = '[[profile]]\nname="optimako-42"\n[profile.extra]\nflag=true\n'
        other = '[[profile]]\nname="other"\n[profile.extra]\nflag=false\n'
        self.assertEqual(games.without_profile(first+target+other,"optimako-42"),first+other)
        self.assertEqual(games.without_profile(first+target.replace("profile.extra","profile . extra")+other,"optimako-42"),first+other)
        with self.assertRaises(ValueError):
            games.without_profile(first+target+'["unrelated"]\nflag=true\n'+other,"optimako-42")
        with self.assertRaises(ValueError):
            games.without_profile(first+'text="""\n[[profile]]\n"""\n'+target,"optimako-42")

    def test_flat_legacy_toml_refuses_ambiguous_children(self):
        first = '[[profile]]\nname="mako"\n'
        target = '[[profile]]\nname="optimako-42"\n'
        with patch.object(games,"tomllib",None):
            self.assertEqual(games.without_profile(first+target,"optimako-42"),first)
            with self.assertRaises(ValueError):
                games.without_profile(first+target+'[profile.extra]\nflag=true\n',"optimako-42")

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
            spatial = f.with_name("42-spatial-scaling-1.json")
            f.rename(spatial)
            self.assertEqual(games.live_session(home,"692890",proc),state)
            spatial.rename(f)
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
        applied=dict(base_fps_cap=0,adaptive=True,adaptive_max_multiplier=3,
                     target_fps=144,gpu_headroom_percent=10)
        self.assertTrue(games.matches(applied,3,opts))
        self.assertFalse(games.matches(applied,2,opts))
        self.assertEqual(games.tuning(dict(cap=144))["cap"],144)
        for bad in [dict(cap=145),dict(cap=-1),dict(reserve=7),dict(adaptive=1),
                    dict(target=29),dict(target=241),dict(other=10)]:
            with self.assertRaises(ValueError):
                games.tuning(bad)

    def test_partition_and_controls(self):
        opts = games.tuning(dict(realFps=50, cap=30, refresh=120, smooth=False, camera="mouse",
                                 movement="wasd", boost="strong"))
        with tempfile.TemporaryDirectory() as tmp, patch.object(games,"validate_and_write") as write:
            games.profile(Path(tmp),"42",2,"balanced",opts)
            lines = write.call_args.args[3].splitlines()
            for entry in ['fg_camera_input = "mouse"', 'fg_movement_input = "wasd"',
                          'fg_motion_boost = "strong"', 'adaptive_stable_cadence = false',
                          'base_fps_cap = 0', 'partitioned_real_fps = 50', 'multiplier = 3', 'adaptive = false']:
                self.assertIn(entry, lines)
        applied = dict(base_fps_cap=0, adaptive=False, multiplier=3, gpu_headroom_percent=0,
                       partitioned_real_fps=50, adaptive_stable_cadence=False)
        self.assertTrue(games.matches(applied,2,opts))
        self.assertFalse(games.matches(dict(applied,partitioned_real_fps=0),2,opts))
        self.assertFalse(games.matches(dict(applied,adaptive_stable_cadence=True),2,opts))
        self.assertFalse(games.matches(dict(applied,base_fps_cap=30),2,opts))
        self.assertEqual(games.multiplier(2,dict(opts,refresh=240,cap=30)),5)
        for bad in [dict(camera="wasd"),dict(movement="mouse"),dict(boost="high"),dict(smooth=1),
                    dict(realFps=-1),dict(realFps=30,adaptive=True),dict(refresh=0)]:
            with self.assertRaises(ValueError):
                games.tuning(bad)

    def test_smooth_preference_survives_mode_and_cap_changes(self):
        with tempfile.TemporaryDirectory() as tmp, patch.object(games,"validate_and_write") as write:
            for preference in (True, False):
                opts = games.tuning(dict(smooth=preference))
                for changes, available in [
                    ({}, True), (dict(cap=48), False), (dict(adaptive=True), True),
                    (dict(adaptive=False, realFps=60), False), (dict(cap=0), False),
                    (dict(realFps=0), True),
                ]:
                    opts = games.tuning(dict(opts, **changes))
                    games.profile(Path(tmp),"42",2,"balanced",opts)
                    expected = preference and available
                    self.assertIn(f"adaptive_stable_cadence = {str(expected).lower()}",
                                  write.call_args.args[3].splitlines())
                    self.assertEqual(opts["smooth"], preference)
                    applied = dict(adaptive=opts["adaptive"], base_fps_cap=games.effective_cap(opts),
                                   multiplier=games.multiplier(2,opts), adaptive_max_multiplier=2,
                                   target_fps=opts["target"], gpu_headroom_percent=opts["reserve"],
                                   partitioned_real_fps=opts["realFps"], adaptive_stable_cadence=expected)
                    self.assertTrue(games.matches(applied,2,opts))
                    applied["adaptive_stable_cadence"] = not expected
                    self.assertFalse(games.matches(applied,2,opts))

    def test_manual_cap_only_applies_in_fixed_mode(self):
        opts = games.tuning(dict(cap=48))
        with tempfile.TemporaryDirectory() as tmp, patch.object(games,"validate_and_write") as write:
            for adaptive, real, expected in [(False,0,48), (True,0,0), (False,50,0), (False,0,48)]:
                opts = games.tuning(dict(opts, adaptive=adaptive, realFps=real))
                games.profile(Path(tmp),"42",2,"balanced",opts)
                self.assertIn(f"base_fps_cap = {expected}", write.call_args.args[3].splitlines())
                self.assertEqual(opts["cap"], 48)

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
