"""Regression checks for the bounded readers and per-operation reuse."""
import asyncio
import io
import json
from pathlib import Path
import tempfile
import threading
import time
import unittest
from unittest.mock import patch, MagicMock

import test_reliability as fixtures
from multifg import daily, external, games, releases


class PerformanceTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.home = Path(tmp.name)

    def test_flatpak_hint_rechecks_namespace_start_and_state(self):
        folder = self.home/".config/mako-render/runtime-state"
        folder.mkdir(parents=True)
        (self.home/".var/app").mkdir(parents=True)
        proc = self.home/"proc"
        host = proc/"500"
        (host/"root").mkdir(parents=True)
        (host/"root/.flatpak-info").write_text("name=com.example.App")
        (host/"status").write_text("NSpid: 500 45")
        (host/"stat").write_text("500 (game) S "+"0 "*18+"72")
        for i in range(6):
            (folder/f"{i}-frame-generation-1.json").write_text(json.dumps(dict(
                applied=dict(name="optimako-1"),pid=45,process_start_ticks=30+i)))
        path = list(folder.glob("*-frame-generation-*.json"))[-1]
        state = dict(applied=dict(name="optimako-1"),pid=45,process_start_ticks=72)
        path.write_text(json.dumps(state))
        hint = {}
        def lookup():
            return games.live_session(self.home,"1",proc,hint=hint)
        with patch.object(games.os,"scandir",wraps=games.os.scandir) as scans:
            self.assertEqual(lookup(),state)
            state["state_revision"] = 9
            path.write_text(json.dumps(state))
            self.assertEqual(lookup(),state)
            self.assertEqual(sum(call.args[0]==proc for call in scans.call_args_list),1)
        (host/"status").write_text("NSpid: 500 46")
        self.assertFalse(lookup())
        (host/"status").write_text("NSpid: 500 45")
        self.assertTrue(lookup())
        (host/"stat").write_text("500 (game) S "+"0 "*18+"73")
        self.assertFalse(lookup())
        (host/"stat").write_text("500 (game) S "+"0 "*18+"72")
        self.assertTrue(lookup())
        path.unlink()
        self.assertFalse(lookup())

    def test_proxy_boundaries_distinct_signatures_and_fresh_checks(self):
        path = self.home/"dxgi.dll"
        block = external.PROXY_BLOCK
        data = bytearray(block*3)
        data[:2] = b"MZ"
        for i,(name,enc) in enumerate([("OptiScaler.dll","ascii"),("OPTISCALER.ini","utf-16le")],1):
            sig = name.encode(enc)
            data[i*block-3:i*block-3+len(sig)] = sig
        path.write_bytes(data)
        with patch.object(external,"_proxy_signatures",wraps=external._proxy_signatures) as scan:
            for _ in range(2):
                self.assertTrue(external.is_proxy(path,preview=True))
            self.assertEqual(scan.call_count,1)
            self.assertTrue(external.is_proxy(path))
            self.assertEqual(scan.call_count,2)
            path.write_bytes(b"MZoptiscaler.dll"+ "optiscaler.dll".encode("utf-16le"))
            self.assertFalse(external.is_proxy(path,preview=True))
        path.write_bytes(b"MZoptiscaler.dll optiscaler.ini"+bytes(4<<20))
        self.assertFalse(external.is_proxy(path))

    def test_page_limit_and_curl_failure(self):
        child = MagicMock()
        child.__enter__.return_value = child
        child.wait.return_value = 0
        with patch.object(releases.subprocess,"Popen",return_value=child), patch.object(releases,"PAGE_LIMIT",8):
            child.stdout = io.BytesIO(b"12345678")
            self.assertEqual(releases._page("dummy"),"12345678")
            child.stdout = io.BytesIO(b"a"*200)
            child.poll.return_value = None
            with self.assertRaisesRegex(ValueError,"volumineuse"):
                releases._page("dummy")
            self.assertEqual(child.stdout.tell(),9)
            child.kill.assert_called_once()
            child.stdout = io.BytesIO(b"partial")
            child.wait.return_value = 22
            with self.assertRaises(releases.subprocess.CalledProcessError):
                releases._page("dummy")

    def test_daily_has_at_most_two_fetches(self):
        active = peak = 0
        lock = threading.Lock()
        def fetch(_):
            nonlocal active,peak
            with lock:
                active += 1
                peak = max(peak,active)
            time.sleep(.025)
            with lock:
                active -= 1
            return dict(version="1.0.0")
        state = daily.Daily(self.home/"daily.json")
        state.keys = tuple(releases.SOURCES)
        with patch.object(releases,"latest",side_effect=fetch) as api:
            asyncio.run(state.check())
            self.assertEqual(api.call_count,5)
            self.assertLessEqual(peak,2)

    def fixture(self):
        r = fixtures.Reliability()
        self.addCleanup(r.doCleanups)
        r.setUp()
        r.game["_executables"] = [r.folder/"Game.exe"]
        return r

    def test_two_independent_walks_and_single_lite_read(self):
        r = self.fixture()
        raw = games.Target._candidate_executables
        with patch.object(games.Target,"_candidate_executables",autospec=True,side_effect=raw) as walk, \
                patch.object(games.amd,"sha256_file",wraps=games.amd.sha256_file) as hashed:
            r.apply()
            self.assertEqual(walk.call_count,2)
            self.assertEqual(sum(c.args[0].name==r.dll.name and "new" in c.args[0].parts
                                 for c in hashed.call_args_list),1)

    def test_target_changed_before_commit(self):
        r = self.fixture()
        def change(candidates):
            if running.call_count==2:
                (r.folder/"Game.exe").write_bytes(b"changed")
        with patch.object(games.Target,"_best_running_executable",side_effect=change) as running:
            with self.assertRaisesRegex(ValueError,"cible"):
                r.apply()
        self.assertFalse((r.folder/"dxgi.dll").exists())

    def test_lite_needs_manifest_and_reference(self):
        r = self.fixture()
        r.dll.write_bytes(b"other")
        fixtures.seal_fixture(r.bundle)
        with self.assertRaisesRegex(ValueError,"FSR"):
            r.apply()
        self.assertFalse((r.folder/"dxgi.dll").exists())

    def test_lite_change_after_staging_aborts_publication(self):
        r = self.fixture()
        stage = games.opti_cache.stage
        def altered(root,staged,hook,files):
            stage(root,staged,hook,files)
            (staged/"OptiScaler"/games.amd.UPSCALER).write_bytes(b"replaced")
        with patch.object(games.opti_cache,"stage",altered), self.assertRaisesRegex(ValueError,"FSR"):
            r.apply()
        self.assertFalse((r.folder/"dxgi.dll").exists())

    def test_live_lookups_run_outside_event_loop(self):
        r = self.fixture()
        main = fixtures.main
        owner = threading.get_ident()
        lookups = []
        def lookup(*args,**kwargs):
            lookups.append((threading.get_ident(),kwargs["hint"]))
            return dict(pid=42,state_revision=len(lookups),applied={})
        with patch.object(main,"state",return_value=(r.file,dict(mako=True))), \
                patch.object(main,"save_profile"), patch.object(games,"live_session",lookup):
            asyncio.run(main.Plugin().live_mako("45",2,"balanced"))
        self.assertEqual(len(lookups),2)
        self.assertIs(lookups[0][1],lookups[1][1])
        self.assertTrue(all(thread!=owner for thread,_ in lookups))

    def test_profile_reuse_external_edit_and_validation(self):
        r = self.fixture()
        (r.runner.parent/"mako-cli").touch()
        conf = r.conf/"conf.toml"
        with patch.object(games.subprocess,"run") as run, \
                patch.object(games,"without_profile",wraps=games.without_profile) as parse:
            run.return_value.returncode = 0
            games.profile(r.home,"45",2,"balanced")
            first = games._identity(conf)
            games.profile(r.home,"45",2,"balanced")
            self.assertEqual(games._identity(conf),first)
            games.profile(r.home,"45",3,"balanced")
            self.assertEqual(parse.call_count,1)
            self.assertEqual(run.call_count,3)
            conf.write_text(conf.read_text()+"\n[other]\nvalue = 1\n")
            games.profile(r.home,"45",2,"balanced")
            self.assertEqual(parse.call_count,2)
            self.assertIn("[other]\nvalue = 1",conf.read_text())
            saved = conf.read_bytes()
            run.return_value.returncode = 1
            with self.assertRaises(ValueError):
                games.profile(r.home,"45",3,"balanced")
            self.assertEqual(conf.read_bytes(),saved)
            run.return_value.returncode = 0
            def race(*args,**kwargs):
                conf.write_text("external")
                return MagicMock(returncode=0)
            run.side_effect = race
            with self.assertRaises(ValueError):
                games.profile(r.home,"45",3,"balanced")
            self.assertEqual(conf.read_text(),"external")
