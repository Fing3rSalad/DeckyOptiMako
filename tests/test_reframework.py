import hashlib
import sys
import tempfile
import types
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"py_modules"))
sys.modules.setdefault("decky",types.SimpleNamespace())
from multifg import games, releases, reframework as ref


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
        games.opti_cache.seal(self.bundle)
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


    def runtime(self):
        cache=self.root/"_storage_"
        cache.mkdir(exist_ok=True)
        for name in ("d3d12.dll","ReShade64.dll"):
            (cache/name).write_bytes((self.root/name).read_bytes())
        for name in ("plugins","autorun","fonts"):
            (self.root/"reframework"/name).mkdir(parents=True,exist_ok=True)
        (self.root/"re2_framework_log.txt").write_text("[REFramework] Copying DLL file: nvngx_dlss.dll")
        (self.root/"ref_ui.ini").write_text("[Window][REFramework [version]]")
        (self.root/ref.CONFIG).write_text("REFrameworkConfig_MenuOpen=false\nREFrameworkConfig_MenuKey_V2=45")
        for parent in (self.root,cache):
            (parent/"nvngx_dlss.dll").write_bytes(b"native")
        return cache

    def test_runtime_cleanup(self):
        old=self.deploy()
        self.runtime()
        self.deploy(old,False)
        self.assertEqual(sorted(p.name for p in self.root.iterdir()),["MonsterHunterRise.exe","nvngx_dlss.dll"])
        self.assertEqual(len(list((self.bundle.parent/"recovery").glob("*/re2_fw_config.txt"))),1)

    def test_only_settings_persist(self):
        old=self.deploy()
        self.runtime()
        (self.root/"OptiScaler/fakenvapi.log").write_bytes(b"log")
        (self.root/"OptiScaler.log").write_bytes(b"OptiScaler log")
        settings={name:(self.root/name).read_bytes() for name in (ref.CONFIG,"ref_ui.ini")}
        self.deploy(old,False)
        backup=next((self.bundle.parent/"recovery").iterdir())
        self.assertEqual({p.relative_to(backup).as_posix():p.read_bytes()
                          for p in backup.rglob("*") if p.is_file()},
                         {**settings,".optimako-recovery":ref.RISE.encode()})
        self.assertFalse((self.root/"OptiScaler.log").exists())

    def test_logs_alone_do_not_rotate_or_copy(self):
        old=self.deploy()
        self.runtime()
        self.deploy(old,False)
        base=self.bundle.parent/"recovery"
        last=next(base.iterdir())
        old=self.deploy()
        (self.root/"re2_framework_log.txt").write_text("[REFramework] loaded")
        (self.root/"OptiScaler/fakenvapi.log").write_bytes(b"log")
        with patch.object(games.cleanup.shutil,"copy2",side_effect=AssertionError("unexpected copy")):
            self.deploy(old,False)
        self.assertEqual(list(base.iterdir()),[last])
        self.assertTrue((last/ref.CONFIG).is_file())

    def test_modified_ini_kept_without_dll(self):
        ini=self.bundle/"OptiScaler/fakenvapi.ini"
        ini.write_text("default")
        (self.bundle/games.opti_cache.MANIFEST).unlink()
        games.opti_cache.seal(self.bundle)
        old=self.deploy()
        (self.root/"OptiScaler/fakenvapi.ini").write_text("custom")
        self.deploy(old,False)
        backup=next((self.bundle.parent/"recovery").iterdir())
        self.assertEqual((backup/"OptiScaler/fakenvapi.ini").read_text(),"custom")
        self.assertFalse(list(backup.rglob("*.dll")))

    def test_personal_mods(self):
        (self.root/"ref_ui.ini").write_text("my settings")
        old=self.deploy()
        cache=self.runtime()
        (cache/"ReShade64.dll").write_bytes(b"personal")
        mod=self.root/"reframework/autorun/custom.lua"
        mod.write_bytes(b"mine")
        self.deploy(old,False)
        self.assertTrue((self.root/"ref_ui.ini").exists())
        self.assertEqual(mod.read_bytes(),b"mine")
        self.assertEqual((cache/"ReShade64.dll").read_bytes(),b"personal")
        self.assertFalse((cache/"d3d12.dll").exists())

    def test_preexisting_storage(self):
        cache=self.root/"_storage_"
        cache.mkdir()
        (cache/"d3d12.dll").write_bytes(b"proxy")
        old=self.deploy()
        self.runtime()
        self.deploy(old,False)
        self.assertEqual((cache/"d3d12.dll").read_bytes(),b"proxy")

    def test_runtime_failure_rolls_back(self):
        old=self.deploy()
        self.runtime()
        def fail(info):
            raise OSError("disk full")
        def snapshot():
            return {p.relative_to(self.root):p.read_bytes() for p in self.root.rglob("*") if p.is_file()}
        before=snapshot()
        with self.assertRaises(OSError):
            games.deploy(self.game,self.bundle,old,False,commit=fail)
        self.assertEqual(snapshot(),before)

    def test_legacy_manifest_keeps_unattributed_files(self):
        old=self.deploy()
        old.pop("preexisting")
        self.runtime()
        self.deploy(old,False)
        self.assertTrue((self.root/"ref_ui.ini").is_file())

    def test_personal_ini_backed_up_outside_game(self):
        old=self.deploy()
        (self.root/"OptiScaler.ini").write_bytes(b"custom ini")
        (self.root/"OptiScaler/fakenvapi.log").write_bytes(b"log")
        self.deploy(old,False)
        backup=next((self.bundle.parent/"recovery").iterdir())
        self.assertEqual((backup/"OptiScaler.ini").read_bytes(),b"custom ini")
        self.assertFalse((backup/"OptiScaler/fakenvapi.log").exists())
        self.assertEqual([p.name for p in self.root.iterdir()],["MonsterHunterRise.exe"])

    def test_rotate_only_same_game_after_success(self):
        base=self.bundle.parent/"recovery"
        for name in ("1446780-abcdefgh","14467801-abcdefgh","1446780-personal"):
            (base/name).mkdir(parents=True)
            (base/name/"OptiScaler.ini").write_text("old")
        (base/"1446780-abcdefgh/re2_framework_log.txt").write_text("[REFramework] loaded")
        for value in ("one","two"):
            old=self.deploy()
            self.runtime()
            (self.root/"OptiScaler.ini").write_text(value)
            self.deploy(old,False)
            self.assertTrue((base/"14467801-abcdefgh").exists())
            self.assertTrue((base/"1446780-personal").exists())
            current=[p for p in base.iterdir() if p.name not in ("14467801-abcdefgh","1446780-personal")]
            self.assertEqual(len(current),1)
            self.assertEqual((current[0]/"OptiScaler.ini").read_text(),value)

    def test_backup_rotation_leaves_personal_files_intact(self):
        old=self.deploy()
        self.runtime()
        self.deploy(old,False)
        backup=next((self.bundle.parent/"recovery").iterdir())
        personal=backup/"personal.lua"
        personal.write_text("custom")
        old=self.deploy()
        (self.root/"OptiScaler.ini").write_text("new preferences")
        self.deploy(old,False)
        self.assertEqual(personal.read_text(),"custom")

    def test_failed_or_empty_backup_keeps_last(self):
        base=self.bundle.parent/"recovery"
        old=self.deploy()
        self.runtime()
        self.deploy(old,False)
        last=next(base.iterdir())
        old=self.deploy()
        self.deploy(old,False)
        self.assertEqual(list(base.iterdir()),[last])
        old=self.deploy()
        self.runtime()
        with patch.object(games.cleanup.shutil,"copy2",side_effect=OSError("disk full")),self.assertRaises(OSError):
            self.deploy(old,False)
        self.assertEqual(list(base.iterdir()),[last])
        def fail(info):
            raise OSError("manifest")
        with self.assertRaises(OSError):
            games.deploy(self.game,self.bundle,old,False,commit=fail)
        self.assertEqual(list(base.iterdir()),[last])
        self.assertTrue((last/"re2_fw_config.txt").exists())

    def test_restore_preferences_with_current_template(self):
        template=self.bundle/"OptiScaler.ini"
        required="Dx11Upscaler=fsr31_12\nUpscalerIndex=0\nOptiDllPath=OptiScaler\nFsr4Update=true\nFsr4ForceEnableInt8=3\nFGOutput=nofg\n"
        template.write_text(template.read_text()+required+"[DLSS]\nPreset=auto\n[DLSSD]\nPreset=auto\n")
        (self.bundle/games.opti_cache.MANIFEST).unlink()
        games.opti_cache.seal(self.bundle)
        old=self.deploy()
        self.runtime()
        (self.root/ref.CONFIG).write_text("REFrameworkConfig_MenuOpen=true\nREFrameworkConfig_MenuKey_V2=46\nGraphics_UltrawideFix=false\nGraphics_Ultrawide16x10Mode=true\nCamera_FOV=94\n")
        saved="Dxgi=false\nRestoreComputeSignature=false\nLoadReshade=false\nDx12Upscaler=xess\n"
        saved+="".join(k+"=wrong\n" for k in releases.REQUIRED)
        saved+="[DLSS]\nPreset=one\n[DLSSD]\nPreset=two\nStale=1\n"
        (self.root/"OptiScaler.ini").write_text(saved)
        self.deploy(old,False)
        template.write_text(template.read_text()+"NewSetting=new\n")
        (self.bundle/games.opti_cache.MANIFEST).unlink()
        games.opti_cache.seal(self.bundle)
        for _ in range(2):
            old=self.deploy()
            ini=(self.root/"OptiScaler.ini").read_text()
            self.assertIn(required,ini)
            for pair in ("Dxgi=auto","LoadReshade=true","RestoreComputeSignature=true","Dx12Upscaler=fsr31",
                         "[DLSS]\nPreset=one","[DLSSD]\nPreset=two","NewSetting=new"):
                self.assertIn(pair,ini)
            self.assertNotIn("Stale=",ini)
            cfg=(self.root/ref.CONFIG).read_text()
            for pair in ("Graphics_UltrawideFix=true","Graphics_Ultrawide16x10Mode=false",
                         "REFrameworkConfig_MenuOpen=false","Camera_FOV=94","REFrameworkConfig_MenuKey_V2=46"):
                self.assertIn(pair,cfg)
            self.assertEqual(cfg.count("Graphics_UltrawideFix="),1)
            self.assertIn("[Window][REFramework",(self.root/"ref_ui.ini").read_text())
            self.deploy(old,False)

    def test_live_config_and_foreign_backups(self):
        old=self.deploy()
        self.runtime()
        self.deploy(old,False)
        (self.root/ref.CONFIG).write_text("mine")
        (self.root/"ref_ui.ini").write_text("personal")
        old=self.deploy()
        self.assertEqual((self.root/ref.CONFIG).read_text(),"mine")
        self.assertEqual((self.root/"ref_ui.ini").read_text(),"personal")
        self.deploy(old,False)
        self.assertEqual((self.root/ref.CONFIG).read_text(),"mine")
        self.assertEqual((self.root/"ref_ui.ini").read_text(),"personal")

    def test_settings_isolated_by_game(self):
        old=self.deploy()
        self.runtime()
        self.deploy(old,False)
        self.game["appid"]="999"
        self.deploy()
        self.assertFalse((self.root/"ref_ui.ini").exists())
        self.assertIn("MenuKey_V2=121",(self.root/ref.CONFIG).read_text())

    def test_changed_again_after_restore(self):
        ini=self.bundle/"OptiScaler/fakenvapi.ini"
        ini.write_text("[fakenvapi]\nQuality=default\n")
        (self.bundle/games.opti_cache.MANIFEST).unlink()
        games.opti_cache.seal(self.bundle)
        for value in ("one","two"):
            old=self.deploy()
            (self.root/"OptiScaler/fakenvapi.ini").write_text("[fakenvapi]\nQuality="+value+"\n")
            self.deploy(old,False)
        self.deploy()
        self.assertIn("Quality=two",(self.root/"OptiScaler/fakenvapi.ini").read_text())

    def test_failed_reactivation_keeps_backup(self):
        old=self.deploy()
        self.runtime()
        self.deploy(old,False)
        backup=next((self.bundle.parent/"recovery").iterdir())
        before={p.name:p.read_bytes() for p in backup.iterdir()}
        def fail(info):
            raise OSError("manifest")
        with self.assertRaises(OSError):
            games.deploy(self.game,self.bundle,None,True,"d3d12.dll",commit=fail)
        self.assertEqual({p.name:p.read_bytes() for p in backup.iterdir()},before)
        self.assertFalse((self.root/ref.CONFIG).exists())
        self.assertFalse((self.root/"ref_ui.ini").exists())

    def test_invalid_archive_never_installs_binaries(self):
        old=self.deploy()
        self.runtime()
        self.deploy(old,False)
        backup=next((self.bundle.parent/"recovery").iterdir())
        (backup/ref.CONFIG).write_bytes(b"\xff\x00")
        (backup/"OptiScaler.ini").write_bytes(b"\xff\x00")
        (backup/"dxgi.dll").write_bytes(b"foreign")
        (backup/"other.lua").write_bytes(b"foreign")
        self.deploy()
        self.assertFalse((self.root/"other.lua").exists())
        self.assertFalse((self.root/"dxgi.dll").exists())
        self.assertIn("Graphics_UltrawideFix=true",(self.root/ref.CONFIG).read_text())
        self.assertIn("LoadReshade=true",(self.root/"OptiScaler.ini").read_text())

    def test_restore_windows_line_endings(self):
        old=self.deploy()
        self.runtime()
        layout=b"[Window][REFramework [version]]\r\nPos=50,50\r\n"
        (self.root/"ref_ui.ini").write_bytes(layout)
        (self.root/ref.CONFIG).write_bytes(b"REFrameworkConfig_MenuOpen=false\r\nREFrameworkConfig_MenuKey_V2=45\r\n")
        self.deploy(old,False)
        self.deploy()
        self.assertEqual((self.root/"ref_ui.ini").read_bytes(),layout)
        cfg=(self.root/ref.CONFIG).read_bytes()
        self.assertIn(b"MenuKey_V2=121\r\n",cfg)
        self.assertNotIn(b"\n",cfg.replace(b"\r\n",b""))

    def test_unfinished_backup_is_never_a_restore_source(self):
        cache=self.bundle.parent
        ini=self.root/"OptiScaler.ini"
        ini.write_text("; OptiScaler\nScale=1.2")
        with games.cleanup.archive(self.root,[ini.name],cache,ref.RISE) as previous:
            pass
        ini.write_text("; OptiScaler\nScale=1.4")
        copy=games.cleanup.shutil.copy2
        def interrupted(src,dst):
            copy(src,dst)
            self.assertEqual(games.cleanup.archives(cache,ref.RISE),[previous])
            raise OSError("interruption")
        with patch.object(games.cleanup.shutil,"copy2",interrupted),self.assertRaises(OSError):
            with games.cleanup.archive(self.root,[ini.name],cache,ref.RISE):
                self.fail("incomplete")
        self.assertEqual(games.cleanup.archives(cache,ref.RISE),[previous])

    def test_partial_backup_preserves_other_preferences(self):
        self.runtime_files = {"OptiScaler.ini":"sharpness","ref_ui.ini":"layout",
                              ref.CONFIG:"settings","OptiScaler/fakenvapi.ini":"aux"}
        for n,value in self.runtime_files.items():
            f=self.root/n
            f.parent.mkdir(exist_ok=True)
            f.write_text(value)
        cache=self.bundle.parent
        with games.cleanup.archive(self.root,list(self.runtime_files),cache,ref.RISE):
            pass
        (self.root/ref.CONFIG).write_text("changed")
        with games.cleanup.archive(self.root,[ref.CONFIG],cache,ref.RISE):
            pass
        archives=games.cleanup.archives(cache,ref.RISE)
        self.assertEqual(len(archives),1)
        for n,value in self.runtime_files.items():
            self.assertEqual((archives[0]/n).read_text(),"changed" if n==ref.CONFIG else value)

    def test_migrate_hotkeys(self):
        ini=self.root/"OptiScaler.ini"
        cfg=self.root/ref.CONFIG
        ini.write_bytes(b"ShortcutKey=0x79\r\nFGShortcutKey=auto\r\n")
        cfg.write_bytes(b"REFrameworkConfig_MenuKey_V2=45\r\n")
        self.assertTrue(ref.separate_keys(self.root))
        self.assertEqual(ini.read_bytes(),b"ShortcutKey=0x2D\r\nFGShortcutKey=auto\r\n")
        self.assertEqual(cfg.read_bytes(),b"REFrameworkConfig_MenuKey_V2=121\r\n")
        self.assertFalse(ref.separate_keys(self.root))
        cfg.write_text("REFrameworkConfig_MenuKey_V2=46")
        ini.write_text("ShortcutKey=auto")
        self.assertFalse(ref.separate_keys(self.root))
        self.assertEqual(cfg.read_text(),"REFrameworkConfig_MenuKey_V2=46")

    def test_shortcuts_after_reactivation(self):
        template=self.bundle/"OptiScaler.ini"
        template.write_text(template.read_text()+"ShortcutKey=auto\n")
        (self.bundle/games.opti_cache.MANIFEST).unlink()
        games.opti_cache.seal(self.bundle)
        old=self.deploy()
        self.assertIn("MenuKey_V2=121",(self.root/ref.CONFIG).read_text())
        self.runtime()
        ini=self.root/"OptiScaler.ini"
        ini.write_text(ini.read_text().replace("ShortcutKey=auto","ShortcutKey=0x79"))
        self.deploy(old,False)
        self.deploy()
        self.assertIn("ShortcutKey=0x2D",ini.read_text())
        self.assertIn("MenuKey_V2=121",(self.root/ref.CONFIG).read_text())

    def test_ref_release_and_digest(self):
        from multifg import daily
        tag="nightly-01500-"+"a"*40
        url=f"https://github.com/praydog/REFramework-nightly/releases/download/{tag}/REFramework.zip"
        asset=dict(name="REFramework.zip",browser_download_url=url,digest="sha256:"+"b"*64)
        release=dict(tag_name=tag,prerelease=True,assets=[asset])
        chosen=releases.select("ref",[release])
        self.assertEqual(chosen["version"],"r1500")
        self.assertEqual(daily.action("r999","r1500",False),"update")
        asset["digest"]=None
        with self.assertRaises(ValueError):
            releases.select("ref",[release])

    def test_lite_cache_reuse(self):
        support=self.root/"next"
        support.mkdir()
        (support/ref.amd.UPSCALER).write_bytes(b"future")
        with patch.object(releases.subprocess,"run",side_effect=AssertionError):
            releases.ensure_lite(support,self.bundle/"OptiScaler")
        ref.amd.verify_lite(support)

    def test_no_follow(self):
        old=self.deploy()
        outside=self.bundle.parent/"external"
        outside.mkdir()
        (outside/"d3d12.dll").write_bytes(b"proxy")
        try:
            (self.root/"_storage_").symlink_to(outside,target_is_directory=True)
        except OSError:
            self.skipTest("symlinks unavailable")
        self.deploy(old,False)
        self.assertTrue((outside/"d3d12.dll").exists())


class ProtonTests(unittest.TestCase):
    def test_proton_drive(self):
        from multifg.target import Target
        exe=Path("/home/user/steamapps/common/MonsterHunterRise/MonsterHunterRise.exe")
        with patch("multifg.target.subprocess.run") as ps:
            ps.return_value.stdout=r"S:\steamapps\common\MonsterHunterRise\MonsterHunterRise.exe"
            self.assertEqual(Target()._best_running_executable([exe]),exe)
