"""Offline fixtures for OptiPatcher release and catalogue changes."""
import ctypes
import hashlib
import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"py_modules"))
from multifg import optipatcher as op, releases

REV = "a"*40
SHA = hashlib.sha256(b"asi").hexdigest()
SOURCE = "\n".join([f"CHECK_UE({key})" for key in op.CATALOG["unreal"]] +
                   [f'exeName == "{name}"' for name in op.CATALOG["executables"]])
ASSET = dict(sha=SHA,commit=REV,name=op.FILE,version="2026-12-15 19:22:05",
             url="https://github.com/optiscaler/OptiPatcher/releases/download/rolling/"+op.FILE)


class CatalogueTests(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.cache=Path(tmp.name)
        self.dest=self.cache/"patcher"

    def install(self,source=SOURCE,asset=ASSET):
        def download(cmd,**kwargs):
            Path(cmd[cmd.index("-o")+1]).write_bytes(b"asi")
        with patch.object(releases.subprocess,"run",side_effect=download), \
                patch.object(releases.subprocess,"check_output",return_value=source.encode()) as fetch:
            releases.install("patcher",asset,None,self.cache)
            self.assertEqual(fetch.call_args.args[0][-1],
                             f"https://raw.githubusercontent.com/optiscaler/OptiPatcher/{REV}/OptiPatcher/dllmain.cpp")

    def snapshot(self):
        return {p.name:p.read_bytes() for p in self.dest.iterdir()}

    def test_revision_requires_one_full_commit(self):
        line="**Build commit:** "+REV+"\r\n"
        self.assertEqual(op.revision("## Rolling Release\r\n"+line),REV)
        for text in ("",line+line,line[:30],line.replace(REV,"main"),line.replace(REV,REV+"0")):
            with self.assertRaises(ValueError):
                op.revision(text)

    def test_new_names_visible_offline_and_exclusions_retained(self):
        self.install(SOURCE+"""
CHECK_UE(NewTitle) || exeName == "New Game.exe"
CHECK_UE(game) || CHECK_UE(conansandbox) || exeName == "goweday.exe"
// CHECK_UE(commented)
/* exeName == "ignored.exe" */
""")
        op._load.cache_clear()
        with patch.object(releases.subprocess,"check_output",side_effect=AssertionError):
            for name in ("NewTitle-Win64-Shipping.exe","newtitle-wingdk-shipping.exe","New Game.exe"):
                self.assertTrue(op.matches({},Path(name),self.cache))
            for name in ("game-win64-shipping.exe","conansandbox-wingdk-shipping.exe","goweday.exe",
                         "commented-win64-shipping.exe","ignored.exe"):
                self.assertFalse(op.matches({},Path(name),self.cache))
        self.assertEqual(len(op.catalogue(self.cache)[1]),len(op.NAMES)+3)

    def test_corrupt_or_unrelated_catalogue_falls_back_offline(self):
        self.install(SOURCE+"\nCHECK_UE(newtitle)")
        path=self.dest/op.CAT_FILE
        data=json.loads(path.read_text())
        for text in ("{",json.dumps(dict(data,sha256="0"*64))):
            path.write_text(text)
            self.assertEqual(op.catalogue(self.cache)[1],op.NAMES)

    def test_rejected_update_never_changes_previous_pair(self):
        self.install()
        before=self.snapshot()
        for source in ("",SOURCE[:len(SOURCE)//2],SOURCE.replace("CHECK_UE","NEW_SYNTAX"),
                       SOURCE+'\nexeName == "../bad.exe"'):
            with self.assertRaises(ValueError):
                self.install(source)
            self.assertEqual(self.snapshot(),before)
        with self.assertRaises(ValueError):
            self.install(asset=dict(ASSET,sha="1"*64))
        self.assertEqual(self.snapshot(),before)

    def test_exchange_failure_preserves_both_files(self):
        self.install()
        before=self.snapshot()
        with patch.object(ctypes,"CDLL") as libc:
            libc.return_value.renameat2.return_value=-1
            with self.assertRaises(ValueError):
                self.install(SOURCE+"\nCHECK_UE(newtitle)")
        self.assertEqual(self.snapshot(),before)

    def test_legacy_migration_is_local_and_idempotent(self):
        self.install()
        file=self.dest/op.CAT_FILE
        file.unlink()
        with patch.object(op,"BUNDLED_SHA",SHA):
            op.bootstrap(self.cache)
            identity=file.stat().st_ino
            op.bootstrap(self.cache)
            self.assertEqual(identity,file.stat().st_ino)
            self.assertEqual(op.catalogue(self.cache)[0]["sha256"],SHA)
