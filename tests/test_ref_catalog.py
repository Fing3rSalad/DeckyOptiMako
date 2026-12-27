"""REFramework catalogue and publication transaction, without network access."""
import hashlib
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch
import zipfile

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"py_modules"))
from multifg import reframework as ref

ROWS = [dict(appid=int(k),exe=v) for k,v in ref.BUNDLED.items()]
NEW = dict(appid=4567890,exe="NewTitle.exe")


class RefCatalogTests(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.cache=Path(tmp.name)/"cache"
        self.archive=Path(tmp.name)/"fixture.zip"
        dll=bytearray(1_000_000)
        dll[:2]=b"MZ"
        dll[60]=64
        dll[64:70]=b"PE\0\0\x64\x86"
        with zipfile.ZipFile(self.archive,"w",zipfile.ZIP_DEFLATED) as z:
            z.writestr("dinput8.dll",dll)
        self.sha=hashlib.sha256(dll).hexdigest()

    def install(self,n,rows):
        commit=f"{n:040x}"
        asset=dict(build=f"nightly-{n:05d}-{commit}",version=f"r{n}",sha=ref.amd.sha256_file(self.archive))
        with patch.object(subprocess,"check_output",return_value=json.dumps({"games":rows}).encode()) as get:
            ref.install(self.archive,self.cache,asset)
            self.assertEqual(get.call_args.args[0][-1],
                             f"https://raw.githubusercontent.com/praydog/REFramework/{commit}/tests/run/games.json")

    def snapshot(self):
        return {p.name:ref.amd.sha256_file(p) for p in self.cache.iterdir()}

    def test_all_catalog_entries_selected_by_id_and_exact_executable(self):
        for app,exe in ref.BUNDLED.items():
            with self.subTest(app=app):
                expected="rise" if app==ref.RISE else "standard"
                self.assertEqual(ref.plan(app),expected)
                self.assertEqual(ref.plan("3000000000",exe.upper()),expected)
                self.assertEqual(ref.plan("3000000000","other-"+exe),"")

    def test_exact_revision_and_offline_recognition(self):
        self.install(1481,ROWS)
        self.assertEqual(ref.plan(NEW["appid"],cache=self.cache),"")
        self.install(1482,ROWS+[NEW])
        with patch.object(subprocess,"check_output",side_effect=AssertionError):
            self.assertEqual(ref.installed(self.cache),"r1482")
            self.assertEqual(ref.plan(NEW["appid"],cache=self.cache),"standard")
            self.assertEqual(ref.plan("999","NEWTITLE.EXE",self.cache),"standard")
            self.assertEqual(ref.plan("999","OtherNewTitle.exe",self.cache),"")
            self.assertEqual(ref.plan("1364780",cache=self.cache),"standard")
            self.assertEqual(ref.plan(ref.RISE,cache=self.cache),"rise")
            self.assertEqual(ref.plan("999","MonsterHunterRise.exe",self.cache),"rise")
            self.assertEqual(ref.plan("2246340",cache=self.cache),"standard")
            self.assertEqual(len(list(self.cache.glob("*.dll"))),1)

    def test_repair_same_revision_preserves_divergent_dll_and_caches_digest(self):
        self.install(1500,ROWS)
        dll=next(self.cache.glob("*.dll"))
        with patch.object(ref.amd,"sha256_file",wraps=ref.amd.sha256_file) as digest:
            self.assertEqual(ref.installed(self.cache),"r1500")
            self.assertEqual(ref.installed(self.cache),"r1500")
            self.assertEqual(digest.call_count,1)
            dll.write_bytes(b"x"*1_000_000)
            self.assertEqual(ref.installed(self.cache),"")
            self.assertEqual(digest.call_count,2)
        self.assertEqual(ref.damaged_version(self.cache),"r1500")
        self.install(1500,ROWS)
        self.assertEqual(ref.installed(self.cache),"r1500")
        self.assertEqual(next(self.cache.glob("recovery-*/*.dll")).read_bytes(),b"x"*1_000_000)
        self.assertEqual(ref.download(self.cache),dll)

    def test_missing_dll_can_be_repaired_and_upgrade_keeps_unknown_bytes(self):
        self.install(1500,ROWS)
        dll=next(self.cache.glob("*.dll"))
        dll.unlink()
        self.assertEqual(ref.installed(self.cache),"")
        self.assertEqual(ref.damaged_version(self.cache),"r1500")
        self.install(1500,ROWS)
        self.assertEqual(ref.installed(self.cache),"r1500")
        dll.write_bytes(b"personal")
        self.install(1501,ROWS)
        self.assertEqual(dll.read_bytes(),b"personal")
        self.assertEqual(ref.installed(self.cache),"r1501")

    def test_repair_manifest_failure_restores_divergent_dll(self):
        self.install(1500,ROWS)
        next(self.cache.glob("*.dll")).write_bytes(b"personal")
        before=self.snapshot()
        with patch.object(Path,"replace",side_effect=OSError("disk full")),self.assertRaises(OSError):
            self.install(1500,ROWS)
        self.assertEqual(self.snapshot(),before)

    def test_repair_rejects_mismatched_known_digest(self):
        self.install(1500,ROWS)
        meta=self.cache/"current.json"
        meta.write_text(json.dumps(dict(ref.metadata(self.cache),sha="0"*64)))
        before=self.snapshot()
        with self.assertRaisesRegex(ValueError,"Conflit"):
            self.install(1500,ROWS)
        self.assertEqual(self.snapshot(),before)

    def test_invalid_catalogs_leave_previous_installation_intact(self):
        self.install(1481,ROWS)
        before=self.snapshot()
        for bad in (None,[],ROWS[:10],ROWS+[ROWS[0]],ROWS+[dict(NEW,exe="../bad.exe")],
                    ROWS+[dict(NEW,exe="RE2.EXE")],ROWS+[dict(NEW,appid=True)],
                    [dict(r,exe="other.exe") if r["appid"]==int(ref.RISE) else r for r in ROWS]):
            with self.assertRaises(ValueError):
                self.install(1482,bad)
            self.assertEqual(self.snapshot(),before)
        with patch.object(subprocess,"check_output",side_effect=subprocess.TimeoutExpired("curl",30)):
            with self.assertRaises(ValueError):
                ref.fetch_catalog(ref.BUILD,ref.BUNDLED)
        self.assertEqual(self.snapshot(),before)

    def test_manifest_failure_keeps_previous_cache(self):
        self.install(1481,ROWS)
        before=self.snapshot()
        real=Path.replace
        def fail(src,dst):
            if dst.name=="current.json":
                raise OSError("disk full")
            return real(src,dst)
        with patch.object(Path,"replace",fail),self.assertRaises(OSError):
            self.install(1482,ROWS+[NEW])
        self.assertEqual(self.snapshot(),before)

    def test_offline_migration_once(self):
        self.cache.mkdir()
        with patch.object(ref,"DLL",self.sha),patch.object(subprocess,"check_output",side_effect=AssertionError):
            with zipfile.ZipFile(self.archive) as z:
                (self.cache/(ref.BUILD+".dll")).write_bytes(z.read("dinput8.dll"))
            ref.bootstrap(self.cache)
            meta=self.cache/"current.json"
            identity=meta.stat().st_ino
            ref.bootstrap(self.cache)
            self.assertEqual(meta.stat().st_ino,identity)
            self.assertEqual(len(ref.metadata(self.cache)["games"]),20)
            self.assertEqual(ref.catalogue(self.cache),ref.BUNDLED)
