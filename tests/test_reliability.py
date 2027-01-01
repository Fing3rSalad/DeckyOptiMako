"""Regression tests for interrupted changes and restoration of launch options."""
import asyncio
import json
import sys
import tempfile
import types
import unittest
from pathlib import Path
from unittest.mock import patch

ROOT=Path(__file__).resolve().parents[1]
sys.path[:0]=[str(ROOT),str(ROOT/"py_modules")]
decky=sys.modules.setdefault("decky",types.SimpleNamespace())
with patch.multiple(decky,create=True,DECKY_USER_HOME=".",DECKY_PLUGIN_RUNTIME_DIR=".",
                    DECKY_PLUGIN_SETTINGS_DIR="."):
    import main
from multifg import games,shortcuts,steam_library
from main import records

def seal_fixture(root):
    (root/games.opti_cache.MANIFEST).unlink(missing_ok=True)
    games.opti_cache.seal(root)



class Reliability(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        home=self.home=Path(tmp.name)
        self.folder=home/"Game"
        self.folder.mkdir()
        (self.folder/"Game.exe").touch()
        self.game=dict(appid="45",name="Game",install_path=str(self.folder),install_found=True)
        self.bundle=home/"opti"
        (self.bundle/"OptiScaler").mkdir(parents=True)
        self.dll=self.bundle/"OptiScaler"/games.amd.UPSCALER
        self.dll.write_bytes(b"lite")
        (self.bundle/"dxgi.dll").write_bytes(b"proxy")
        (self.bundle/"version").write_text("0.9.5")
        (self.bundle/"OptiScaler.ini").write_text("Dx11Upscaler=auto")
        seal_fixture(self.bundle)
        self.runner=home/".local/bin/mako-launch"
        self.runner.parent.mkdir(parents=True)
        self.runner.touch()
        self.conf=home/".config/mako-render"
        self.conf.mkdir(parents=True)
        self.file=home/"settings/game-45.json"
        for mock in (patch.multiple(main,HOME=home,CACHE=home,SETTINGS=self.file.parent),
                     patch.object(main,"records",return_value={"45":self.game}),
                     patch.object(games.amd,"SHA412",games.amd.sha256_file(self.dll)),
                     patch.object(games.Target,"_best_running_executable",return_value=None)):
            mock.start()
            self.addCleanup(mock.stop)

    def apply(self,line="",opti=True,mako=False,hook="dxgi.dll"):
        return main.apply("45",line,opti,mako,2,"balanced",hook=hook)["launch"]

    def test_shader_only_profile_live_and_removal(self):
        plugin = main.Plugin()
        self.runner.with_name("mako-cli").touch()
        for lib in ("lib","lib32"):
            vk = self.home/".local"/lib/"vkbasalt/libvkbasalt.so"
            vk.parent.mkdir(parents=True)
            vk.touch()
        folder = self.home/".local/share/mako-render/vkbasalt-shaders"
        folder.mkdir(parents=True)
        for name in ("ReShade.fxh","FakeHDR.fx","Curves.fx"):
            (folder/name).touch()
        opts = games.tuning(dict(shaders=True,scalerOnly=True,shaderChain="makoHDRLook:makoCurves",
                                 shaderAA="smaa",shaderSharpen="dls"))
        shader_file = games.shaders.path(self.home,"45")
        with patch.object(games.subprocess,"run",return_value=types.SimpleNamespace(returncode=0)):
            base = "FOO=1 %command% -windowed"
            line = main.apply("45",base,False,True,2,"balanced",settings=opts)["launch"]
            self.assertIn(games.shaders.prefix(shader_file),line)
            self.assertTrue(asyncio.run(plugin.confirm_launch("45",line)))
            self.assertIn("effects = smaa:makoHDRLook:makoCurves:dls",shader_file.read_text())
            self.assertIn("dlsDenoise = 0.20",shader_file.read_text())
            conf = (self.conf/"optimako-45.toml").read_text()
            self.assertIn("frame_generation_provisioned = false",conf)
            self.assertIn("scaling_enabled = false",conf)
            live = dict(opts,shaderChain="makoCurves:makoHDRLook",shaderPower=155,refresh=60)
            with patch.object(games,"live_session",return_value={}):
                self.assertEqual(asyncio.run(plugin.live_mako("45",2,"balanced",live)),{})
                self.assertIn("error",asyncio.run(plugin.live_mako("45",2,"balanced",dict(live,shaders=False,scalerOnly=False))))
            self.assertIn("effects = smaa:makoCurves:makoHDRLook:dls",shader_file.read_text())
            self.assertIn("_484452506f776572_0 = 1.550",shader_file.read_text())
            self.assertEqual(json.loads(self.file.read_text())["settings"]["shaderPower"],155)
            with patch.object(games,"live_session",return_value={}):
                self.assertEqual(asyncio.run(plugin.live_mako("45",2,"balanced",dict(live,shaderIntensity=50))),{})
            self.assertIn("_484452506f776572_0 = 1.275",shader_file.read_text())
            remembered = dict(live,shaderChain="optiMakoCel",shaderIntensity=150,shaderIntensity_hdr=50)
            with patch.object(games,"live_session",return_value={}):
                self.assertEqual(asyncio.run(plugin.live_mako("45",2,"balanced",remembered)),{})
            saved = main.state("45")[1]["settings"]
            self.assertEqual((saved["shaderIntensity_hdr"],saved["shaderIntensity"]),(50,150))
            self.assertIn(f"_{b'Intensity'.hex()}_0 = 1.500",shader_file.read_text())
            self.assertIn("effects = smaa:optiMakoCel:dls",shader_file.read_text())
            self.assertEqual((self.conf/"optimako-45.toml").read_text(),conf)
            self.assertEqual(games.original_options("45",line+" -extra",json.loads(self.file.read_text()),self.home),base+" -extra")
            self.assertEqual(self.apply(line,opti=False),base)
            self.assertTrue(shader_file.exists())
            self.assertTrue(asyncio.run(plugin.confirm_launch("45",base)))
            self.assertFalse(shader_file.exists())

    def shader_fixture(self):
        self.runner.with_name("mako-cli").touch()
        for lib in ("lib","lib32"):
            vk = self.home/".local"/lib/"vkbasalt/libvkbasalt.so"
            vk.parent.mkdir(parents=True,exist_ok=True)
            vk.touch()
        return games.shaders.path(self.home,"45")

    @unittest.skipUnless(games.tomllib,"requires TOML parser")
    def test_reset_mako_after_steam_confirmation(self):
        plugin = main.Plugin()
        shader = self.shader_fixture()
        other = games.shaders.path(self.home,"46")
        other.write_bytes(b"personal")
        conf = self.conf/"optimako-45.toml"
        with patch.object(games.subprocess,"run",return_value=types.SimpleNamespace(returncode=0)):
            for scaler,shaders,only in [(True,False,True),(False,True,True),(True,True,False),(False,True,False)]:
                with self.subTest(scaler=scaler,shaders=shaders,only=only):
                    opts = games.tuning(dict(scaler=scaler,shaders=shaders,scalerOnly=only,
                                             sharpness=42,shaderChain="optiMakoCel"))
                    line = main.apply("45","-windowed",False,True,3,"quality",settings=opts)["launch"]
                    self.assertTrue(asyncio.run(plugin.confirm_launch("45",line)))
                    if only:  # Upgrade from beta11 without a stored file hash.
                        old = main.state("45")[1]
                        old.pop("shaderDigest",None)
                        self.file.write_text(json.dumps(old))
                    base = main.apply("45",line,False,False,2,"balanced",reset=True)["launch"]
                    self.assertEqual(base,"-windowed")
                    self.assertFalse(asyncio.run(plugin.confirm_launch("45",line)))
                    main.cleanup_disabled_mako()
                    self.assertIn("optimako-45",conf.read_text())
                    self.assertEqual(shader.exists(),shaders)
                    self.assertTrue(asyncio.run(plugin.confirm_launch("45",base)))
                    self.assertFalse(conf.exists())
                    self.assertFalse(shader.exists())
                    self.assertEqual(other.read_bytes(),b"personal")
                    saved = main.state("45")[1]
                    self.assertEqual(saved["settings"],games.tuning())
                    self.assertNotIn("makoBeforeReset",saved)
                    self.assertNotIn("shaderDigest",saved)

    @unittest.skipUnless(games.tomllib,"requires TOML parser")
    def test_reset_preserves_modified_shader_and_retries_protected_profile(self):
        plugin = main.Plugin()
        shader = self.shader_fixture()
        opts = games.tuning(dict(shaders=True,scalerOnly=True))
        with patch.object(games.subprocess,"run",return_value=types.SimpleNamespace(returncode=0)):
            line = main.apply("45","",False,True,3,"quality",settings=opts)["launch"]
            self.assertTrue(asyncio.run(plugin.confirm_launch("45",line)))
            conf = self.conf/"optimako-45.toml"
            before = conf.read_bytes()
            base = main.apply("45",line,False,False,2,"balanced",reset=True)["launch"]
            conf.write_bytes(before+b"custom = true\n")
            shader.write_bytes(shader.read_bytes()+b"# personal\n")
            self.assertTrue(asyncio.run(plugin.confirm_launch("45",base)))
            self.assertIn("optimako-45",conf.read_text())
            conf.write_bytes(before)
            main.cleanup_disabled_mako()
            self.assertFalse(conf.exists())
            self.assertTrue(shader.read_bytes().endswith(b"# personal\n"))

    def test_disable_shaders_keeps_framegen(self):
        plugin = main.Plugin()
        shader = self.shader_fixture()
        with patch.object(games.subprocess,"run",return_value=types.SimpleNamespace(returncode=0)):
            line = main.apply("45","",False,True,2,"balanced",settings={"shaders":True})["launch"]
            self.assertTrue(asyncio.run(plugin.confirm_launch("45",line)))
            base = self.apply(line,False,True)
            self.assertTrue(shader.exists())
            self.assertTrue(asyncio.run(plugin.confirm_launch("45",base)))
            self.assertFalse(shader.exists())
            self.assertNotIn("shaderDigest",main.state("45")[1])
            self.assertIn("optimako-45",(self.conf/"optimako-45.toml").read_text())

    def test_shader_layer_matches_running_process(self):
        host = self.home/"123"
        host.mkdir()
        (host/"maps").write_text("layer /usr/lib/vkbasalt/libvkbasalt.so\n")
        session = dict(pid=123,process_start_ticks=456)
        with patch.object(games,"process_ticks",return_value=456):
            self.assertTrue(main.diagnostics.shader_layer_loaded(session,self.home))
            self.assertIsNone(main.diagnostics.shader_layer_loaded(dict(session,process_start_ticks=457),self.home))
            (host/"maps").write_text("layer /usr/lib/libother.so\n")
            self.assertFalse(main.diagnostics.shader_layer_loaded(session,self.home))

    def test_bundled_cel_shading(self):
        opts = games.tuning(dict(shaderAA="smaa",shaderChain="optiMakoCel"))
        config = games.shaders.render(self.home,opts).decode()
        self.assertIn("effects = smaa:optiMakoCel\n",config)
        path = Path(json.loads(config.split("optiMakoCel = ")[1].splitlines()[0]))
        self.assertTrue(path.is_absolute() and path.is_file())
        self.assertEqual(path.name,"OptiMakoCel.fx")
        self.assertIn(f"_{b'Intensity'.hex()}_0 = 1.000",config)
        strong = games.shaders.render(self.home,dict(opts,shaderIntensity=150)).decode()
        self.assertIn(f"_{b'Intensity'.hex()}_0 = 1.500",strong)

    def test_shader_intensity(self):
        folder = self.home/".local/share/mako-render/vkbasalt-shaders"
        folder.mkdir(parents=True)
        for name in ("ReShade.fxh","Vibrance.fx","Curves.fx","Clarity.fx"):
            (folder/name).touch()
        opts = games.tuning(dict(shaderChain="makoCurves:makoVibrance:makoClarity",shaderIntensity=150,
                                 shaderContrast=24,shaderVibrance=-12,shaderClarity=18,
                                 shaderSharpen="cas",shaderSharpness=25))
        config = games.shaders.render(self.home,opts).decode()
        for uniform,value in [("Contrast","0.360"),("Vibrance","-0.180"),("Strength","0.270")]:
            self.assertIn(f"_{uniform.encode().hex()}_0 = {value}",config)
        self.assertIn("casSharpness = 0.38",config)

    def test_legacy_cel_shading(self):
        folder = self.home/".local/share/mako-render/vkbasalt-shaders"
        folder.mkdir(parents=True)
        for name in ("ReShade.fxh","Vibrance.fx","Cartoon.fx"):
            (folder/name).touch()
        opts = games.tuning(dict(shaderAA="fxaa",shaderChain="makoVibrance:makoCartoon",shaderVibrance=18))
        config = games.shaders.render(self.home,opts).decode()
        self.assertIn("effects = fxaa:makoVibrance:makoCartoon",config)
        for uniform,value in [("Power","1.150"),("EdgeSlope","1.000")]:
            self.assertIn(f"makoShader_{b'makoCartoon'.hex()}_{uniform.encode().hex()}_0 = {value}",config)

    def test_shader_validation(self):
        for invalid in [dict(shaderIntensity=49),dict(shaderIntensity=151),
                        dict(shaderIntensity_hdr=151),dict(shaderIntensity_cel=True),
                        dict(shaderPower=801),dict(shaderAA="cas"),dict(shaderSharpness=True),
                        dict(shaderChain="makoCurves:makoCurves"),dict(shaderChain="../x.fx"),
                        dict(shaderChain="makoClarity\neffects = cas"),dict(shaderContrast=-101)]:
            with self.assertRaises(ValueError):
                games.tuning(invalid)
        for base in ("MANGOHUD=1 %command%","ENABLE_VKBASALT=1 %command%","mangohud %command%"):
            with self.assertRaises(ValueError):
                games.options(base,"45",self.runner,False,True,shader_config=self.conf/"test.conf")

    def test_scaler_switch_and_cleanup(self):
        plugin = main.Plugin()
        self.runner.with_name("mako-cli").touch()
        conf = self.conf/"optimako-45.toml"
        settings = dict(scaler=True, scalerOnly=True, scaleTenths=12, sharpness=0, smaa=True,
                        supersampling=True, realFps=48, cap=42, reserve=5)
        with patch.object(games.subprocess,"run",return_value=types.SimpleNamespace(returncode=0)):
            line = self.apply()
            self.assertTrue(asyncio.run(plugin.confirm_launch("45",line)))
            self.assertTrue((self.folder/"dxgi.dll").exists())
            line = main.apply("45",line,False,True,3,"balanced",settings=settings)["launch"]
            self.assertTrue(asyncio.run(plugin.confirm_launch("45",line)))
            self.assertFalse((self.folder/"dxgi.dll").exists())
            self.assertNotIn("WINEDLLOVERRIDES",line)
            self.assertIn("MAKO_PROFILE=optimako-45 ",line)
            def rendered():
                return games.tomllib.loads(conf.read_text())["profile"][-1]
            p = rendered()
            for k,v in dict(scaling_enabled=True, scaling_method="mako", scaling_anti_aliasing=True,
                    scaling_factor=1.2, scaling_sharpness=0.0, scaling_supersampling=True,
                    frame_generation_provisioned=False, frame_generation_enabled=False,
                    base_fps_cap=0, gpu_headroom_percent=0, partitioned_real_fps=0).items():
                self.assertEqual(p[k],v,k)
            self.assertEqual(main.state("45")[1]["settings"]["realFps"],48)
            self.assertEqual(asyncio.run(plugin.sync_partition("45",60)),"skip")
            with self.assertRaises(ValueError):
                main.apply("45",line,True,True,3,"balanced",settings=settings)
            self.assertEqual(rendered(),p)
            settings.update(scalerOnly=False)
            self.assertEqual(main.apply("45",line,False,True,3,"balanced",settings=settings)["launch"],line)
            self.assertTrue(rendered()["frame_generation_provisioned"])
            self.assertTrue(rendered()["frame_generation_enabled"])
            self.assertTrue(rendered()["scaling_enabled"])
            self.assertEqual(rendered()["partitioned_real_fps"],48)
            base = self.apply(line,False,False)
            self.assertTrue(asyncio.run(plugin.confirm_launch("45",base)))
            self.assertFalse(conf.exists())

    def test_live_scaler_without_frame_generation(self):
        opts = games.tuning(dict(scaler=True,scalerOnly=True))
        data = dict(mako=True,settings=opts)
        base = dict(pid=42,state_revision=1,frame_generation_active=False)
        current = dict(base,state_revision=2,spatial_scaling=dict(active=True,anti_aliasing_active=True),
                       applied=dict(scaling_anti_aliasing=True,scaling_sharpness=0.55,frame_generation_enabled=False))
        with (patch.object(main,"state",return_value=(self.file,data)), patch.object(main,"save_profile") as save,
              patch.object(main.asyncio,"sleep"), patch.object(games,"live_session",side_effect=[base,base,current])):
            plugin = main.Plugin()
            refused = asyncio.run(plugin.live_mako("45",2,"balanced",dict(opts,scalerOnly=False)))
            self.assertIn("error",refused)
            save.assert_not_called()
            result = asyncio.run(plugin.live_mako("45",2,"balanced",dict(opts,smaa=True,sharpness=55)))
            self.assertTrue(result["spatial"]["smaa"])
            self.assertNotIn("message",result)
            save.assert_called_once()

    def test_live_smaa_waits_for_actual_spatial_pass_with_framegen(self):
        for enabled,settles in ((True,True),(False,True),(True,False)):
            opts = games.tuning(dict(scaler=True,smaa=not enabled,realFps=72))
            data = dict(mako=True,settings=opts,factor=2,mode="balanced")
            base = dict(pid=42,state_revision=1,frame_generation_active=True)
            early = dict(base,state_revision=2,pending=dict(spatial_private=True),
                         spatial_scaling=dict(active=True,anti_aliasing_active=not enabled),
                         applied=dict(scaling_anti_aliasing=enabled,scaling_sharpness=0.800000012))
            waiting = dict(early,pending={})
            final = dict(waiting,spatial_scaling=dict(active=True,anti_aliasing_active=enabled))
            reports = [base,early,waiting]+[final if settles else waiting]*25
            with (patch.object(main,"state",return_value=(self.file,data)), patch.object(main,"save_profile"),
                  patch.object(main.asyncio,"sleep"), patch.object(games,"live_session",side_effect=reports)):
                result=asyncio.run(main.Plugin().live_mako("45",2,"balanced",dict(opts,smaa=enabled)))
                self.assertEqual(result["spatial"]["smaa"],enabled if settles else not enabled)
                self.assertEqual("message" in result,not settles)

    def test_closed_game_scaling_defaults_and_legacy_profiles(self):
        for values, expected in [
                ({},(2.0,False)), (dict(supersampling=True),(2.0,True)),
                (dict(autoScale=True,scaleTenths=15,supersampling=True),(2.0,False)),
                (dict(scaleTenths=13,supersampling=True),(1.3,True)),
                (dict(autoScale=False,scaleTenths=10),(1.0,False))]:
            opts = games.tuning(dict(scaler=True,**values))
            self.assertEqual(games.scaling_options(opts),expected)
            section = games.profile_section("optimako-45",2,"balanced",opts)
            self.assertIn(f"scaling_factor = {expected[0]:.1f}",section)
            self.assertIn(f"scaling_supersampling = {str(expected[1]).lower()}",section)
            for k,v in values.items():
                self.assertEqual(opts[k],v)

    def test_live_resolution_locked_even_without_session_requirement(self):
        for solo in (False,True):
            opts = games.tuning(dict(scaler=True,scalerOnly=solo,fp16=False))
            data = dict(mako=True,settings=opts,factor=2,mode="balanced")
            session = dict(pid=42,process_start_ticks=12,frame_generation_active=not solo)
            with (patch.object(main,"state",return_value=(self.file,data)), patch.object(main,"save_profile") as save,
                  patch.object(games,"live_session",return_value=session), patch.object(games,"profile") as write):
                for delta in (dict(autoScale=True),dict(scaleTenths=10),dict(supersampling=True),
                              dict(scaler=False,scalerOnly=False),dict(scalerOnly=not solo)):
                    for require in (True,False):
                        result = asyncio.run(main.Plugin().live_mako("45",2,"balanced",dict(opts,**delta),require))
                        self.assertIn("error",result)
                save.assert_not_called()
                write.assert_not_called()

    def test_legacy_scaler_live_edit_preserves_factor_and_fg(self):
        self.runner.with_name("mako-cli").touch()
        with (patch.object(games.subprocess,"run",return_value=types.SimpleNamespace(returncode=0)),
              patch.object(main.asyncio,"sleep")):
            for auto in (False,True):
                self.check_legacy_scaler(auto)

    def check_legacy_scaler(self,auto):
        conf = games.game_config(self.home,"45")
        conf.unlink(missing_ok=True)
        opts = games.tuning(dict(scaler=True,fp16=False,autoScale=auto,scaleTenths=13,
                                 supersampling=True,realFps=72))
        data = dict(mako=True,original="",written="",privateToml=True,settings=opts,factor=2,mode="balanced")
        main.save_profile(self.file,data,"45",expected=games._identity(self.file))
        before = conf.read_text()
        base = dict(pid=42,context=1,process_start_ticks=10,state_revision=1,frame_generation_active=True)
        current = dict(base,state_revision=2,spatial_scaling=dict(active=True,anti_aliasing_active=True),
                       applied=dict(scaling_anti_aliasing=True,scaling_sharpness=0.55,frame_generation_enabled=True))
        new = dict(opts,smaa=True,sharpness=55)
        with (patch.object(games,"live_session",side_effect=[base,current]),
              patch.object(games,"profile",wraps=games.profile) as write):
            result = asyncio.run(main.Plugin().live_mako("45",2,"balanced",new))
            self.assertTrue(result["spatial"]["smaa"])
            write.assert_called_once()
            self.assertEqual(write.call_args.args[2],2)
        self.assertEqual(conf.read_text(),before.replace("scaling_sharpness = 0.80","scaling_sharpness = 0.55")
                         .replace("scaling_anti_aliasing = false","scaling_anti_aliasing = true"))
        saved = json.loads(self.file.read_text())
        self.assertEqual(saved["settings"],new)
        self.assertEqual(saved["tomlDigest"],games.amd.sha256_file(conf))

    def test_scaler_settings_and_runtime(self):
        for invalid in [dict(autoScale=1),dict(scaleTenths=9),dict(scaleTenths=21),dict(scaleTenths=15.0),
                        dict(sharpness=-1),dict(sharpness=101),dict(smaa=1),dict(scalerOnly=True)]:
            with self.assertRaises(ValueError):
                games.tuning(invalid)
        data = dict(mako=True,settings=dict(scaler=True,scalerOnly=True,smaa=True))
        spatial = dict(active=True,source_width=1280,source_height=800,presentation_width=1920,
                       presentation_height=1200,anti_aliasing_active=False)
        session = dict(spatial_scaling=spatial,frame_generation_unavailable=True)
        with patch.object(games,"live_session",return_value=session):
            check = main.diagnostics.inspect(self.home,self.home,"45",data,True)
            self.assertIn("MAKO",check["loaded"])
            self.assertEqual(check["spatial"],dict(active=True,resolution="1280×800 → 1920×1200",smaa=False))

    def test_mako_display_name_and_existing_profiles(self):
        self.game["name"]="Étoile 'Ω'"
        self.runner.with_name("mako-cli").touch()
        with patch.object(games.subprocess,"run",return_value=types.SimpleNamespace(returncode=0)):
            line=self.apply(opti=False,mako=True)
        self.assertIn("MAKO_PROFILE=optimako-45 ",line)
        # Legacy global profiles still receive labels on startup.
        (self.conf/"conf.toml").write_bytes((self.conf/"optimako-45.toml").read_bytes())
        main.sync_mako_labels()
        meta=self.conf/"profile-metadata.json"
        label="OptiMako - Étoile 'Ω' (45)"
        self.assertEqual(json.loads(meta.read_bytes())["profiles"]["optimako-45"]["display_name"],label)
        conf=self.conf/"conf.toml"
        before=conf.read_bytes(),self.file.read_bytes()
        doc={"version":1,"profiles":{"optimako-45":{"display_name":"optimako-45","captured_processes":["foo"]},
                                    "other":{"display_name":"Custom"}}}
        meta.write_text(json.dumps(doc))
        main.sync_mako_labels()
        doc["profiles"]["optimako-45"]["display_name"]=label
        self.assertEqual(json.loads(meta.read_bytes()),doc)
        self.assertEqual((conf.read_bytes(),self.file.read_bytes()),before)
        with patch.object(games,"atomic_write") as write:
            main.sync_mako_labels()
            write.assert_not_called()

    def test_mako_labels_retained_profile_without_reenabling_shortcut(self):
        key="optimako-2208266242"
        conf=self.conf/"conf.toml"
        conf.write_text(f'[[profile]]\nname = "{key}"\n')
        saved=self.file.with_name("game-2208266242.json")
        saved.parent.mkdir(exist_ok=True)
        saved.write_text(json.dumps(dict(name="Super Mario Galaxy 2",mako=False,original="",written="")))
        meta=self.conf/"profile-metadata.json"
        meta.write_text(json.dumps({"version":1,"profiles":{key:{"display_name":key,"kind":"manual"}}}))
        before=conf.read_bytes(),saved.read_bytes()
        main.sync_mako_labels()
        self.assertEqual(json.loads(meta.read_bytes())["profiles"][key]["display_name"],
                         "OptiMako - Super Mario Galaxy 2 (2208266242)")
        self.assertEqual((conf.read_bytes(),saved.read_bytes()),before)

    def test_mako_preserves_custom_and_unknown_metadata(self):
        meta=self.conf/"profile-metadata.json"
        for raw in (b'{"version":1,"profiles":{"optimako-45":{"display_name":"Custom"}}}',
                    b'{"version":2,"profiles":{}}',b'{'):
            meta.write_bytes(raw)
            with patch.object(main.decky,"logger",create=True):
                main.sync_mako_labels({"45":"Game"})
            self.assertEqual(meta.read_bytes(),raw)

    @unittest.skipUnless(games.tomllib,"requires TOML parser")
    def test_prune_mako_after_confirmation_and_recreate(self):
        self.runner.with_name("mako-cli").touch()
        plugin=main.Plugin()
        conf=self.conf/"optimako-45.toml"
        meta=self.conf/"profile-metadata.json"
        with patch.object(games.subprocess,"run",return_value=types.SimpleNamespace(returncode=0)):
            line=self.apply(opti=False,mako=True)
            self.assertTrue(asyncio.run(plugin.confirm_launch("45",line)))
            original=conf.read_bytes()
            base=self.apply(line,False,False)
            main.cleanup_disabled_mako()
            self.assertFalse(asyncio.run(plugin.confirm_launch("45",line)))
            self.assertEqual(conf.read_bytes(),original)
            self.assertTrue(asyncio.run(plugin.confirm_launch("45",base)))
            self.assertFalse(conf.exists())
            self.assertFalse(meta.exists())
            self.assertFalse((self.conf/"conf.toml.optimako.bak").exists())
            self.assertFalse(main.state("45")[1]["mako"])
            self.assertEqual(self.apply(base,False,True),line)
            self.assertEqual(conf.read_bytes(),original)
            self.assertFalse(meta.exists())

    def beta17_fixture(self):
        self.runner.with_name("mako-cli").touch()
        opts = games.tuning(dict(scaler=True,scalerOnly=True))
        line = main.apply("45","--launcher-skip",False,True,2,"balanced",settings=opts)["launch"]
        self.assertTrue(asyncio.run(main.Plugin().confirm_launch("45",line)))
        data = main.state("45")[1]
        launcher = self.conf/"optimako-45.conf"
        self.assertEqual(data.pop("launcherDigest"),games.amd.sha256_file(launcher))
        self.file.write_text(json.dumps(data))
        conf = self.conf/"conf.toml"
        conf.write_text('version = 2\ncurrent_profile = "mako"\n[[profile]]\nname = "mako"\n'
                        +games.profile_section("optimako-45",2,"balanced",opts)
                        +games.profile_section("optimako-46",2,"balanced",opts))
        return line,launcher,conf

    @patch.object(games.subprocess,"run",return_value=types.SimpleNamespace(returncode=0))
    def test_beta17_reset_after_reapply_preserves_witness(self,_):
        line,launcher,conf = self.beta17_fixture()
        meta = self.conf/"profile-metadata.json"
        witness = {"display_name":"Personal"}
        meta.write_text(json.dumps({"version":1,"profiles":{"optimako-45":{"display_name":"OptiMako - Game (45)"},
                                                            "optimako-46":witness}}))
        other = self.conf/"optimako-46.conf"
        other.write_bytes(launcher.read_bytes())
        expected = games.without_profile(conf.read_text(),"optimako-45")
        plugin = main.Plugin()
        line = main.apply("45",line,False,True,3,"quality",hdr=True)["launch"]
        self.assertTrue(asyncio.run(plugin.confirm_launch("45",line)))
        base = main.apply("45",line,False,False,2,"balanced",reset=True)["launch"]
        self.assertEqual(base,"--launcher-skip")
        self.assertFalse(asyncio.run(plugin.confirm_launch("45",line)))
        main.cleanup_disabled_mako()
        self.assertTrue(launcher.exists())
        self.assertIn("optimako-45",conf.read_text())
        with patch.object(games,"live_session",return_value={"pid":1}):
            self.assertTrue(asyncio.run(plugin.confirm_launch("45",base)))
        self.assertTrue(launcher.exists())
        self.assertIn("optimako-45",conf.read_text())
        main.cleanup_disabled_mako()
        self.assertFalse(launcher.exists())
        self.assertFalse((self.conf/"optimako-45.toml").exists())
        self.assertEqual(conf.read_text(),expected)
        self.assertEqual(json.loads(meta.read_bytes())["profiles"],{"optimako-46":witness})
        self.assertTrue(other.is_file())
        self.assertNotIn("launcherDigest",main.state("45")[1])
        self.assertNotIn("makoBeforeReset",main.state("45")[1])
        self.apply(base,False,True)
        self.assertTrue(launcher.exists())

    @patch.object(games.subprocess,"run",return_value=types.SimpleNamespace(returncode=0))
    def test_beta17_direct_reset_and_custom_global(self,_):
        line,launcher,conf = self.beta17_fixture()
        custom = conf.read_text().replace("scaling_sharpness = 0.80","scaling_sharpness = 0.31",1)
        conf.write_text(custom)
        base = main.apply("45",line,False,False,2,"balanced",reset=True)["launch"]
        self.assertTrue(asyncio.run(main.Plugin().confirm_launch("45",base)))
        self.assertFalse(launcher.exists())
        self.assertEqual(conf.read_text(),custom)

    @patch.object(games.subprocess,"run",return_value=types.SimpleNamespace(returncode=0))
    def test_beta17_custom_launcher_not_adopted(self,_):
        line,launcher,conf = self.beta17_fixture()
        custom = launcher.read_bytes()+b"# personal\n"
        launcher.write_bytes(custom)
        with self.assertRaises(ValueError):
            self.apply(line,False,True)
        base = main.apply("45",line,False,False,2,"balanced",reset=True)["launch"]
        self.assertTrue(asyncio.run(main.Plugin().confirm_launch("45",base)))
        self.assertEqual(launcher.read_bytes(),custom)
        self.assertNotIn("optimako-45",conf.read_text())

    @patch.object(games.subprocess,"run",return_value=types.SimpleNamespace(returncode=0))
    def test_launcher_edit_while_waiting_for_steam(self,_):
        self.runner.with_name("mako-cli").touch()
        line = self.apply("",False,True)
        plugin = main.Plugin()
        self.assertTrue(asyncio.run(plugin.confirm_launch("45",line)))
        launcher = self.conf/"optimako-45.conf"
        base = main.apply("45",line,False,False,2,"balanced",reset=True)["launch"]
        launcher.write_bytes(b"version=1\ndisable_hdr_exposure=0\n")
        self.assertTrue(asyncio.run(plugin.confirm_launch("45",base)))
        main.cleanup_disabled_mako()
        with self.assertRaises(ValueError):
            self.apply(base,False,True)
        self.assertEqual(launcher.read_bytes(),b"version=1\ndisable_hdr_exposure=0\n")

    @patch.object(games.subprocess,"run",return_value=types.SimpleNamespace(returncode=0))
    def test_beta17_direct_reset_and_metadata_protection(self,_):
        line,launcher,conf = self.beta17_fixture()
        meta = self.conf/"profile-metadata.json"
        meta.write_text(json.dumps({"version":1,"profiles":{"optimako-45":{"display_name":"Personal"}}}))
        base = main.apply("45",line,False,False,2,"balanced",reset=True)["launch"]
        self.assertTrue(asyncio.run(main.Plugin().confirm_launch("45",base)))
        self.assertFalse(launcher.exists())
        self.assertIn("optimako-45",conf.read_text())
        self.assertIn("Personal",meta.read_text())
        meta.unlink()
        main.cleanup_disabled_mako()
        self.assertNotIn("optimako-45",conf.read_text())
        self.assertIn("optimako-46",conf.read_text())

    def disabled_mako_fixture(self):
        self.runner.with_name("mako-cli").touch()
        self.file.parent.mkdir(exist_ok=True)
        self.file.write_text(json.dumps(dict(name="Game",mako=False,original="",written="",
                                             mode="balanced",factor=2,settings={})))
        conf=self.conf/"conf.toml"
        conf.write_text('version = 2\ncurrent_profile = "mako"\n[[profile]]\nname = "mako"\n'
                        +games.profile_section("optimako-45",2,"balanced",{})+'overlay = false\n')
        meta=self.conf/"profile-metadata.json"
        meta.write_text(json.dumps({"version":1,"profiles":{"optimako-45":{"display_name":"OptiMako - Game (45)"},
                                                            "other":{"display_name":"Personal"}}}))
        return conf,meta

    @unittest.skipUnless(games.tomllib,"requires TOML parser")
    def test_prune_mako_startup_protections(self):
        conf,meta=self.disabled_mako_fixture()
        original=conf.read_text()
        raw=meta.read_bytes()
        wrappers=self.conf/"profile-wrapper-settings.json"
        with patch.object(games.subprocess,"run",return_value=types.SimpleNamespace(returncode=0)) as validate:
            for text in (original.replace('current_profile = "mako"','current_profile = "optimako-45"'),
                         original.replace("multiplier = 2","multiplier = 3"),
                         original.replace("overlay = false","overlay = true"),
                         original+'custom = 1\n',original+'[profile.battery]\nmultiplier = 4\n'):
                conf.write_text(text)
                main.cleanup_disabled_mako()
                self.assertEqual(conf.read_text(),text)
                self.assertEqual(meta.read_bytes(),raw)
            conf.write_text(original)
            for custom in ({"display_name":"Custom"},{"kind":"process"},{"steam_app_id":"45"},
                           {"captured_processes":["Game.exe"]}):
                meta.write_text(json.dumps({"version":1,"profiles":{"optimako-45":custom}}))
                main.cleanup_disabled_mako()
            meta.write_bytes(raw)
            wrappers.write_text('{"version":1,"profiles":{"optimako-45":{"enable_zink":true}}}')
            main.cleanup_disabled_mako()
            wrappers.unlink()
            with patch.object(games,"live_session",return_value={"pid":1}):
                main.cleanup_disabled_mako()
            validate.assert_not_called()
            main.cleanup_disabled_mako()
            validate.assert_called_once()
            self.assertNotIn("optimako-45",conf.read_text())
            self.assertEqual(json.loads(meta.read_bytes())["profiles"],{"other":{"display_name":"Personal"}})
            main.cleanup_disabled_mako()
            validate.assert_called_once()

    @unittest.skipUnless(games.tomllib,"requires TOML parser")
    def test_prune_mako_concurrent_edit_and_rollback(self):
        conf,meta=self.disabled_mako_fixture()
        before=conf.read_bytes(),meta.read_bytes()
        def edit(*args,**kwargs):
            meta.write_bytes(before[1]+b" ")
            return types.SimpleNamespace(returncode=0)
        with patch.object(main.decky,"logger",create=True):
            with patch.object(games.subprocess,"run",side_effect=edit):
                main.cleanup_disabled_mako()
            self.assertEqual((conf.read_bytes(),meta.read_bytes()),(before[0],before[1]+b" "))
            write=games.atomic_write
            def fail(path,*args,**kwargs):
                if path==meta:
                    raise OSError("disk full")
                write(path,*args,**kwargs)
            with patch.object(games.subprocess,"run",return_value=types.SimpleNamespace(returncode=0)), \
                    patch.object(games,"atomic_write",side_effect=fail):
                main.cleanup_disabled_mako()
            self.assertEqual(conf.read_bytes(),before[0])
            self.assertFalse((self.conf/"conf.toml.optimako.bak").exists())

    def fail_manifest(self):
        real=games.atomic_write
        def write(path,data,**kwargs):
            if path==self.file:
                raise OSError("disk full")
            real(path,data,**kwargs)
        return patch.object(games,"atomic_write",side_effect=write)

    def test_elden_ring_auto_import_rollback_and_reset(self):
        from multifg import elden
        app=elden.APP
        (self.folder/"Game.exe").rename(self.folder/"eldenring.exe")
        self.game.update(appid=app,install_path=str(self.home))
        main.records.return_value[app]=self.game
        downloads=self.home/"Downloads"
        downloads.mkdir()
        releases=[elden.ARCHIVE]
        for name in releases+["ERSS-v6.2.1-Release.7z","ERSS-FG-v4.12-Release.7z"]:
            (downloads/name).write_bytes(b"fixture")
        self.assertEqual(list(elden.available(self.home)),releases)
        def extract(path,dest):
            dest.mkdir()
            (dest/"D3D12.dll").write_text(path.name)
        def apply(line,**kw):
            return main.apply(app,line,True,False,2,"balanced",**kw)["launch"]
        base="MANGOHUD=1 %command%"
        with self.assertRaises(ValueError):
            apply(base)
        with patch.object(elden,"extract",side_effect=extract):
            with self.assertRaises(ValueError):
                apply(base,erss="ERSS-v6.2.1-Release.7z")
            line=apply(base)
            installed=main.state(app)[1]["opti"]["erss"]
            self.assertTrue(elden.launcher_current(installed))
            self.assertIn("er_patcher_2.py",installed["hashes"])
            self.assertFalse(elden.launcher_current({"hashes":{"launch.py":installed["hashes"]["launch.py"]}}))
            self.assertIn("16:10 -- %command%",line)
            self.assertIn("WINEDLLOVERRIDES=winmm,d3d12=n,b",line)
            dll=self.folder/elden.DIR/"files/D3D12.dll"
            self.assertEqual(dll.read_text(),releases[0])
            line=apply(line,wide=False)
            self.assertIn("16:9 -- %command%",line)
            newer="ERSS-FG-v4.15.0-Release.7z"
            (downloads/newer).write_bytes(b"fixture")
            self.assertEqual(asyncio.run(main.Plugin().erss_archives(app)),[newer])
            line=apply(line)
            self.assertEqual(dll.read_text(),elden.ARCHIVE)
            with patch.object(main,"save_profile",side_effect=OSError),self.assertRaises(OSError):
                apply(line,erss=newer)
            self.assertEqual(dll.read_text(),elden.ARCHIVE)
            line=apply(line,erss=newer)
            self.assertEqual(dll.read_text(),newer)
            self.assertEqual(asyncio.run(main.Plugin().erss_archives(app)),[])
            with self.assertRaises(ValueError):
                apply(line,erss=elden.ARCHIVE)
            (downloads/newer).unlink()
            (downloads/elden.ARCHIVE).unlink()
            legacy=self.folder/elden.DIR/"dinput8.dll"
            legacy.write_bytes(b"beta6")
            file,data=main.state(app)
            old=data["opti"]["erss"]
            old["hashes"]["dinput8.dll"]=games.amd.sha256_file(legacy)
            self.assertFalse(elden.launcher_current(old))
            data["written"]=line.replace("winmm,d3d12","dinput8,d3d12")
            main.games.atomic_write(file,main.json.dumps(data).encode())
            self.assertEqual(apply(data["written"]),line)
            upgraded=main.state(app)[1]["opti"]["erss"]
            self.assertNotIn("dinput8.dll",upgraded["hashes"])
            self.assertTrue(elden.launcher_current(upgraded))
            self.assertFalse(legacy.exists())
            drive=self.home/".local/share/Steam/steamapps/compatdata/1245620/pfx/drive_c"
            targets=[drive/name for name in (elden.PIXIE,*elden.VC_LOGS)]
            targets[0].parent.mkdir(parents=True)
            for path in targets:
                path.write_bytes(b"fixture")
            keep=[drive/"optimako-vc-x64_other.log",targets[0].with_name("other")]
            for path in keep:
                path.touch()
            base_dir=self.home/".config/optimako/1245620"
            prefs=base_dir/"ERSS2/nested-ERSS-FG.toml"
            prefs.parent.mkdir(parents=True)
            prefs.write_text("settings")
            (prefs.parent/".quality-f1-v1").touch()
            recovery=base_dir/"recovery-abcd1234"
            recovery.mkdir()
            (recovery/"steam_appid.txt").write_text(app)
            (recovery/"OptiScaler.log").touch()
            (base_dir/"pre-vc-x64-abcd").mkdir()
            (base_dir/"ERSS").mkdir()
            (base_dir/"ERSS/nested-ERSS.log").touch()
            (base_dir/"ERSS/personal.txt").touch()
            conf=self.conf/"conf.toml"
            conf.write_text('[[profile]]\nname="other"\n[[profile]]\nname="optimako-1245620"\n')
            launcher=self.conf/"optimako-1245620.conf"
            launcher.touch()
            with patch.object(main,"save_profile",side_effect=OSError),self.assertRaises(OSError):
                main.apply(app,line,False,False,2,"balanced",reset=True)
            self.assertTrue(all(path.read_bytes()==b"fixture" for path in targets))
            self.assertTrue(prefs.exists() and recovery.exists() and launcher.exists() and dll.exists())
            self.assertIn(app,conf.read_text())
            self.assertEqual(main.apply(app,line,False,False,2,"balanced",reset=True)["launch"],base)
            self.assertFalse(any(path.exists() for path in targets))
            self.assertTrue(all(path.exists() for path in keep))
            self.assertTrue(launcher.exists())  # Untracked launcher is not ours to delete.
            self.assertFalse(any(p.exists() for p in (recovery,prefs.parent,base_dir/"ERSS/nested-ERSS.log",
                self.folder/"OptiScaler",self.folder/"OptiScaler.ini",self.folder/"dxgi.dll")))
            self.assertTrue((base_dir/"ERSS/personal.txt").exists())
            self.assertTrue((base_dir/"pre-vc-x64-abcd").exists())
            self.assertNotIn(app,conf.read_text())
            self.assertIn("other",conf.read_text())
            self.assertTrue(asyncio.run(main.Plugin().confirm_launch(app,base)))
            self.assertFalse(file.exists())
            self.assertTrue(launcher.exists())
            self.assertFalse((self.folder/elden.DIR).exists())
            self.assertTrue((self.folder/"eldenring.exe").exists())

    def test_elden_prefix_reset_external_library(self):
        from multifg import elden
        library=self.home/"SD Storage/steamapps"
        game={"install_path":str(library/"common/ELDEN RING")}
        drive=library/"compatdata/1245620/pfx/drive_c"
        drive.mkdir(parents=True)
        other=library/"compatdata/42/pfx/drive_c"
        other.mkdir(parents=True)
        for folder in (drive,other):
            (folder/elden.VC_LOGS[0]).touch()
        try:
            (drive/"users").symlink_to(other,target_is_directory=True)
        except OSError:
            self.skipTest("symlinks unavailable")
        protected=other/Path(elden.PIXIE).relative_to("users")
        protected.parent.mkdir(parents=True)
        protected.touch()
        with elden.reset_prefix(self.home,game):
            pass
        self.assertFalse((drive/elden.VC_LOGS[0]).exists())
        self.assertTrue((other/elden.VC_LOGS[0]).exists() and protected.exists())
        with elden.reset_prefix(self.home,game):
            pass

    def test_elden_interrupted_sessions_never_become_patch_targets(self):
        from multifg import external,elden_launch
        game=self.folder
        exe=game/"eldenring.exe"
        exe.write_bytes(b"MZ"+elden_launch.SIGNATURE)
        root=game/".optimako-offline-123abcde"
        root.mkdir()
        (root/"eldenring.exe").write_bytes(b"MZ"+bytes([235])+elden_launch.SIGNATURE[1:])
        (root/"OptiScaler.ini").touch()
        record=dict(self.game,appid="1245620",install_path=str(self.home),_executables=[root/"eldenring.exe",exe])
        self.assertFalse(external.scan(record,"",full=True)[0])
        self.assertTrue(external.scan(dict(record,appid="45"),"")[0])
        self.assertEqual(games.Target()._guess_patch_target(record),(game,exe))
        (game/"OptiScaler.ini").touch()
        self.assertTrue(external.scan(record,"")[0])
        (game/"OptiScaler.ini").unlink()
        exe.unlink()
        self.assertIsNone(games.Target()._guess_patch_target(record)[1])

    def test_elden_recover_only_owned_session_and_keep_logs(self):
        from multifg import elden_launch as launcher
        # Windows readlink returns the extended absolute path.
        game=Path("\\\\?\\"+str(self.folder)) if sys.platform=="win32" else self.folder
        root=game/".optimako-offline-abcdefgh"
        root.mkdir()
        (game/"OptiScaler").mkdir()
        (game/"OptiScaler/user").touch()
        try:
            (root/"OptiScaler").symlink_to(game/"OptiScaler",target_is_directory=True)
            (root/"D3D12.dll").symlink_to(game/".optimako-erss/files/D3D12.dll")
        except OSError:
            self.skipTest("symlinks unavailable")
        (root/"steam_appid.txt").write_text("1245620")
        (game/"eldenring.exe").write_bytes(launcher.SIGNATURE)
        (root/"eldenring.exe").write_bytes(b"custom")
        (root/"ERSS").mkdir()
        (root/"ERSS/ERSS.log").write_bytes(b"crash")
        launcher.recover(game,self.home)
        self.assertTrue(root.exists())
        (root/"eldenring.exe").unlink()
        launcher.copy_game(game/"eldenring.exe",root/"eldenring.exe",True)
        (root/"vkd3d-proton.cache").write_bytes(b"cache")
        (root/"unknown.dll").touch()
        launcher.recover(game,self.home)
        self.assertTrue(root.exists())
        (root/"unknown.dll").unlink()
        (game/"sd").mkdir()
        asset=game/"sd/sd.bdt"
        asset.write_bytes(b"audio")
        launcher.mirror(game/"sd",root/"sd","sd")
        if (root/"sd/sd.bdt").is_symlink():
            # Some Windows sandboxes forbid hard links. Check the fallback
            # is only being used when the filesystem actually rejects one.
            with self.assertRaises(OSError):
                (root/"sd/probe").hardlink_to(asset)
            self.assertEqual((root/"sd/sd.bdt").readlink(),asset)
        self.assertTrue(asset.samefile(root/"sd/sd.bdt"))
        launcher.recover(game,self.home)
        self.assertEqual(next(self.home.glob(".config/optimako/1245620/recovery-*/vkd3d-proton.cache")).read_bytes(),b"cache")
        self.assertEqual(asset.read_bytes(),b"audio")
        self.assertEqual(asset.stat().st_nlink,1)
        self.assertFalse(root.exists())
        self.assertTrue((game/"OptiScaler/user").is_file())
        self.assertEqual(next(self.home.glob(".config/optimako/1245620/recovery-*/ERSS/ERSS.log")).read_bytes(),b"crash")

    def test_elden_session_modes(self):
        from multifg import elden_launch as launcher
        for name in ("Data0.bhd","DLC.bhd","sd/sd_dlc02.bhd"):
            self.assertTrue(launcher.ASSET.fullmatch(name))
        self.assertFalse(launcher.ASSET.fullmatch("Data0.bdh"))
        game=Path("\\\\?\\"+str(self.folder)) if sys.platform=="win32" else self.folder
        (game/"eldenring.exe").write_bytes(b"game")
        (game/"dxgi.dll").write_bytes(b"opti")
        ini=b"[Log]\nLogToFile=auto\nLogLevel=2\n[Hooks]\nEarlyHooking=auto\n"
        (game/"OptiScaler.ini").write_bytes(ini)
        (game/"OptiScaler").mkdir()
        mod=game/".optimako-erss"
        payload=mod/"files"
        payload.mkdir(parents=True)
        (payload/"D3D12.dll").write_bytes(b"loader")
        (mod/"dinput8.dll").write_bytes(b"UAL")
        try:
            (mod/"probe").symlink_to(game/"dxgi.dll")
        except OSError:
            self.skipTest("symlinks unavailable")
        def inspect(cmd,cwd,env):
            self.assertFalse((cwd/"dxgi.dll").exists())
            self.assertEqual((cwd/"winmm.dll").read_bytes(),b"opti")
            for name in ("dinput8.dll","dinput8.ini","OptiScaler.asi"):
                self.assertFalse((cwd/name).exists())
            self.assertNotIn("PROTON_LOG",env)
            self.assertNotIn("PROTON_LOG_DIR",env)
            config=(cwd/"OptiScaler.ini").read_text()
            self.assertIn("LogLevel=4",config)
            self.assertIn("LogToFile=false",config)
            self.assertIn("EarlyHooking=auto",config)
            self.assertEqual((game/"OptiScaler.ini").read_bytes(),ini)
            self.assertEqual(env["WINEDLLOVERRIDES"],"winmm,d3d12=n,b")
            self.assertIsNotNone(launcher.session_files(cwd))
            toml=cwd/"ERSS2/ERSS-FG.toml"
            text=toml.read_text()
            self.assertIn('OverlayToggleKey = "F1"',text)
            self.assertIn('ScalingMode = "FSR3U"',text)
            self.assertIn("QualityMode = "+quality,text)
            toml.write_text(text.replace("QualityMode = 1","QualityMode = 3"))
            return launcher.subprocess.CompletedProcess(cmd,0)
        with patch.object(launcher.Path,"home",return_value=self.home), patch.object(
                launcher.subprocess,"run",side_effect=inspect), patch.dict(
                launcher.os.environ,PROTON_LOG="1",PROTON_LOG_DIR="old"), patch.object(launcher,"ensure_vc") as vc:
            (payload/"ERSS2/bin").mkdir(parents=True)
            (payload/"ERSS-FG.dll").touch()
            for quality in ("1","3"):
                launcher.run_offline(mod,["proton","eldenring.exe"],1,False)
                self.assertFalse(list(game.glob(".optimako-offline-*")))
            self.assertEqual(vc.call_count,2)

    def test_elden_existing_hdr(self):
        from multifg import elden_launch
        config=self.home/"ERSS-FG.toml"
        config.write_text('OverlayToggleKey = "Home"\n[Renderer]\nIsHDR = true\nScalingMode = "None"\n[FSR3U]\nQualityMode = 3\n')
        elden_launch.initial_settings(config)
        text=config.read_text()
        self.assertIn('OverlayToggleKey = "F1"',text)
        self.assertIn("IsHDR = true",text)
        self.assertIn('ScalingMode = "FSR3U"',text)
        self.assertIn("QualityMode = 1",text)
        self.assertNotIn("Home",text)

    def test_elden_versions(self):
        from multifg import elden
        folder=self.home/"Downloads"
        folder.mkdir()
        for version in ("4.14.2","4.14.10","5.0","4.14.01","4.1","4.15-beta"):
            (folder/f"ERSS-FG-v{version}-Release.7z").write_bytes(b"fixture")
        self.assertEqual(list(elden.available(self.home)),
                         [f"ERSS-FG-v{v}-Release.7z" for v in ("5.0","4.14.10","4.14.2")])

    def test_elden_solid_archives(self):
        import subprocess,shutil
        from multifg import elden
        if not shutil.which("7z"):
            self.skipTest("7z absent")
        for family,sub,loader in (("ERSS-FG","ERSS2","D3D12.dll"),):
            fixture=self.home/family
            (fixture/sub/"bin").mkdir(parents=True)
            for name in (loader,family+".dll",sub+"/bin/amd_fidelityfx_upscaler_dx12.dll","unrelated.exe"):
                (fixture/name).write_bytes(b"MZ"+name.encode())
            archive=self.home/elden.ARCHIVE
            subprocess.run(["7z","a","-phuutaiii","-ms=on",str(archive),"."],cwd=fixture,
                           stdout=subprocess.DEVNULL,check=True)
            target=self.folder/family
            with self.assertRaises(ValueError):
                elden.extract(archive,target)
            newer=archive.with_name("ERSS-FG-v4.15.1-Releases.7z")
            shutil.copyfile(archive,newer)
            elden.extract(newer,self.folder/"next")
            with patch.object(elden,"SHA256",games.amd.sha256_file(archive)):
                elden.extract(archive,target)
            self.assertEqual((target/"D3D12.dll").read_bytes(),b"MZ"+loader.encode())
            self.assertFalse((target/"unrelated.exe").exists())
            self.assertFalse((target/"DXGI.dll").exists())

    def test_er_patcher_2_fingerprint_and_source_protection(self):
        import hashlib
        from multifg import er_patcher_2 as fork
        data=b"MZ"*600000
        with patch.object(fork,"REFERENCE",hashlib.sha256(data.hex().encode("ascii")).hexdigest()):
            self.assertTrue(fork.reference_build(data))
            self.assertFalse(fork.reference_build(data+b"!"))
        exe=self.folder/"eldenring.exe"
        exe.write_bytes(fork.SIGNATURE)
        with self.assertRaises(FileExistsError):
            fork.copy_game(exe,exe,True)
        self.assertEqual(exe.read_bytes(),fork.SIGNATURE)

    def test_elden_wide_isolated_and_fail_closed(self):
        from multifg import elden_launch,elden
        source=self.folder/"eldenring.exe"
        copy=self.home/"copy"
        pattern=bytes.fromhex("74 4f 45 8b 94 cc")
        source.write_bytes(pattern)
        elden_launch.copy_game(source,copy,True)
        self.assertEqual(copy.read_bytes(),bytes([235])+pattern[1:])
        self.assertEqual(source.read_bytes(),pattern)
        copy.unlink()
        elden_launch.copy_game(source,copy,False)
        self.assertEqual(copy.read_bytes(),pattern)
        copy.unlink()
        source.write_bytes(pattern*2)
        elden_launch.copy_game(source,copy,True)
        self.assertEqual(copy.read_bytes(),pattern*2)
        with self.assertRaises(ValueError):
            elden_launch.launch(self.folder/elden.DIR,["proton","other.exe"],True)
        with self.assertRaises(ValueError):
            games.options("other %command%",elden.APP,None,True,False)
        with self.assertRaises(ValueError):
            main.apply("45","",True,False,2,"balanced",erss="invalid")
        file=self.home/"ERSS-v6.2.1-Release.7z"
        file.write_bytes(b"altered")
        with self.assertRaises(ValueError):
            elden.extract(file,self.folder)

    def test_unity_catalogue_and_per_game_settings(self):
        from multifg import unity_bridge as bridge
        expected = set("1190970 1326470 949230 2186680 1284190 3527290 1544360 2239710 2663530 1062090 1062520 2444750 2564520 2168680 2066020 1763250 4231820 2897610 3265060".split())
        self.assertEqual(set(bridge.PROFILES),expected)
        template=b"ForceTaa=auto\r\nUrpRenderScale=auto\r\n"
        for app,profile in bridge.PROFILES.items():
            with self.subTest(app=app):
                self.assertTrue(bridge.matches({"appid":int(app)}))
                self.assertFalse(bridge.matches({"appid":app,"native":True}))
                self.assertFalse(bridge.matches({"appid":app,"non_steam":True}))
                cfg=bridge.configure(template,profile)
                self.assertEqual(b"ForceTaa=true" in cfg,app in {"1062520","1062090","1284190","2168680","4231820"})
                if app=="1190970":
                    self.assertEqual(template,cfg)
        with self.assertRaises(ValueError):
            bridge.configure(b"",bridge.PROFILES["1062520"])

    def test_unity_dinkum_lego_and_house_flipper_share_cache(self):
        from zipfile import ZipFile
        from multifg import unity_bridge as bridge, diagnostics
        template=b"ForceTaa=auto\r\nUrpRenderScale=auto\r\n"
        archive=self.home/bridge.ARCHIVE
        with ZipFile(archive,"w") as z:
            z.writestr("UnityUpscalerBridge.asi",b"bridge")
            z.writestr("UnityUpscalerBridge.ini",template)
        patcher=self.setup_patcher()
        (self.folder/"ES2-Win64-Shipping.exe").unlink()
        self.game.pop("patcher")
        exe=self.folder/"Game.exe"
        with patch.object(bridge,"SHA",games.amd.sha256_file(archive)):
            for app,name in [("1062520","Dinkum"),("1544360","Builder's Journey"),("1190970","HouseFlipper2")]:
                exe=exe.rename(self.folder/(name+".exe"))
                self.game.update(appid=app,name=name)
                self.game["patcher"]=games.op.detect(self.game,[exe],self.home)
                profile=games.deploy(self.game,self.bundle,None,True)
                self.assertEqual(diagnostics.health(self.home,profile),("",False))
                self.assertEqual(patcher.exists(),app=="1544360")
                cfg=(self.folder/"OptiScaler"/bridge.INI).read_bytes()
                if app=="1062520":
                    self.assertIn(b"ForceTaa=true",cfg.splitlines())
                    self.assertIn(b"UrpRenderScale=0.75",cfg.splitlines())
                    self.assertTrue(bridge.live_ready(profile))
                else:
                    self.assertEqual(cfg,template)
                self.assertEqual(games.deploy(self.game,self.bundle,profile,True),profile)
                games.deploy(self.game,self.bundle,profile,False)
                self.assertFalse((self.folder/"OptiScaler"/bridge.ASI).exists())
                self.assertFalse(patcher.exists())

    def test_dinkum_live_scale_and_upgrade(self):
        from multifg import unity_bridge as bridge
        app="1062520"
        self.game.update(appid=app,name="Dinkum")
        (self.bundle/"OptiScaler.ini").write_text("[Plugins]\nLoadAsiPlugins=auto\n")
        seal_fixture(self.bundle)
        with patch.object(main,"records",return_value={app:self.game}):
            def apply(line="",scale=None):
                return main.apply(app,line,True,False,2,"balanced",urp_scale=scale)["launch"]
            line=apply()
            folder=self.folder/"OptiScaler"
            path=folder/bridge.INI
            log=folder/bridge.LOG
            log.write_text("UnityUpscalerBridge 0.5.2 loaded\n")
            file,data=main.state(app)
            data["opti"].pop("urpScale")
            # Reproduce a managed 1.0.3 binary and the log left by the running game.
            (folder/bridge.ASI).write_bytes(b"old")
            data["opti"]["hashes"][bridge.ASI]=games.amd.sha256_file(folder/bridge.ASI)
            main.games.atomic_write(file,main.json.dumps(data).encode())
            with self.assertRaises(ValueError):
                main.write_live_scale(app,60)
            apply(line,65)
            self.assertIn(b"UrpRenderScale=0.65",path.read_bytes())
            for value in (50,100,75,60):
                root,token=main.write_live_scale(app,value)
                self.assertEqual(root,folder)
                log.write_text(f"OptiMako scale {token} {value}\n")
                self.assertTrue(bridge.confirmed(root,token,value))
                self.assertEqual(main.state(app)[1]["urpScale"],value)
                self.assertEqual(path.read_bytes().count(b"; OptiMako "),1)
                self.assertIn(f"UrpRenderScale={value/100:.2f}",path.read_text())
            before=path.read_bytes()
            for bad in (49,52,105,True,"75",75.0):
                with self.assertRaises(ValueError):
                    main.write_live_scale(app,bad)
            apply(line)
            self.assertEqual(before,path.read_bytes())
            path.write_bytes(before+b"; custom")
            with self.assertRaises(ValueError):
                main.write_live_scale(app,80)
            self.assertEqual(main.state(app)[1]["urpScale"],60)

    def test_house_flipper_mako_only(self):
        self.game["appid"]="1190970"
        with patch.object(games.unity_bridge,"stage") as stage:
            games.deploy(self.game,self.bundle,None,False)
            stage.assert_not_called()

    def test_house_flipper_bridge(self):
        from zipfile import ZipFile
        from multifg import unity_bridge as bridge, diagnostics
        (self.folder/"Game.exe").rename(self.folder/"HouseFlipper2.exe")
        (self.bundle/"OptiScaler.ini").write_text("[Plugins]\nLoadAsiPlugins=auto\n")
        seal_fixture(self.bundle)
        def deploy(old, enable=True):
            return games.deploy(self.game,self.bundle,old,enable)
        with patch.object(bridge.subprocess,"run") as download:
            old=deploy(None)
            self.assertNotIn("unityBridge",old)
            self.game.update(appid="1190970",non_steam=True)
            self.assertFalse(bridge.matches(self.game))
            self.game["non_steam"]=False
            download.assert_not_called()
            with self.assertRaisesRegex(ValueError,"Empreinte"):
                deploy(old)
            self.assertEqual(diagnostics.health(self.home,old),("",False))
            fixture=self.home/"fixture.zip"
            with ZipFile(fixture,"w") as archive:
                archive.writestr("UnityUpscalerBridge.asi",b"plugin")
                archive.writestr("UnityUpscalerBridge.ini",b"settings")
                archive.writestr("LICENSE",b"ignored")
            download.side_effect=lambda args,**kwargs: Path(args[-2]).write_bytes(fixture.read_bytes())
            with patch.object(bridge,"SHA",games.amd.sha256_file(fixture)):
                current=deploy(old)
                support=self.folder/"OptiScaler"
                self.assertEqual(current["unityBridge"],bridge.VERSION)
                self.assertEqual((support/bridge.ASI).read_bytes(),b"plugin")
                self.assertFalse((support/"plugins/LICENSE").exists())
                ini=self.folder/"OptiScaler.ini"
                self.assertIn("LoadAsiPlugins=true",ini.read_text())
                self.assertEqual(deploy(current),current)
                ini.write_text("[Plugins]\nLoadAsiPlugins=false\n")
                self.assertTrue(diagnostics.health(self.home,current)[1])
                current=deploy(current)
                self.assertIn("LoadAsiPlugins=true",ini.read_text())
                (support/bridge.INI).unlink()
                current=deploy(current)
                self.assertTrue((support/bridge.INI).is_file())
                deploy(current,False)
                self.assertFalse((support/bridge.ASI).exists())
                self.assertFalse((support/bridge.INI).exists())
                self.assertEqual(download.call_count,2)

    def setup_patcher(self):
        from multifg import optipatcher as op
        exe=self.folder/"ES2-Win64-Shipping.exe"
        exe.touch()
        self.game["patcher"]=str(exe)
        (self.bundle/"OptiScaler.ini").write_text("[Plugins]\nLoadAsiPlugins=auto\n")
        seal_fixture(self.bundle)
        cache=self.home/"patcher"
        cache.mkdir()
        file=cache/op.FILE
        file.write_bytes(b"fixture")
        (cache/"version").write_text("2026-12-14 18:15:56\n"+games.amd.sha256_file(file))
        return self.folder/"OptiScaler"/op.REL

    def test_channel_roundtrip_preserves_patcher_and_preferences(self):
        patcher = self.setup_patcher()
        support = self.bundle/"OptiScaler"
        cfg = self.bundle/"OptiScaler.ini"
        live = self.folder/"OptiScaler.ini"
        fake = support/"fakenvapi.ini"
        stable = cfg.read_text()+"[FSR]\nFsr4Update=true\nExtra=auto\n[Menu]\nShortcutKey=45\n"
        nightly = cfg.read_text()+"[FSR]\nFsr4GpuSupport=4\nFsr4Model=3\nExtra=auto\n[Menu]\nShortcutKey=45\n"
        import shutil
        cfg.write_text(stable)
        fake.write_text("Test=auto\n")
        seal_fixture(self.bundle)
        other = self.home/"nightly"
        shutil.copytree(self.bundle,other)
        (other/"OptiScaler.ini").write_text(nightly)
        (other/"version").write_text("nightly-20261221-08d1e649")
        (other/"OptiScaler/fakenvapi.ini").unlink()
        (other/"OptiScaler/loader.dll").write_bytes(b"loader")
        seal_fixture(other)
        def select(channel):
            return main.apply("45",line,True,False,2,"balanced",channel=channel)["launch"]
        line=self.apply("--launcher-skip")
        live.write_text(live.read_text().replace("Extra=auto","Extra=stable").replace("Key=45","Key=50"))
        aux=self.folder/"OptiScaler/fakenvapi.ini"
        aux.write_text("Test=yes\n")
        log=self.folder/"fakenvapi.log"
        log.write_text("FakeNVAPI log")
        with self.assertRaises(ValueError):
            select("nightly")
        with patch.dict(games.DRIVERS,{},clear=True):
            with self.fail_manifest(),self.assertRaises(OSError):
                select("nightly")
            self.assertTrue(aux.exists() and log.exists() and patcher.exists())
            self.assertEqual(select("nightly"),line)
            self.assertFalse(aux.exists() or log.exists())
            self.assertTrue(patcher.exists())
            self.assertIn("Extra=auto",live.read_text())
            self.assertIn("ShortcutKey=50",live.read_text())
            self.assertNotIn("Fsr4Update",live.read_text())
            live.write_text(live.read_text().replace("Extra=auto","Extra=night").replace("Fsr4Model=3","Fsr4Model=7"))
            select("stable")
            self.assertEqual(aux.read_text(),"Test=yes\n")
            self.assertIn("Extra=stable",live.read_text())
            self.assertNotIn("Fsr4Model",live.read_text())
            self.assertFalse((self.folder/"OptiScaler/loader.dll").exists())
            select("nightly")
            self.assertIn("Extra=night",live.read_text())
            self.assertIn("Fsr4Model=3",live.read_text())
            self.assertEqual(self.apply(line,False),"--launcher-skip")
            self.assertFalse((self.folder/"OptiScaler").exists())
            self.assertEqual(main.state("45")[1]["channel"],"nightly")
            self.assertEqual(cfg.read_text(),stable)
            self.assertEqual((other/"OptiScaler.ini").read_text(),nightly)
            self.apply("--launcher-skip")
            self.assertIn("Fsr4Model=3",live.read_text())

    def test_failed_switch_keeps_current_bundle(self):
        def install(kind,asset,home,cache):
            (self.bundle/"version").write_text(asset["version"])
            seal_fixture(self.bundle)
        def fail(*args):
            raise OSError("offline")
        m=main.maintenance
        m.install("opti",dict(version="0.9.6"),self.home,self.home,"0.9.5",install)
        asset=dict(version="0.9.7")
        with self.assertRaises(OSError):
            m.install("opti",asset,self.home,self.home,"0.9.6",fail)
        self.assertEqual((self.bundle/"version").read_text(),"0.9.6")
        self.assertFalse((self.home/"previous-opti").exists())
        with self.assertRaises(ValueError):
            m.install("opti",dict(version="nightly-20261221-08d1e649"),self.home,self.home,"0.9.6",install)

    def test_migrate_legacy_nightly(self):
        import json
        old="nightly-20261220-08d1e649"
        current="nightly-20261221-08d1e649"
        (self.bundle/"version").write_text(old)
        seal_fixture(self.bundle)
        def installer(kind,asset,home,cache):
            (self.bundle/"version").write_text(asset["version"])
            seal_fixture(self.bundle)
        m=main.maintenance
        m.split_channels(self.home)
        self.assertEqual(main.versions()["opti"],"")
        self.assertEqual(main.versions()["nightly"],old)
        self.bundle=self.home/"nightly"
        self.legacy_snapshot("nightly",old)
        m.install("nightly",dict(version=current),self.home,self.home,old,installer)
        self.bundle.rename(self.home/"opti")
        (self.home/"previous-nightly").rename(self.home/"previous-opti")
        m.split_channels(self.home)
        m.split_channels(self.home)
        self.assertEqual(m.previous(self.home,"nightly"),old)
        self.assertEqual(m.previous(self.home,"opti"),"")
        self.assertEqual(main.releases.profile_channel({"opti":{"version":current}}),"nightly")
        self.assertEqual(main.releases.profile_channel({}),"stable")
        m.retire_snapshot(self.home,self.home,"nightly")
        self.assertFalse((self.home/"previous-nightly").exists())
        self.assertEqual(main.versions()["nightly"],current)
        path=self.home/"daily.json"
        path.write_text(json.dumps(dict(checked="2026-12-21",latest=dict(opti=current),notified=dict(opti=old))))
        check=main.daily.Daily(path)
        self.assertEqual(check.latest,{"nightly":current})
        self.assertEqual(check.notified,{"nightly":old})

    def test_nightly_source_and_daily(self):
        from multifg import releases,daily
        version="nightly-20261221-08d1e649"
        tag=version[:16]
        name="OptiScaler_v10.0.0-pre1_20261221_08d1e649.7z"
        url=f"https://github.com/{releases.NIGHTLY_REPO}/releases/download/{tag}/{name}"
        asset=dict(name=name,digest="sha256:"+"a"*64,browser_download_url=url)
        rel=dict(tag_name=tag,prerelease=True,assets=[asset])
        self.assertEqual(releases.select("nightly",[rel])["version"],version)
        asset["browser_download_url"]="https://example.com/"+name
        with self.assertRaises(ValueError):
            releases.select("nightly",[rel])
        self.assertEqual(daily.action("0.9.5",version,False),"unknown")
        last="nightly-20261220-08d1e649"
        check=daily.Daily(self.home/"daily.json")
        async def run():
            check.ensure(include_nightly=True)
            await check.task
        with patch.object(releases,"latest",side_effect=lambda key:dict(version=version if key=="nightly" else "1.0.0")) as latest:
            asyncio.run(run())
            latest.assert_any_call("nightly")
            self.assertEqual(check.claim({"nightly":last}),{"nightly":version})
            self.assertFalse(daily.Daily(check.path).claim({"nightly":last}))
            asyncio.run(run())
            self.assertEqual(latest.call_count,3)

    def test_nightly_config_and_bad_driver(self):
        from multifg import releases
        cfg=self.bundle/"OptiScaler.ini"
        cfg.write_text("[FrameGen]\nEnabled=auto\n[DLSS]\nEnabled=auto\n"+
                       "".join(k+"=auto\n" for k in releases.NIGHTLY_REQUIRED))
        releases.configure(self.bundle,True)
        self.assertIn("[FrameGen]\nEnabled=false\n[DLSS]\nEnabled=auto",cfg.read_text())
        self.assertIn("Dx11Upscaler=ffx_12",cfg.read_text())
        def invalid(args,**kw):
            Path(args[args.index("-o")+1]).write_bytes(b"bad")
        with patch.object(releases.subprocess,"run",side_effect=invalid), self.assertRaises(ValueError):
            releases.ensure_drivers(self.bundle,self.folder)

    def uninstalled(self):
        apps=self.home/".local/share/Steam/steamapps"
        root=apps/"common/Game"
        self.folder=root/"ES2/Binaries/Win64"
        self.folder.mkdir(parents=True)
        self.game["install_path"]=str(root)
        dest=self.setup_patcher()
        line=self.apply("--launcher-skip")
        (self.folder/"ES2-Win64-Shipping.exe").unlink()
        main.records.return_value={}
        return apps,dest,line

    def test_uninstalled_cleanup_and_steam_confirmation(self):
        apps,dest,line=self.uninstalled()
        plugin=main.Plugin()
        self.assertTrue(asyncio.run(plugin.library("45"))[0]["removalOnly"])
        orphan=lambda:asyncio.run(plugin.orphan_profiles())[0]
        self.assertTrue(orphan()["removalOnly"])
        self.assertTrue(asyncio.run(plugin.forget_profile("45",orphan()["token"])))
        mod=self.folder/"personal.lua"
        mod.write_bytes(b"mine")
        with self.fail_manifest(),self.assertRaises(OSError):
            self.apply(line,False)
        self.assertTrue(dest.exists())
        self.assertEqual(self.apply(line,False),"--launcher-skip")
        self.assertEqual(mod.read_bytes(),b"mine")
        self.assertFalse(dest.exists() or (self.folder/"dxgi.dll").exists())
        self.assertTrue(orphan()["removalOnly"])
        self.assertTrue(asyncio.run(plugin.confirm_launch("45","--launcher-skip")))
        self.assertFalse(orphan()["removalOnly"])

    def test_uninstalled_reset_when_game_files_already_removed(self):
        apps,dest,line=self.uninstalled()
        self.folder.rename(self.home/"removed")
        result=main.apply("45",line+" -custom",True,True,2,"balanced",reset=True)
        self.assertEqual(result["launch"],"%command% --launcher-skip -custom")
        self.assertFalse(self.folder.exists())

    def test_uninstalled_requires_mounted_library_and_no_install(self):
        apps,dest,line=self.uninstalled()
        before=self.file.read_bytes()
        with self.assertRaises(ValueError):
            self.apply(line)
        with patch.object(steam_library,"library_paths",return_value=[]),self.assertRaises(ValueError):
            self.apply(line,False)
        exe=self.folder/"new.EXE"
        exe.touch()
        with self.assertRaises(ValueError):
            self.apply(line,False)
        exe.unlink()
        (apps/"appmanifest_45.acf").touch()
        with self.assertRaises(ValueError):
            self.apply(line,False)
        self.assertTrue(dest.exists())
        self.assertEqual(before,self.file.read_bytes())

    def test_patcher_update_and_removal(self):
        dest=self.setup_patcher()
        line=self.apply("-custom")
        self.assertEqual(dest.read_bytes(),b"fixture")
        self.assertIn("LoadAsiPlugins=true",(self.folder/"OptiScaler.ini").read_text())
        self.assertEqual(asyncio.run(main.Plugin().game("45"))["patcherVersion"],"2026-12-14 18:15:56")
        src=self.home/"patcher"/dest.name
        src.write_bytes(b"updated")
        (src.parent/"version").write_text("2026-12-15 18:15:56\n"+games.amd.sha256_file(src))
        with self.fail_manifest(),self.assertRaises(OSError):
            self.apply(line)
        self.assertEqual(dest.read_bytes(),b"fixture")
        self.apply(line)
        self.assertEqual(dest.read_bytes(),b"updated")
        ini=self.folder/"OptiScaler.ini"
        ini.write_text("[Plugins]\nLoadAsiPlugins=false\n")
        self.assertTrue(asyncio.run(main.Plugin().game("45"))["repair"])
        self.apply(line)
        self.assertIn("LoadAsiPlugins=true",ini.read_text())
        personal=dest.with_name("personal.asi")
        personal.write_bytes(b"keep")
        self.assertEqual(self.apply(line,opti=False),"-custom")
        self.assertFalse(dest.exists())
        self.assertEqual(personal.read_bytes(),b"keep")

    def test_patcher_auto_uses_installed_default_after_save_settings(self):
        self.setup_patcher()
        template=("[Plugins]\n; true or false - Default (auto) is true\n"
                  "LoadAsiPlugins=auto\n[Menu]\nScale=auto\n")
        version="nightly-20261226-7c163702"
        other=self.home/"nightly"
        import shutil
        shutil.copytree(self.bundle,other)
        (other/"version").write_text(version)
        (other/"OptiScaler.ini").write_text(template)
        seal_fixture(other)
        ini=self.folder/"OptiScaler.ini"
        def apply(line):
            return main.apply("45",line,True,False,2,"balanced",channel="nightly")["launch"]
        def repair():
            return asyncio.run(main.Plugin().game("45"))["repair"]
        with patch.dict(games.DRIVERS,{},clear=True):
            line=apply("")
            saved=template.replace("=auto"," = auto").replace("Scale = auto","Scale = 1.200000").replace("\n","\r\n").encode()
            ini.write_bytes(saved)
            self.assertFalse(repair())
            deployed=main.state("45")[1]["opti"]
            self.assertTrue(deployed.pop("asiAuto"))
            self.assertEqual(main.diagnostics.health(self.home,deployed),("",False))
            (other/"version").write_text("nightly-20261227-00000000")
            (other/"OptiScaler.ini").write_text(template.replace("is true","is false"))
            self.assertEqual(main.diagnostics.health(self.home,deployed),("",False))
            self.assertFalse(repair())
            (other/"version").write_text(version)
            (other/"OptiScaler.ini").write_text(template)
            apply(line)
            self.assertEqual(ini.read_bytes(),saved)
            for value in (b"false",b"unknown",b"auto\r\nLoadAsiPlugins=false"):
                ini.write_bytes(saved.replace(b" = auto",b" = "+value))
                self.assertTrue(repair())
            ini.write_bytes(saved)
            self.apply(line,False)
            apply("")
            self.assertIn("Scale=1.200000",ini.read_text())
            self.assertFalse(repair())

    def test_nightly_runtime_menu_preferences(self):
        ini=self.folder/"OptiScaler.ini"
        template="[FSR]\nFsr4GpuSupport=auto\n[Menu]\nScale=auto\n[Plugins]\nLoadAsiPlugins=true\n"
        saved=template.replace("Scale=auto","CustomTabEnabled = true\nCustomTabCards = 1,2\nOther=42")
        ini.write_text(template)
        for _ in range(2):
            games.restore.merge_ini(ini,saved,set())
        self.assertEqual(ini.read_text(),template.replace("[Menu]\n","[Menu]\nCustomTabEnabled=true\nCustomTabCards=1,2\n"))
        ini.write_text(template)
        games.restore.merge_ini(ini,saved.replace("[Menu]","[Plugins]"),set())
        self.assertEqual(ini.read_text(),template)
        ini.write_text("[Menu]\nScale=auto\n")
        games.restore.merge_ini(ini,saved,set())
        self.assertNotIn("CustomTab",ini.read_text())

    def test_patcher_auto_stable_default_off(self):
        self.setup_patcher()
        template="[Plugins]\n; true or false - Default (auto) is false\nLoadAsiPlugins=auto\n"
        (self.bundle/"OptiScaler.ini").write_text(template)
        seal_fixture(self.bundle)
        self.apply()
        (self.folder/"OptiScaler.ini").write_text(template)
        self.assertTrue(asyncio.run(main.Plugin().game("45"))["repair"])

    def test_patcher_never_removes_replaced_file(self):
        dest=self.setup_patcher()
        line=self.apply()
        dest.write_bytes(b"personal")
        with self.assertRaises(ValueError):
            self.apply(line,opti=False)
        self.assertEqual(dest.read_bytes(),b"personal")
        dest.unlink()
        self.assertTrue(asyncio.run(main.Plugin().game("45"))["repair"])
        self.apply(line)
        self.assertEqual(dest.read_bytes(),b"fixture")
        self.apply(line,opti=False)
        self.assertFalse(dest.parent.exists())

    def test_patcher_checksum_failure_preserves_game(self):
        dest=self.setup_patcher()
        (self.home/"patcher"/dest.name).write_bytes(b"damaged")
        with self.assertRaises(ValueError):
            self.apply()
        self.assertFalse(dest.exists())
        self.assertFalse(self.file.exists())

    def test_broken_profile_kept_and_reported(self):
        self.file.parent.mkdir(exist_ok=True)
        for content in ("{", "[]", "{}", '{"written":"x","original":42}'):
            self.file.write_text(content)
            self.assertIn("error",asyncio.run(main.Plugin().game("45")))
            with self.assertRaises(ValueError):
                self.apply()
            self.assertEqual(self.file.read_text(),content)
            self.assertFalse((self.folder/"dxgi.dll").exists())

    def test_invalid_support_paths_are_rejected(self):
        for name in ("", ".", "../other", "/other", "D:/other", "D:other", r"sub\..\other", None):
            self.assertFalse(main.valid_relative_name(name))
        self.assertTrue(main.valid_relative_name(r"plugins\OptiPatcher.asi"))

    def test_malformed_request_does_not_deploy(self):
        for opti,factor,mode in [("false",2,"balanced"),(True,True,"balanced"),(True,2,"bad")]:
            with self.assertRaises(ValueError):
                main.apply("45","",opti,False,factor,mode)
            self.assertFalse(self.file.exists())
            self.assertFalse((self.folder/"dxgi.dll").exists())

    def test_external_profile_update_before_commit(self):
        self.file.parent.mkdir(exist_ok=True)
        def change(*args):
            if running.call_count==2:
                self.file.write_text('{"written":"external","original":"original"}')
            return False
        with patch.object(games.Target,"_is_game_running",side_effect=change) as running:
            with self.assertRaisesRegex(ValueError,"profil a changé"):
                self.apply()
        self.assertIn("external",self.file.read_text())
        self.assertFalse((self.folder/"dxgi.dll").exists())

    def test_case_variant_arrives_during_first_install(self):
        personal=self.folder/"DXGI.dll"
        def change(*args):
            if running.call_count==2:
                personal.write_bytes(b"mod")
            return False
        with patch.object(games.Target,"_is_game_running",side_effect=change) as running:
            with self.assertRaises(ValueError):
                self.apply()
        self.assertEqual(personal.read_bytes(),b"mod")
        self.assertFalse(self.file.exists())

    def test_auxiliary_executables_not_selected(self):
        (self.folder/"Game.exe").unlink()
        for name in ("CrashReportClient.exe","launcher.exe","UE4PrereqSetup_x64.exe","unins000.exe"):
            (self.folder/name).touch()
        with self.assertRaisesRegex(ValueError,"Exécutable"):
            self.apply()
        real=self.folder/"Beach.exe"
        real.touch()
        self.assertEqual(games.Target()._guess_patch_target(self.game)[1],real)

    def test_rollback_new_install_and_mako(self):
        conf=self.conf/"optimako-45.toml"
        conf.write_bytes(b"prior")
        def update(*args,**kwargs):
            conf.write_bytes(b"new")
        with patch.object(games,"profile",side_effect=update),self.fail_manifest(),self.assertRaises(OSError):
            self.apply(mako=True)
        self.assertEqual(conf.read_bytes(),b"prior")
        self.assertFalse((self.conf/"optimako-45.conf").exists())
        self.assertFalse(self.file.exists())
        self.assertEqual(list(self.folder.iterdir()),[self.folder/"Game.exe"])

    def test_rollback_remove_or_rename(self):
        line=self.apply()
        before=self.file.read_bytes()
        for enabled in (True,False):
            with self.fail_manifest(),self.assertRaises(OSError):
                self.apply(line,opti=enabled,hook="winmm.dll")
            self.assertEqual(self.file.read_bytes(),before)
            self.assertEqual((self.folder/"dxgi.dll").read_bytes(),b"proxy")
            self.assertFalse((self.folder/"winmm.dll").exists())
            self.assertTrue((self.folder/"OptiScaler"/self.dll.name).exists())

    def test_failed_undo_keeps_originals(self):
        line=self.apply()
        ini=self.folder/"OptiScaler.ini"
        ini.write_bytes(b"personal")
        rename=Path.rename
        def busy(path,dest):
            if dest==ini:
                raise PermissionError("locked")
            return rename(path,dest)
        with patch.object(Path,"rename",busy),self.fail_manifest(),self.assertRaisesRegex(ValueError,"Récupération"):
            self.apply(line,False)
        work,=self.folder.glob(".optimako-deploy-*")
        self.assertEqual((work/"old"/ini.name).read_bytes(),b"personal")
        self.assertEqual((self.folder/"dxgi.dll").read_bytes(),b"proxy")
        with self.assertRaisesRegex(ValueError,"interrompue"):
            self.apply(line,False)

    def test_update_failure_preserves_new_mod_and_previous_files(self):
        line=self.apply()
        (self.bundle/"version").write_text("0.9.6")
        seal_fixture(self.bundle)
        mod=self.folder/"OptiScaler/personal.dll"
        def fail(*args,**kwargs):
            mod.write_bytes(b"mine")
            raise OSError("disk full")
        with patch.object(main,"save_profile",side_effect=fail),self.assertRaisesRegex(ValueError,"Récupération"):
            self.apply(line)
        self.assertEqual(mod.read_bytes(),b"mine")
        work,=self.folder.glob(".optimako-deploy-*")
        self.assertEqual((work/"old/OptiScaler"/self.dll.name).read_bytes(),b"lite")

    def test_interruption_preserves_personal_ini(self):
        line=self.apply()
        ini=self.folder/"OptiScaler.ini"
        ini.write_bytes(b"personal")
        with patch.object(main,"save_profile",side_effect=KeyboardInterrupt),self.assertRaises(KeyboardInterrupt):
            self.apply(line,False)
        work,=self.folder.glob(".optimako-deploy-*")
        self.assertEqual((work/"old"/ini.name).read_bytes(),b"personal")

    def test_process_exit_during_uninstall(self):
        import subprocess
        line=self.apply()
        ini=self.folder/"OptiScaler.ini"
        ini.write_bytes(b"personal")
        script="""
import os,sys,json,types
from pathlib import Path
sys.modules["decky"]=types.SimpleNamespace()
from multifg import games
home=Path(sys.argv[1])
patch=json.loads((home/'settings/game-45.json').read_text())['opti']
game=dict(appid='45',name='Game',install_path=str(home/'Game'),install_found=True)
games.Target._is_game_running=lambda *args: False
games.deploy(game,home/'opti',patch,False,commit=lambda _:os._exit(73))
"""
        result=subprocess.run([sys.executable,"-c",script,str(self.home)],cwd=ROOT/"py_modules",timeout=15)
        self.assertEqual(result.returncode,73)
        work,=self.folder.glob(".optimako-deploy-*")
        self.assertEqual((work/"old"/ini.name).read_bytes(),b"personal")
        with self.assertRaisesRegex(ValueError,"interrompue"):
            self.apply(line,False)

    def test_hook_undo_does_not_replace_user_file(self):
        line=self.apply()
        proxy=self.folder/"dxgi.dll"
        def fail(*args,**kwargs):
            proxy.write_bytes(b"personal")
            raise OSError("disk full")
        with patch.object(main,"save_profile",side_effect=fail),self.assertRaisesRegex(ValueError,"Retour arrière"):
            self.apply(line,hook="winmm.dll")
        self.assertEqual(proxy.read_bytes(),b"personal")
        self.assertEqual((self.folder/"winmm.dll").read_bytes(),b"proxy")

    def test_changed_dll_survives_removal(self):
        line=self.apply()
        dll=self.folder/"OptiScaler"/self.dll.name
        dll.write_bytes(b"user")
        with self.assertRaises(ValueError):
            self.apply(line,False)
        self.assertEqual(dll.read_bytes(),b"user")

    def test_corrupt_cached_lite(self):
        self.dll.write_bytes(b"changed")
        with self.assertRaises(ValueError):
            self.apply()
        self.assertFalse(self.file.exists())

    def test_cache_refuses_changed_files_before_deploy(self):
        for name in ("dxgi.dll","OptiScaler.ini","version",games.opti_cache.MANIFEST):
            with self.subTest(name=name):
                path=self.bundle/name
                original=path.read_bytes()
                path.write_bytes(b"broken")
                with self.assertRaises(ValueError):
                    games.deploy(self.game,self.bundle,None,True)
                self.assertFalse((self.folder/"dxgi.dll").exists())
                path.write_bytes(original)

    def test_cache_unknown_file_blocks_deploy_and_update(self):
        m=main.maintenance
        m.install("opti",{},self.home,self.home,"0.9.5",lambda *_:self.install_fixture("0.9.6"))
        personal=self.bundle/"OptiScaler/notes-perso.txt"
        personal.write_text("personal")
        for action in (self.apply,
                       lambda:m.install("opti",{},self.home,self.home,"0.9.6",lambda *_:self.fail())):
            with self.assertRaisesRegex(ValueError,"notes-perso"):
                action()
            self.assertEqual(personal.read_text(),"personal")
            self.assertFalse((self.home/"previous-opti").exists())
            self.assertFalse((self.folder/"OptiScaler").exists())
        personal.unlink()
        self.apply()
        self.assertFalse((self.folder/games.opti_cache.MANIFEST).exists())

    def test_cache_damage_does_not_block_disable(self):
        line=self.apply()
        (self.bundle/"dxgi.dll").write_bytes(b"broken")
        with self.assertRaisesRegex(ValueError,"dxgi.dll"):
            self.apply(line)
        self.assertEqual((self.folder/"dxgi.dll").read_bytes(),b"proxy")
        self.assertEqual(self.apply(line,False),"")

    def test_cache_rejects_bad_copy(self):
        copy=games.shutil.copy2
        def damaged(src,dest,*args,**kwargs):
            result=copy(src,dest,*args,**kwargs)
            if src==self.bundle/"dxgi.dll":
                dest.write_bytes(b"broken")
            return result
        with patch.object(games.shutil,"copy2",side_effect=damaged),self.assertRaisesRegex(ValueError,"Copie"):
            self.apply()
        self.assertFalse((self.folder/"dxgi.dll").exists())
        self.assertFalse(self.file.exists())

    def test_cache_legacy_requires_exact_match(self):
        import hashlib,json
        cache=games.opti_cache
        (self.bundle/cache.MANIFEST).unlink()
        with self.assertRaisesRegex(ValueError,"Ancien cache"):
            self.apply()
        fingerprint=hashlib.sha256(json.dumps(cache.scan(self.bundle),sort_keys=True).encode()).hexdigest()
        with patch.dict(cache.LEGACY,{"0.9.5":fingerprint}):
            line=self.apply()
            self.assertFalse((self.bundle/cache.MANIFEST).exists())
            (self.bundle/"OptiScaler/personal.txt").touch()
            with self.assertRaisesRegex(ValueError,"Ancien cache"):
                self.apply(line)

    def test_cache_download_checks_again_before_exchange(self):
        import hashlib,shutil
        releases=main.releases
        asset=dict(name="bundle.7z",version="0.9.6",url="fixture",sha=hashlib.sha256(b"test").hexdigest(),
                   previous_inventory=games.opti_cache.verified(self.bundle))
        def download(cmd,**kwargs):
            Path(cmd[cmd.index("-o")+1]).write_bytes(b"test")
        def prepare(archive,folder,*args):
            shutil.copytree(self.bundle,folder)
            (folder/games.opti_cache.MANIFEST).unlink()
            (self.bundle/"OptiScaler/personal.txt").write_text("keep")
        with patch.object(releases.subprocess,"run",side_effect=download),patch.object(releases,"prepare_opti",side_effect=prepare),patch.object(releases.op,"exchange_bundle") as exchange:
            with self.assertRaisesRegex(ValueError,"personal.txt"):
                releases.install("opti",asset,self.home,self.home)
            exchange.assert_not_called()
        self.assertEqual((self.bundle/"OptiScaler/personal.txt").read_text(),"keep")

    def test_cache_fresh_download_and_upgrade(self):
        import hashlib,shutil
        releases=main.releases
        cache=self.home/"downloads"
        def download(cmd,**kwargs):
            Path(cmd[cmd.index("-o")+1]).write_bytes(b"test")
        def prepare(archive,folder,*args):
            shutil.copytree(self.bundle,folder)
            (folder/games.opti_cache.MANIFEST).unlink()
        def install(old,new):
            asset=dict(name="bundle.7z",version=new,url="fixture",sha=hashlib.sha256(b"test").hexdigest())
            main.maintenance.install("opti",asset,self.home,cache,old,releases.install)
            self.assertEqual(releases.cached_version(cache/"opti"),new)
            games.opti_cache.verified(cache/"opti")
        with patch.object(releases.subprocess,"run",side_effect=download),patch.object(releases,"prepare_opti",side_effect=prepare):
            install("","0.9.5")
            if sys.platform=="linux":
                install("0.9.5","0.9.6")
                self.assertFalse((cache/"previous-opti").exists())

    def test_game_starts_during_staging(self):
        with patch.object(games.Target,"_is_game_running",side_effect=[False,True]),self.assertRaises(ValueError):
            self.apply()
        self.assertFalse((self.folder/"dxgi.dll").exists())

    def test_pending_retry_and_confirm(self):
        original='  env FLAG=1 %command% "a b"  '
        line=self.apply(original)
        self.assertEqual(self.apply(original),line)
        plugin=main.Plugin()
        self.assertFalse(asyncio.run(plugin.confirm_launch("45","other")))
        self.assertTrue(asyncio.run(plugin.game("45"))["unconfirmed"])
        self.assertTrue(asyncio.run(plugin.confirm_launch("45",line)))
        self.assertFalse(asyncio.run(plugin.game("45"))["unconfirmed"])
        self.assertEqual(self.apply(line,False),original)
        self.assertEqual(self.apply(line,False),original)

    def test_proton_to_native_can_remove_but_not_install(self):
        line=self.apply("-custom")
        self.game["native"]=True
        with self.assertRaises(ValueError):
            self.apply(line)
        self.assertEqual(self.apply(line,False),"-custom")
        self.assertFalse((self.folder/"dxgi.dll").exists())

    def test_proton_to_native_does_not_clean_a_moved_game(self):
        line=self.apply()
        self.game.update(native=True,install_path=str(self.home/"Other"))
        with self.assertRaises(ValueError):
            self.apply(line,False)
        self.assertTrue((self.folder/"dxgi.dll").exists())

    def test_missing_mako_launcher_or_config_and_recovery(self):
        with patch.object(games,"profile",side_effect=lambda *a,**kw:(self.conf/"optimako-45.toml").write_text('[[profile]]\nname="optimako-45"\n')):
            line=self.apply("--skip",False,True)
            status=lambda:asyncio.run(main.Plugin().game("45"))
            self.assertFalse(status()["repair"])
            conf=self.conf/"optimako-45.toml"
            conf.unlink()
            self.assertIn("absent",status()["note"])
            conf.write_text('[[profile]]\nname="other"\n')
            self.assertTrue(status()["repair"])
            conf.write_text('[[profile]]\nname="optimako-45"\n'*2)
            self.assertIn("invalide",status()["note"])
            conf.write_text('[[profile]]\nname="legion-45"\n')
            self.assertFalse(main.diagnostics.mako_health(self.home,"45",line.replace("MAKO_PROFILE=optimako","MAKO_PROFILE=legion")))
            (self.conf/"optimako-45.conf").unlink()
            self.assertTrue(status()["repair"])
            self.assertEqual(self.apply(line,False,True),line)
            self.assertFalse(status()["repair"])
            self.runner.unlink()
            self.assertIn("MAKO",status()["note"])
            self.assertEqual(self.apply(line,False,False),"--skip")

    def test_manual_prefix_and_suffix_around_both_components(self):
        with patch.object(games,"profile",side_effect=lambda *a,**kw:(self.conf/"optimako-45.toml").touch()):
            line=self.apply("--skip",mako=True)
        self.assertEqual(self.apply("MANGOHUD=1 "+line+" --v",False),"MANGOHUD=1 %command% --skip --v")

    def test_manual_launch_edits_must_not_leave_mako_fragments(self):
        with patch.object(games,"profile",side_effect=lambda *a,**kw:(self.conf/"optimako-45.toml").touch()):
            line=self.apply("--skip",mako=True)
        before=self.file.read_bytes()
        for edit in (line.replace("%command%",""),"MAKO_PROFILE=optimako-45 "+line,
                     line+" %command%",line.replace("%command%","--custom %command%"),
                     line.replace(str(self.runner),"custom"+str(self.runner))):
            with self.subTest(edit=edit),self.assertRaises(ValueError):
                self.apply(edit,False)
            self.assertEqual(self.file.read_bytes(),before)
            self.assertTrue((self.folder/"dxgi.dll").exists())

    def test_manual_launch_without_placeholder_preserves_custom_arguments(self):
        self.apply("--skip")
        self.assertEqual(self.apply('--label "fast mode"',False),'--label "fast mode"')

    def test_flatpak_already_restored_can_be_disabled(self):
        self.game.update(native=True,_shortcut_exe="/usr/bin/flatpak")
        base="run org.example.Game --fullscreen"
        with patch.object(games,"profile",side_effect=lambda *a,**kw:(self.conf/"optimako-45.toml").touch()):
            line=self.apply(base,False,True)
        self.assertTrue(asyncio.run(main.Plugin().confirm_launch("45",line)))
        self.assertEqual(self.apply(base,False),base)

    def test_user_replaced_launch_options_survive_removal(self):
        self.apply()
        custom="WINEDLLOVERRIDES=example=n %command% --custom"
        self.assertEqual(self.apply(custom,False),custom)

    def test_ambiguous_launch_edit_preserves_profile(self):
        line=self.apply()
        before=self.file.read_bytes()
        with self.assertRaises(ValueError):
            self.apply(line.replace(" SteamDeck=0"," X=1 SteamDeck=0"),False)
        self.assertEqual(self.file.read_bytes(),before)
        self.assertTrue((self.folder/"dxgi.dll").exists())

    def test_flatpak_shortcuts(self):
        for line in ('run com.example.Game --fullscreen',
                     'env A=1 %command% run --command heroic com.heroicgameslauncher.hgl heroic://launch/foo',
                     '"run" "--branch=stable" "com.modrinth.ModrinthApp" --foo',
                     '%command% --user run app/org.example.Game/x86_64/stable'):
            with self.subTest(line=line):
                prepared,wrapper=games.flatpak_options(line,main.HOME,"/usr/bin/flatpak")
                self.assertFalse(wrapper)
                self.assertIn("--filesystem=~/.local/lib32/libmako-render.so:ro",prepared)
                self.assertEqual(prepared.replace(" "+games.flatpak_flags(main.HOME),""),line)
                self.assertEqual(games.flatpak_options(prepared,main.HOME,"flatpak")[0],prepared)
                self.assertEqual(games.flatpak_options(line,main.HOME,"/usr/bin/game")[0],line)
        for line in ("install org.example.Game","run","run 'org.example.Game"):
            self.assertEqual(games.flatpak_options(line,main.HOME,"flatpak")[0],line)

    def test_flatpak_export_launch_and_removal(self):
        exe=main.HOME/".local/share/flatpak/exports/bin/org.example.Game"
        exe.parent.mkdir(parents=True)
        exe.write_text('#!/bin/sh\nexec /usr/bin/flatpak run --branch=stable --arch=x86_64 org.example.Game "$@"\n')
        self.game.update(native=True,_shortcut_exe=str(exe))
        base='--launch "Game 2"'
        with patch.object(games,"profile",side_effect=lambda *a,**kw:(self.conf/"optimako-45.toml").touch()):
            line=main.apply("45",base,False,True,2,"balanced")["launch"]
        self.assertIn('org.example.Game "$@"',line)
        self.assertTrue(line.endswith("%command% "+base))
        old=main.state("45")[1]
        self.assertEqual(games.original_options("45",line,old,main.HOME),base)
        self.assertEqual(games.original_options("45",line+" --extra",old,main.HOME),"%command% "+base+" --extra")
        exe.write_text("#!/bin/sh\nexec other-app")
        self.assertFalse(games.flatpak_export(str(exe),main.HOME))

    def test_prism_flatpak_launch_and_removal(self):
        self.game.update(native=True,_shortcut_exe="/usr/bin/flatpak")
        base='"run" "--branch=stable" "--command=prismlauncher" "--file-forwarding" "org.prismlauncher.PrismLauncher" "@@u" "@@" "--launch" "jp"'
        self.assertFalse(games.flatpak_run(base.replace("org.prismlauncher.PrismLauncher","other.app")))
        self.assertTrue(games.flatpak_run("%command% "+base))
        with patch.object(games,"profile",side_effect=lambda *a,**kw:(self.conf/"optimako-45.toml").touch()):
            with patch.object(games,"flatpak_options",return_value=(base,"")):
                previous=main.apply("45",base,False,True,2,"balanced")["launch"]
        plugin=main.Plugin()
        self.assertTrue(asyncio.run(plugin.confirm_launch("45",previous)))
        self.assertTrue(asyncio.run(plugin.game("45",False,previous))["repair"])
        self.runner.write_text("enable_zink)")
        with patch.object(games,"profile",side_effect=lambda *a,**kw:(self.conf/"optimako-45.toml").write_text('[[profile]]\nname="optimako-45"\n')):
            line=main.apply("45",previous,False,True,2,"balanced",zink=True)["launch"]
        self.assertIn('%command% "run" --filesystem=~/.local/share/mako-render/vulkan:ro',line)
        self.assertIn("--env=MAKO_CONFIG=",line)
        self.assertEqual(line.count("optimako-45.toml"),2)
        self.assertFalse(main.diagnostics.mako_health(main.HOME,"45",line))
        self.runner.unlink()
        wrapped=line.replace("%command%","/bin/sh -c 'exec flatpak run' %command%")
        self.assertIn("Lanceur",main.diagnostics.mako_health(self.home,"45",wrapped))
        self.runner.touch()
        old=main.state("45")[1]
        self.assertEqual(games.original_options("45",line,old,main.HOME),base)
        self.assertEqual(games.original_options("45",line+" --extra",old,main.HOME),"%command% "+base+" --extra")

    def test_decky_mako_run_prism_zink(self):
        self.runner.rename(self.runner.with_name("mako-run"))
        self.game.update(native=True,_shortcut_exe="flatpak")
        base='"run" "org.prismlauncher.PrismLauncher" "--launch" "Demo"'
        with self.assertRaisesRegex(ValueError,"Zink"):
            main.apply("45",base,False,True,2,"balanced",zink=True)
        root=main.HOME/".local/share/mako-render"
        for path in (root/"lib/libmako-render.so",root/"vulkan/implicit_layer.d/VkLayer_MAKO_render.json"):
            path.parent.mkdir(parents=True,exist_ok=True)
            path.touch()
        with self.assertRaisesRegex(ValueError,"Zink"):
            main.apply("45","install org.example.Game",False,True,2,"balanced",zink=True)
        with patch.object(games,"profile",side_effect=lambda *a,**kw:(self.conf/"optimako-45.toml").touch()):
            line=main.apply("45",base,False,True,2,"balanced",zink=True)["launch"]
            self.assertIn('mako-run',line)
            self.assertIn('%command% "run" --filesystem=',line)
            self.assertIn("--filesystem=~/.local/share/mako-render/lib/libmako-render.so:ro",line)
            self.assertIn("--env=VK_IMPLICIT_LAYER_PATH=",line)
            self.assertIn(games.FLATPAK_ZINK+' "org.prismlauncher.PrismLauncher"',line)
            self.assertNotIn("MAKO_LAUNCH_CONFIG",line)
            old=main.state("45")[1]
            self.assertEqual(games.original_options("45",line+" --extra",old,main.HOME),"%command% "+base+" --extra")
            self.assertTrue(asyncio.run(main.Plugin().confirm_launch("45",line)))
            off=main.apply("45",line,False,True,2,"balanced",zink=False)["launch"]
            self.assertNotIn("zink",off)
            self.assertEqual(games.original_options("45",off,main.state("45")[1],main.HOME),base)

    @patch.object(main.maintenance,"refresh_rate",new=lambda:144)
    def test_beta13_migration_preserves_global_and_live_updates(self):
        self.runner.with_name("mako-cli").touch()
        plugin = main.Plugin()
        opts = games.tuning(dict(scaler=True,fp16=False,realFps=72,refresh=144))
        shared = self.conf/"conf.toml"
        original = ('version = 2\ncurrent_profile = "personal"\n[global]\nallow_fp16 = true\n'
                    '[[profile]]\nname = "personal"\n'+games.profile_section("optimako-45",2,"balanced",opts)).encode()
        shared.write_bytes(original)
        private = games.game_config(self.home,"45")
        base = "FOO=1 %command% -windowed"
        import shlex
        previous = ("MAKO_PROFILE=optimako-45 MAKO_LAUNCH_CONFIG="+shlex.quote(str(self.conf/"optimako-45.conf"))
                    +" MAKO_NO_FP16=1 FOO=1 "+shlex.quote(str(self.runner))+" %command% -windowed")
        self.file.parent.mkdir(exist_ok=True)
        self.file.write_text(json.dumps(dict(name="Game",mako=True,settings=opts,factor=2,mode="balanced",
                                             written=previous,original=base)))
        with patch.object(games.subprocess,"run",return_value=types.SimpleNamespace(returncode=0)):
            self.assertTrue(asyncio.run(plugin.game("45"))["needsToml"])
            self.assertFalse(private.exists())
            line = main.apply("45",previous+" -extra",False,True,2,"balanced",settings=opts)["launch"]
            self.assertNotIn("MAKO_NO_FP16",line)
            self.assertIn("MAKO_CONFIG="+shlex.quote(str(private)),line)
            self.assertTrue(asyncio.run(plugin.confirm_launch("45",line)))
            self.assertFalse(asyncio.run(plugin.game("45"))["needsToml"])
            self.assertEqual(main.state("45")[1]["settings"],opts)
            self.assertNotIn("personal",private.read_text())
            self.assertIn("allow_fp16 = false",private.read_text())
            with patch.object(games,"live_session",return_value={}):
                self.assertEqual(asyncio.run(plugin.live_mako("45",2,"quality",dict(opts,sharpness=52),False)),{})
            self.assertIn("scaling_sharpness = 0.52",private.read_text())
            with patch.object(games,"live_session",return_value=dict(display_refresh_hz=144,
                              applied=dict(frame_generation_enabled=True,partitioned_real_fps=72,multiplier=2))):
                self.assertEqual(asyncio.run(plugin.sync_partition("45",48)),"written")
            self.assertIn("partitioned_real_fps = 47",private.read_text())
            self.assertIn("allow_fp16 = false",private.read_text())
            restored = main.apply("45",line,False,False,2,"balanced",reset=True)["launch"]
            self.assertEqual(restored,base+" -extra")
            self.assertEqual(shared.read_bytes(),original)
            self.assertTrue(asyncio.run(plugin.confirm_launch("45",restored)))
            self.assertFalse(private.exists())
            self.assertEqual(shared.read_text(),games.without_profile(original.decode(),"optimako-45"))
            self.assertEqual((self.conf/"conf.toml.optimako.bak").read_bytes(),original)

    def test_private_toml_protects_manual_changes(self):
        self.runner.with_name("mako-cli").touch()
        private = games.game_config(self.home,"45")
        with patch.object(games.subprocess,"run",return_value=types.SimpleNamespace(returncode=0)):
            private.write_bytes(b"personal")
            with self.assertRaises(ValueError):
                self.apply("",False,True)
            self.assertEqual(private.read_bytes(),b"personal")
            private.unlink()
            line = self.apply("",False,True)
            self.assertTrue(asyncio.run(main.Plugin().confirm_launch("45",line)))
            private.write_bytes(b"# manual edit")
            with self.assertRaises(ValueError):
                self.apply(line,False,True)
            self.assertEqual(private.read_bytes(),b"# manual edit")

    def test_mako_run_private_native(self):
        self.runner.rename(self.runner.with_name("mako-run"))
        self.runner.with_name("mako-cli").touch()
        with patch.object(games.subprocess,"run",return_value=types.SimpleNamespace(returncode=0)):
            line = self.apply("%command%",False,True)
            self.assertIn("env MAKO_CONFIG=",line)
            self.assertEqual(games.original_options("45",line+" -extra",main.state("45")[1],self.home),"%command% -extra")

    def test_beta15_diagnostics_removed_on_reapply_and_reset(self):
        self.shader_fixture()
        plugin = main.Plugin()
        self.assertFalse(games.tuning({"fp16":False})["presentDiagnostics"])
        with self.assertRaises(ValueError):
            games.tuning({"presentDiagnostics":1})
        with patch.object(games.subprocess,"run",return_value=types.SimpleNamespace(returncode=0)):
            for flatpak in (False,True):
                self.game.update(native=True,_shortcut_exe="flatpak" if flatpak else "")
                base = "%command% run org.example.Game" if flatpak else "FOO=1 %command% -windowed"
                opts = games.tuning(dict(scaler=True,fp16=False,presentDiagnostics=True,shaders=not flatpak))
                def apply_options(current,options):
                    line = main.apply("45",current,False,True,2,"balanced",settings=options)["launch"]
                    self.assertTrue(asyncio.run(plugin.confirm_launch("45",line)))
                    return line
                clean = apply_options(base,opts)
                self.assertNotIn("MAKO_PRESENT_DIAGNOSTICS",clean)
                # Reconstruct a beta15 manifest without enabling diagnostics in new profiles.
                old = main.state("45")[1]
                flags = games.flatpak_flags(self.home,app="45")
                line = clean.replace(flags,games.flatpak_flags(self.home,app="45",diagnostics=True)) if flatpak else clean
                import shlex
                token = "MAKO_CONFIG="+shlex.quote(str(games.game_config(self.home,"45")))+" "
                line = line.replace(token,token+games.DIAGNOSTICS+" ",1)
                self.assertEqual(line.count(games.DIAGNOSTICS),2 if flatpak else 1)
                old.update(written=line,settings=opts)
                self.file.write_text(json.dumps(old))
                self.assertEqual(games.original_options("45",line+" -extra",old,self.home),base+" -extra")
                with self.assertRaises(ValueError):
                    games.original_options("45",line.replace(games.DIAGNOSTICS,"MAKO_PRESENT_DIAGNOSTICS=0"),old,self.home)
                disabled = dict(opts,presentDiagnostics=False)
                self.assertIn("error",asyncio.run(plugin.live_mako("45",2,"balanced",disabled,False)))
                self.assertEqual(main.state("45")[1],old)
                off = apply_options(line,disabled)
                self.assertNotIn("MAKO_PRESENT_DIAGNOSTICS",off)
                self.assertIn("allow_fp16 = false",games.game_config(self.home,"45").read_text())
                self.assertEqual(off,clean)
                self.file.write_text(json.dumps(old))
                self.assertEqual(main.apply("45",line,False,False,2,"balanced",reset=True)["launch"],base)
                self.assertTrue(asyncio.run(plugin.confirm_launch("45",base)))
                self.assertFalse(main.state("45")[1]["settings"]["presentDiagnostics"])
            with self.assertRaises(ValueError):
                self.apply("MAKO_PRESENT_DIAGNOSTICS=0 %command%",False,True)

    def test_native_fallback_status(self):
        scaling = dict(active=True,requested_method="mako",active_method="native",fallback_reason="shaderFloat16 unavailable")
        status = main.diagnostics.spatial_status(dict(spatial_scaling=scaling))
        self.assertTrue(status["nativeFallback"] and status["fp16Unavailable"])
        scaling.update(active_method="mako",fallback_reason=None)
        self.assertNotIn("nativeFallback",main.diagnostics.spatial_status(dict(spatial_scaling=scaling)))

    def test_fp16_per_game_roundtrip(self):
        plugin = main.Plugin()
        self.shader_fixture()
        base = "FOO=1 %command% -windowed"
        self.assertTrue(games.tuning({"scaler":True})["fp16"])
        with self.assertRaises(ValueError):
            games.tuning({"fp16":1})
        with patch.object(games.subprocess,"run",return_value=types.SimpleNamespace(returncode=0)):
            for fg,scale in [(True,False),(False,True),(True,True)]:
                opts = games.tuning(dict(scaler=scale,scalerOnly=not fg,fp16=False,
                                         shaders=True,shaderChain="optiMakoCel"))
                def apply_fp(line, settings):
                    result = main.apply("45",line,False,True,2,"balanced",settings=settings)["launch"]
                    self.assertTrue(asyncio.run(plugin.confirm_launch("45",result)))
                    return result
                line = apply_fp(base,opts)
                self.assertEqual(line.count("MAKO_CONFIG="),1)
                self.assertNotIn("MAKO_NO_FP16",line)
                self.assertEqual(apply_fp(line,opts),line)
                with patch.object(main.maintenance,"refresh_rate",return_value=144):
                    self.assertFalse(asyncio.run(plugin.game("45"))["settings"]["fp16"])
                self.assertIn("allow_fp16 = false",(self.conf/"optimako-45.toml").read_text())
                old = main.state("45")[1]
                self.assertEqual(games.original_options("45",line+" -extra",old,self.home),base+" -extra")
                with self.assertRaises(ValueError):
                    games.original_options("45",line.replace("optimako-45.toml","custom.toml"),old,self.home)
                enabled = dict(opts,fp16=True)
                with patch.object(games,"live_session",return_value={}):
                    self.assertIn("error",asyncio.run(plugin.live_mako("45",2,"balanced",enabled)))
                self.assertEqual(main.state("45")[1],old)
                default = apply_fp(line,enabled)
                self.assertNotIn("MAKO_NO_FP16",default)
                self.assertIn("allow_fp16 = true",(self.conf/"optimako-45.toml").read_text())
                self.assertEqual(apply_fp(default,opts),line)
                restored = main.apply("45",line,False,False,2,"balanced",reset=True)["launch"]
                self.assertEqual(restored,base)
                self.assertTrue(asyncio.run(plugin.confirm_launch("45",restored)))
                self.assertTrue(main.state("45")[1]["settings"]["fp16"])

    def test_zink_requires_support_and_roundtrips(self):
        plugin=main.Plugin()
        with self.assertRaisesRegex(ValueError,"Zink"):
            main.apply("45","",False,True,2,"balanced",zink=True)
        self.runner.write_text("enable_zink)")
        with patch.object(games,"profile",side_effect=lambda *a,**kw:(self.conf/"optimako-45.toml").touch()):
            result=asyncio.run(plugin.configure("45","",False,True,2,"balanced",zink=True))
        self.assertIn("MAKO_LAUNCH_CONFIG=",result["launch"])
        self.assertIn("enable_zink=1",(self.conf/"optimako-45.conf").read_text())
        self.assertTrue(asyncio.run(plugin.game("45",False,result["launch"]))["zink"])

    def test_mako_starts_during_bulk_removal(self):
        line=self.apply()
        before=self.file.read_bytes()
        token=games.amd.sha256_file(self.file)
        with patch.object(games,"live_session",side_effect=[{},{"pid":123}]),self.assertRaisesRegex(ValueError,"Session MAKO"):
            main.disable_integration("45",line,token)
        self.assertEqual(self.file.read_bytes(),before)
        self.assertEqual((self.folder/"dxgi.dll").read_bytes(),b"proxy")

    def test_bulk_removal_snapshot_retry_and_preferences(self):
        plugin=main.Plugin()
        with patch.object(games,"profile",side_effect=lambda *a,**kw:(self.conf/"optimako-45.toml").touch()):
            launch=main.apply("45","--skip",True,True,4,"balanced",True,{"cap":45})["launch"]
        self.assertTrue(asyncio.run(plugin.confirm_launch("45",launch)))
        def items():
            return asyncio.run(plugin.integrations())
        target,=items()
        self.assertEqual(target["id"],"45")
        run=lambda line,token:asyncio.run(plugin.disable_profile("45",line,token))
        before=self.file.read_bytes()
        self.assertIn("error",run(launch+" --manual",target["token"]))
        self.assertIn("error",run(launch,"expired"))
        with patch.object(games,"live_session",return_value={"active":True}):
            self.assertIn("error",run(launch,target["token"]))
        self.assertEqual(before,self.file.read_bytes())
        self.assertTrue((self.folder/"dxgi.dll").exists())
        self.assertEqual(run(launch,target["token"]),{"launch":"--skip"})
        self.assertFalse((self.folder/"dxgi.dll").exists())
        data=main.state("45")[1]
        self.assertFalse(data["opti"] or data["mako"])
        self.assertEqual((data["factor"],data["settings"]["cap"],data["hdr"]),(4,45,True))
        self.assertIn("error",run(launch,target["token"]))
        self.assertEqual(run(launch,items()[0]["token"]),{"launch":"--skip"})
        self.assertTrue(asyncio.run(plugin.confirm_launch("45","--skip")))
        self.assertEqual(items(),[])
        self.assertTrue(self.file.exists())

    def test_bulk_mixed_profiles_resume_after_interruption(self):
        # Five Steam games and three native shortcuts, all in the temporary home.
        plugin=main.Plugin()
        records={}
        lines={}
        originals={}
        prefs={}
        (self.runner.parent/"mako-cli").touch()
        with patch.object(main,"records",return_value=records),patch.object(games.subprocess,"run") as validate:
            validate.return_value.returncode=0
            for i in range(8):
                shortcut=i>=5
                app=str(2**31+i if shortcut else 100+i)
                folder=self.home/app
                folder.mkdir()
                (folder/"Game.exe").touch()
                records[app]=dict(appid=app,name=app,install_found=not shortcut,native=shortcut,
                                  non_steam=shortcut,install_path="" if shortcut else str(folder))
                originals[app]='env TEST=1 %command% "long title"' if shortcut else ("--skip" if i%2 else "")
                lines[app]=main.apply(app,originals[app],i<4,i!=3,2+i%3,"balanced",settings={"cap":40+i})["launch"]
                self.assertTrue(asyncio.run(plugin.confirm_launch(app,lines[app])))
                prefs[app]=main.state(app)[1]
            rows=main.integration_list()
            self.assertEqual(len(rows),8)
            for row in rows[:3]:
                app=row["id"]
                result=main.disable_integration(app,lines[app],row["token"])
                self.assertEqual(result["launch"],originals[app])
                if row==rows[2]:
                    break  # lost response before Steam changed
                self.assertTrue(asyncio.run(plugin.confirm_launch(app,result["launch"])))
            remaining=main.integration_list()
            self.assertEqual(len(remaining),6)
            for row in remaining:
                app=row["id"]
                result=main.disable_integration(app,lines[app],row["token"])
                self.assertEqual(result["launch"],originals[app])
                self.assertTrue(asyncio.run(plugin.confirm_launch(app,result["launch"])))
            self.assertEqual(main.integration_list(),[])
            for app,before in prefs.items():
                after=main.state(app)[1]
                for key in ("settings","factor","mode","channel","original"):
                    self.assertEqual(before[key],after[key])
                self.assertFalse((self.home/app/"dxgi.dll").exists())

    def test_bulk_ignores_disabled_and_reports_damaged_profiles(self):
        self.apply("",False)
        bad=self.file.with_name("game-74.json")
        bad.write_text("{")
        self.assertEqual(main.integration_list(),[{"id":"74","name":"Jeu 74","token":""}])
        with self.assertRaises(ValueError):
            main.disable_integration("74","","")
        self.assertEqual(bad.read_text(),"{")

    def test_bulk_uninstalled_game(self):
        apps,dest,line=self.uninstalled()
        row,=main.integration_list()
        self.assertEqual(main.disable_integration("45",line,row["token"]),{"launch":"--launcher-skip"})
        self.assertFalse(dest.exists())

    def third_party(self):
        proxy=self.folder/"winmm.dll"
        proxy.write_bytes(b"MZ...OptiScaler.dll...OptiScaler.ini")
        (self.folder/"OptiScaler.ini").write_bytes(b"settings")
        folder=self.folder/"OptiScaler"
        folder.mkdir()
        (folder/"libxess.dll").write_bytes(b"MZxess")
        return proxy

    def fsr_manifest(self):
        import json
        proxy=self.third_party()
        files={"OptiScaler.ini":b"; OptiScaler settings","OptiScaler/libxess.dll":b"MZxess",
               "OptiScaler/amdxcffx64.dll":b"MZamd","OptiScaler/amdvkffx64.dll":b"MZvk",
               "OptiScaler/amd_fidelityfx_loader_dx12.dll":b"MZdx12",
               "OptiScaler/amd_fidelityfx_loader_vk.dll":b"MZloader",
               "OptiScaler/custom/Custom Plugins README.txt":b"OptiScaler Plugin SDK",
               "Licenses/XeSS_LICENSE.txt":b"Intel Simplified Software License"}
        for n,b in files.items():
            (self.folder/n).parent.mkdir(exist_ok=True,parents=True)
            (self.folder/n).write_bytes(b)
        meta=dict(created=[proxy.name,*files],proxy=proxy.name,backups=[],reshade=False,
                  exe_name="Game.exe",opti_build="OptiScaler_v10")
        path=self.folder/".fsr4lite/manifest.json"
        path.parent.mkdir()
        path.write_text(json.dumps(meta))
        return path,meta

    def legacy_marker(self,**changes):
        import json
        meta=dict(appid="45",target_dir=str(self.folder.resolve()),dll_name="dxgi.dll",
                  backed_up_files=[],optiscaler_version="0.9.3-final.20260618",
                  original_launch_options="--obsolete",managed_files=[{"path":str(self.folder/"Game.exe")}])
        meta.update(changes)
        path=self.folder/"FRAMEGEN_PATCH"
        path.write_text(json.dumps(meta))
        return path

    def external_backup_fixture(self,legacy=False):
        self.fsr_manifest()
        (self.folder/"OptiScaler.log").write_text("OptiScaler v10")
        line = "WINEDLLOVERRIDES=winmm=n,b %command% --launcher-skip"
        preview = main.external_action("45",line,"opti","")
        main.external_action("45",line,"opti",preview["token"])
        root, = (self.home/"external-backups").iterdir()
        if legacy:
            old = json.loads((root/"restore.json").read_bytes())
            del old["retention"]
            (root/"restore.json").write_text(json.dumps(old))
            (root/"complete").unlink()
        return root

    def backups(self,token=""):
        return asyncio.run(main.Plugin().cleanup_backups(token))

    def test_external_backup_legacy_preview_confirm_and_preferences(self):
        root = self.external_backup_fixture(legacy=True)
        ini = root/"files/OptiScaler.ini"
        prefs = ini.read_bytes()
        before = games.cleanup.tree_stamp(root)
        report = self.backups()
        self.assertEqual(report["count"],1)
        self.assertEqual(report["apps"],["45"])
        self.assertGreater(report["bytes"],0)
        self.assertEqual(before,games.cleanup.tree_stamp(root))
        self.assertEqual(self.backups("wrong"),dict(error="changed"))
        self.assertEqual(before,games.cleanup.tree_stamp(root))
        self.assertEqual(self.backups(report["token"]),report)
        self.assertEqual(ini.read_bytes(),prefs)
        self.assertTrue((root/"preferences.json").exists())
        self.assertFalse((root/"files/OptiScaler.log").exists())
        self.assertFalse((root/"files/winmm.dll").exists())
        self.assertFalse((root/"restore.json").exists())
        self.assertEqual(self.backups()["count"],0)
        self.assertEqual(self.backups(report["token"]),dict(error="changed"))
        self.assertTrue(self.dll.exists())

    def test_external_backup_waits_for_verified_replacement(self):
        root = self.external_backup_fixture()
        plugin = main.Plugin()
        line = self.apply("--launcher-skip")
        self.assertFalse(asyncio.run(plugin.confirm_launch("45","--launcher-skip")))
        self.assertEqual(self.backups()["count"],0)
        self.assertTrue((root/"restore.json").exists())
        with patch.object(main.diagnostics,"health",return_value=("missing",True)):
            self.assertTrue(asyncio.run(plugin.confirm_launch("45",line)))
            self.assertEqual(self.backups()["count"],0)
        self.assertTrue((root/"restore.json").exists())
        self.assertTrue(asyncio.run(plugin.confirm_launch("45",line)))
        self.assertFalse((root/"restore.json").exists())
        self.assertTrue((root/"files/OptiScaler.ini").exists())
        self.assertTrue((self.folder/"dxgi.dll").exists())
        self.assertEqual(main.diagnostics.health(self.home,main.state("45")[1]["opti"]),("",False))

    def test_external_backup_legacy_never_automatic(self):
        root = self.external_backup_fixture(legacy=True)
        line = self.apply("--launcher-skip")
        self.assertTrue(asyncio.run(main.Plugin().confirm_launch("45",line)))
        self.assertTrue((root/"restore.json").exists())
        self.assertEqual(self.backups()["count"],1)

    def test_external_backup_pending_conflict_modified_and_unknown(self):
        root = self.external_backup_fixture()
        report = self.backups()
        self.assertEqual(report["count"],1)
        self.file.parent.mkdir(exist_ok=True)
        for file in (self.file.parent/"external-45.json",self.file.parent/"external-45-conflict-abcdef.json",
                     root/"files/custom.dll",root/"user.txt"):
            file.write_bytes(b"personal")
            self.assertEqual(self.backups()["count"],0)
            self.assertEqual(self.backups(report["token"]),dict(error="changed"))
            self.assertEqual(file.read_bytes(),b"personal")
            file.unlink()
        self.assertEqual(self.backups()["count"],1)
        proxy = root/"files/winmm.dll"
        proxy.write_bytes(proxy.read_bytes()+b"changed")
        self.assertEqual(self.backups(report["token"]),dict(error="changed"))
        self.assertEqual(self.backups()["count"],0)
        self.assertTrue(proxy.exists())

    def test_external_backup_incomplete_and_malformed(self):
        root = self.external_backup_fixture()
        (root/"complete").unlink()
        self.assertEqual(self.backups()["count"],0)
        for raw in [b"{}",b"[1]",b"broken",b'{"folder":"x","launch":"","files":{"../personal.dll":"x"}}']:
            (root/"restore.json").write_bytes(raw)
            self.assertEqual(self.backups()["count"],0)
        self.assertTrue((root/"files/winmm.dll").exists())

    def test_external_backup_rollback(self):
        root = self.external_backup_fixture()
        files = {f.relative_to(root):f.read_bytes() for f in root.rglob("*") if f.is_file()}
        report = self.backups()
        with patch.object(games.cleanup.FileSwap,"publish",side_effect=OSError):
            self.assertEqual(self.backups(report["token"]),dict(error="failed"))
        self.assertEqual({f.relative_to(root):f.read_bytes() for f in root.rglob("*") if f.is_file()},files)

    def test_external_backup_hardlink_protected(self):
        root = self.external_backup_fixture()
        link = self.home/"personal.dll"
        link.hardlink_to(root/"files/winmm.dll")
        self.assertEqual(self.backups()["count"],0)
        self.assertTrue(link.exists())

    def test_legacy_marker_only(self):
        marker=self.legacy_marker()
        content=marker.read_bytes()
        line="WINEDLLOVERRIDES=other=n,b %command% -dx12"
        self.assertTrue(main.external.inspect(self.game,line,{})["opti"])
        preview=main.external_action("45",line,"opti","")
        self.assertEqual(preview["files"],["FRAMEGEN_PATCH"])
        self.assertEqual(preview["launch"],line)
        main.external_action("45",line,"opti",preview["token"])
        backup,=(self.home/"external-backups").iterdir()
        self.assertEqual((backup/"files/FRAMEGEN_PATCH").read_bytes(),content)
        self.assertFalse(marker.exists())
        self.assertFalse(main.external.inspect(self.game,line,{}))
        self.assertTrue((self.folder/"Game.exe").is_file())
        self.apply()

    def test_legacy_and_fsr_manifest(self):
        manifest,_=self.fsr_manifest()
        marker=self.legacy_marker()
        mod=self.folder/"dxgi.dll"
        mod.write_bytes(b"MZ unrelated mod")
        line="WINEDLLOVERRIDES=winmm,dxgi=n,b %command%"
        preview=main.external_action("45",line,"opti","")
        self.assertIn("FRAMEGEN_PATCH",preview["files"])
        self.assertIn("dxgi=n,b",preview["launch"])
        main.external_action("45",line,"opti",preview["token"])
        self.assertFalse(marker.exists() or manifest.exists())
        self.assertEqual(mod.read_bytes(),b"MZ unrelated mod")

    def test_legacy_proxy_and_stale_preview(self):
        proxy=self.third_party()
        marker=self.legacy_marker(dll_name=proxy.name)
        preview=main.external_action("45","","opti","")
        self.assertIn(proxy.name,preview["files"])
        marker.write_bytes(marker.read_bytes()+b" ")
        with self.assertRaises(ValueError):
            main.external_action("45","","opti",preview["token"])
        self.assertTrue(marker.exists() and proxy.exists())

    def test_legacy_refuse_unsafe_marker_before_cleaning(self):
        proxy=self.third_party()
        for changes in (dict(appid="46"),dict(backed_up_files=["dxgi.dll"]),
                        dict(target_dir=str(self.home)),dict(dll_name="../dxgi.dll")):
            self.legacy_marker(**changes)
            with self.assertRaisesRegex(ValueError,"FRAMEGEN_PATCH"):
                main.external_action("45","","opti","")
        self.legacy_marker().write_bytes(b"{")
        with self.assertRaisesRegex(ValueError,"FRAMEGEN_PATCH"):
            main.external_action("45","","opti","")
        self.assertTrue(proxy.exists())

    def test_external_recovery_fences_delayed_commit(self):
        plugin = main.Plugin()
        line = "mako-launch -- %command%"
        def call(step,token="",op=""):
            return asyncio.run(plugin.external_cleanup("45",line,"mako",token,step,op))
        token = call("preview")["token"]
        operation = call("prepare",token)["operation"]
        self.assertEqual(asyncio.run(plugin.game("45"))["cleanupOperation"],operation)
        self.assertIn("error",call("prepare",token))
        self.assertIn("error",call("commit",op="other"))
        result = call("resolve",op=operation)
        self.assertEqual(result,dict(phase="cancelled",current=line,launch=""))
        self.assertIn("error",call("commit",op=operation))
        self.assertEqual(call("ack",op=operation),{})
        self.assertFalse(main.external_journal("45").exists())

    def test_external_recovery_after_success_and_changed_files(self):
        manifest,meta=self.fsr_manifest()
        line="WINEDLLOVERRIDES=winmm=n,b %command%"
        def prepare():
            token=main.external_action("45",line,"opti","")["token"]
            return main.external_action("45",line,"opti",token,prepare=True)["operation"]
        operation=prepare()
        original=manifest.read_bytes()
        manifest.write_bytes(original+b" ")
        self.assertEqual(main.external_step("45",operation,"resolve")["phase"],"conflict")
        main.external_step("45",operation,"ack")
        self.assertTrue(list(self.file.parent.glob("external-45-conflict-*.json")))
        manifest.write_bytes(original)
        operation=prepare()
        main.external_step("45",operation,"commit")
        self.assertFalse(manifest.exists())
        self.assertEqual(main.external_step("45",operation,"resolve")["phase"],"done")
        with self.assertRaises(ValueError):
            main.external_step("45",operation,"commit")
        main.external_step("45",operation,"ack")
        self.assertFalse(main.external_journal("45").exists())

    def test_manifest_cleanup_and_exact_original(self):
        self.apply("--launcher-skip",False)
        before=self.file.read_bytes()
        manifest,meta=self.fsr_manifest()
        (self.folder/"OptiScaler.log").write_text("OptiScaler v10")
        line="WINEDLLOVERRIDES=winmm=n,b %command% --launcher-skip"
        preview=main.external_action("45",line,"opti","")
        self.assertEqual(preview["launch"],"--launcher-skip")
        self.assertEqual(set(preview["files"]),set(meta["created"]+["OptiScaler.log",".fsr4lite/manifest.json"]))
        self.assertTrue(manifest.exists())
        main.external_action("45",line,"opti",preview["token"])
        self.assertEqual(before,self.file.read_bytes())
        self.assertEqual([p.name for p in self.folder.iterdir()],["Game.exe"])
        backup,=(self.home/"external-backups").iterdir()
        self.assertTrue((backup/"files/.fsr4lite/manifest.json").is_file())
        self.assertFalse(main.external.inspect(self.game,"--launcher-skip",{}))
        self.assertIn("WINEDLLOVERRIDES",self.apply("--launcher-skip"))

    def test_manifest_rejects_bad_entries_or_unsupported_backups(self):
        import json
        path,meta=self.fsr_manifest()
        (self.folder/"personal.dll").write_bytes(b"MZpersonal")
        for update in (dict(created=meta["created"]+["personal.dll"]),dict(created=meta["created"]+["../other.dll"]),
                       dict(created=meta["created"]+["Game.exe"]),dict(created=meta["created"]+["winmm.dll"]),
                       dict(reshade=True),dict(backups=["dxgi.dll.bak"]),dict(exe_name="other.exe"),
                       dict(proxy="personal.dll"),dict(created=["OptiScaler.ini"])):
            with self.subTest(update=update):
                path.write_text(json.dumps(dict(meta,**update)))
                with self.assertRaises(ValueError):
                    main.external_action("45","","opti","")
        path.write_text("{")
        with self.assertRaises(ValueError):
            main.external_action("45","","opti","")
        self.assertTrue((self.folder/"winmm.dll").is_file())

    def test_manifest_user_files_untouched_and_stale_preview(self):
        manifest,_=self.fsr_manifest()
        mod=self.folder/"OptiScaler/custom/my.asi"
        mod.write_bytes(b"personal")
        native=self.folder/"amd_fidelityfx_loader_dx12.dll"
        native.write_bytes(b"MZnative")
        other=self.folder/"Licenses/other.txt"
        other.write_bytes(b"license")
        plan=main.external_action("45","","opti","")
        manifest.write_text(manifest.read_text()+" ")
        with self.assertRaises(ValueError):
            main.external_action("45","","opti",plan["token"])
        token=main.external_action("45","","opti","")["token"]
        main.external_action("45","","opti",token)
        for file in (mod,native,other):
            self.assertTrue(file.is_file())

    def test_known_launch_does_not_override_user_edits(self):
        self.apply("--skip",False)
        self.third_party()
        for suffix,expected in [("--skip","--skip"),("--skip -new","%command% --skip -new"),
                                ("--custom","%command% --custom"),("","")]:
            line=("WINEDLLOVERRIDES=winmm=n,b %command% "+suffix).strip()
            self.assertEqual(main.external_action("45",line,"opti","")["launch"],expected)
        self.assertEqual(main.external.restore_known("%command% -x","  -x  "),"  -x  ")
        self.assertEqual(main.external.restore_known("%command% -x",None),"%command% -x")

    def test_external_optiscaler_selective_recovery(self):
        proxy=self.third_party()
        mod=self.folder/"OptiScaler"/"private.lua"
        mod.write_bytes(b"mod")
        native=self.folder/"amd_fidelityfx_upscaler_dx12.dll"
        native.write_bytes(b"game")
        line='WINEDLLOVERRIDES="winmm=n,b;other=n" SteamDeck=0 MAKO_PROFILE=abc /tmp/mako-launch -- %command% --skip'
        check=asyncio.run(main.Plugin().game("45",False,line))
        self.assertEqual(check["external"],{"opti":True,"mako":True})
        with self.assertRaises(ValueError):
            self.apply()
        self.assertEqual(main.integration_list(),[])
        plan=main.external_action("45",line,"opti","")
        self.assertEqual(len(plan["files"]),3)
        self.assertTrue(proxy.exists())
        result=main.external_action("45",line,"opti",plan["token"])
        self.assertEqual(result["launch"],"WINEDLLOVERRIDES=other=n MAKO_PROFILE=abc /tmp/mako-launch -- %command% --skip")
        self.assertFalse(proxy.exists() or self.file.exists())
        self.assertEqual(mod.read_bytes(),b"mod")
        self.assertEqual(native.read_bytes(),b"game")
        backup,=(self.home/"external-backups").iterdir()
        self.assertEqual((backup/"files/OptiScaler.ini").read_bytes(),b"settings")
        self.assertEqual(main.external.rewrite(result["launch"],"mako"),"WINEDLLOVERRIDES=other=n %command% --skip")

    def test_external_layer_does_not_remove_other_layers(self):
        line="VK_INSTANCE_LAYERS=VK_LAYER_OTHER:VK_LAYER_MAKO_FG LD_PRELOAD=/a/libmako-fg.so:/other.so %command%"
        self.assertEqual(main.external.rewrite(line,"mako"),"VK_INSTANCE_LAYERS=VK_LAYER_OTHER LD_PRELOAD=/other.so %command%")
        self.assertEqual(main.external.rewrite(line,"opti"),line)

    def test_external_skips_another_optimako_profile(self):
        self.third_party()
        (self.folder/"OptiScaler/.optimako-owned").touch()
        with self.assertRaises(ValueError):
            main.external_action("45","","opti","")

    def test_external_stale_or_running(self):
        proxy=self.third_party()
        plan=main.external_action("45","","opti","")
        with patch.object(games.Target,"_is_game_running",return_value=True),self.assertRaises(ValueError):
            main.external_action("45","","opti",plan["token"])
        proxy.write_bytes(b"changed")
        with self.assertRaises(ValueError):
            main.external_action("45","","opti",plan["token"])
        self.assertEqual(proxy.read_bytes(),b"changed")

    def test_external_homonyms_are_not_removable(self):
        fake=self.folder/"OptiScaler.dll"
        fake.write_bytes(b"personal")
        with self.assertRaisesRegex(ValueError,"ambigus"):
            main.external_action("45","","opti","")
        self.third_party()
        (self.folder/"OptiScaler/libxess.dll").write_bytes(b"personal")
        plan=main.external_action("45","","opti","")
        self.assertEqual(plan["files"],["OptiScaler.ini","winmm.dll"])
        main.external_action("45","","opti",plan["token"])
        self.assertEqual(fake.read_bytes(),b"personal")
        self.assertEqual((self.folder/"OptiScaler/libxess.dll").read_bytes(),b"personal")

    def test_external_failed_first_restore_continues(self):
        self.apply("--previous",False)
        proxy=self.third_party()
        line="WINEDLLOVERRIDES=winmm=n,b SteamDeck=0 %command%"
        token=main.external_action("45",line,"opti","")["token"]
        op=main.external_action("45",line,"opti",token,prepare=True)["operation"]
        copy=main.external.shutil.copy2
        def faulty(src,dest):
            if "external-backups" in src.parts and src.name=="OptiScaler.ini":
                raise OSError("copy failed")
            return copy(src,dest)
        with self.fail_manifest(),patch.object(main.external.shutil,"copy2",side_effect=faulty):
            with self.assertRaisesRegex(ValueError,"disk full.*OptiScaler.ini.*copy failed"):
                main.external_step("45",op,"commit")
        self.assertTrue(proxy.is_file())
        self.assertEqual((self.folder/"OptiScaler/libxess.dll").read_bytes(),b"MZxess")
        result=main.external_step("45",op,"resolve")
        self.assertEqual(result["phase"],"conflict")
        backup,=(self.home/"external-backups").iterdir()
        self.assertIn(backup.name,result["detail"])
        self.assertEqual((backup/"files/OptiScaler.ini").read_bytes(),b"settings")

    def test_external_restore_preserves_concurrent_file(self):
        self.third_party()
        files=main.external.plan(self.game,"",{},"opti")["files"]
        def fail():
            (self.folder/"OptiScaler.ini").write_bytes(b"new")
            raise OSError("commit failed")
        with self.assertRaisesRegex(ValueError,"commit failed.*réapparu"):
            main.external.preserve(self.home,"45",self.folder,files,"",fail)
        self.assertEqual((self.folder/"OptiScaler.ini").read_bytes(),b"new")
        self.assertTrue((self.folder/"winmm.dll").is_file())

    def test_external_rollback(self):
        # A changed personal option forces a profile write after removal.
        self.apply("--previous",False)
        proxy=self.third_party()
        line="WINEDLLOVERRIDES=winmm=n,b SteamDeck=0 %command%"
        preview=main.external_action("45",line,"opti","")
        self.assertEqual(preview["launch"],"")
        with self.fail_manifest(),self.assertRaises(OSError):
            main.external_action("45",line,"opti",preview["token"])
        self.assertTrue(proxy.exists())
        self.assertEqual((self.folder/"OptiScaler.ini").read_bytes(),b"settings")

    def test_external_mako_wrappers(self):
        for wrapper in ['"/path with spaces/mako-launch" --','mako-run --profile game --',
                        'MAKO_PROFILE=game /path/mako-run','MAKO_LAUNCH_CONFIG="/a b" mako-launch',
                        'env MAKO_PROFILE=test bash "/other/mako-wrapper.sh" --']:
            line=wrapper+' %command% --skip "personal settings"'
            with self.assertRaises(ValueError):
                games.options(line,"45","mako-launch",False,True)
            self.assertEqual(main.external.rewrite(line,"mako"),'%command% --skip "personal settings"')
        self.assertEqual(main.external.rewrite("mako-run %command%","mako"),"")
        self.assertEqual(main.external.rewrite("MANGOHUD=1 mako-launch -- %command%","mako"),"MANGOHUD=1 %command%")
        self.assertEqual(main.external.rewrite("optiscaler.sh %command%","opti"),"")
        with self.assertRaises(ValueError):
            main.external.rewrite("mako-launch --other 1 %command%","mako")
        for value in ["%command% --title mako-run","/other/script %command%","WINEDLLOVERRIDES=dxgi=n,b %command%"]:
            self.assertEqual(main.external.rewrite(value,"opti"),value)
            self.assertEqual(main.external.rewrite(value,"mako"),value)

    def test_foreign_mako_and_managed_opti(self):
        original='MAKO_PROFILE=X /custom/mako-launch -- %command% --skip'
        line=self.apply(original)
        self.assertTrue(asyncio.run(main.Plugin().confirm_launch("45",line)))
        with self.assertRaises(ValueError):
            main.external_action("45",line,"opti","")
        preview=main.external_action("45",line,"mako","")
        result=main.external_action("45",line,"mako",preview["token"])
        self.assertEqual(result["launch"],games.override("dxgi.dll")+"%command% --skip")
        self.assertTrue((self.folder/"dxgi.dll").exists())
        self.assertEqual(self.apply(result["launch"],False),"%command% --skip")

    def test_foreign_opti_and_managed_mako(self):
        proxy=self.third_party()
        original='WINEDLLOVERRIDES=winmm=n,b SteamDeck=0 %command% --skip'
        with patch.object(games,"profile",side_effect=lambda *a,**kw:(self.conf/"optimako-45.toml").touch()):
            line=self.apply(original,False,True)
        self.assertTrue(asyncio.run(main.Plugin().confirm_launch("45",line)))
        self.assertTrue(proxy.exists())
        preview=main.external_action("45",line,"opti","")
        result=main.external_action("45",line,"opti",preview["token"])
        self.assertIn("MAKO_PROFILE=",result["launch"])
        self.assertFalse(proxy.exists())
        self.assertEqual(self.apply(result["launch"],False),"%command% --skip")

    def test_external_renamed_proxy_or_unrelated_mod(self):
        alt=self.folder/"custom.dll"
        alt.write_bytes(b"MZ"+"OptiScaler.dll OptiScaler.ini".encode("utf-16le"))
        (self.folder/"version.dll").write_bytes(b"MZ ReShade mentions OptiScaler.ini")
        line="WINEDLLOVERRIDES=custom=n,b %command%"
        plan=main.external_action("45",line,"opti","")
        self.assertEqual(plan["files"],["custom.dll"])
        self.assertEqual(plan["launch"],"")
        self.assertFalse(main.external.is_proxy(self.folder/"version.dll"))

    def test_orphan_incomplete_steam_files(self):
        m=main.maintenance
        root=self.home/".local/share/Steam"
        self.file.parent.mkdir(exist_ok=True)
        for app,relative,raw in (
            ("45","steamapps/appmanifest_45.acf",b'"AppState" {'),
            ("3123456789","userdata/42/config/shortcuts.vdf",b"\x00shortcuts\x00"),
        ):
            with self.subTest(app=app):
                path=root/relative
                path.parent.mkdir(parents=True,exist_ok=True)
                profile=self.file.parent/f"game-{app}.json"
                profile.write_text('{"name":"old"}')
                token=games.amd.sha256_file(profile)
                path.write_bytes(raw)
                if app=="45":
                    self.assertEqual(m.orphans(self.home,self.file.parent,lambda:{}),[])
                else:
                    with self.assertRaises(ValueError):
                        m.orphans(self.home,self.file.parent,lambda:{})
                with self.assertRaises(ValueError):
                    m.forget(self.home,self.file.parent,lambda:{},app,token)
                self.assertTrue(profile.exists())
                path.unlink()
                self.assertEqual([x["id"] for x in m.orphans(self.home,self.file.parent,lambda:{})],[app])
                profile.unlink()

    def test_unreadable_shortcuts_are_not_proof_of_removal(self):
        path=self.home/".local/share/Steam/userdata/42/config/shortcuts.vdf"
        path.parent.mkdir(parents=True)
        for suffix in (b"",b"\x000\x00\x08\x08",b"\x000\x00\x08\x08\x08",b"\x08\x08\x08"):
            path.write_bytes(b"\x00shortcuts\x00"+suffix)
            with self.assertRaises(ValueError):
                shortcuts.all_shortcuts(self.home,strict=True)
        path.write_bytes(b"\x00shortcuts\x00\x08\x08")
        self.assertEqual(shortcuts.all_shortcuts(self.home,strict=True),[])

    def test_removed_windows_shortcut(self):
        app="3123456789"
        main.CACHE=self.home/"cache"
        main.CACHE.mkdir()
        self.bundle.rename(main.CACHE/"opti")
        self.game.update(appid=app,non_steam=True)
        main.records.return_value={app:self.game}
        main.apply(app,"--skip",True,False,2,"balanced")
        plugin=main.Plugin()
        main.records.return_value={}
        mod=self.folder/"private.lua"
        mod.write_bytes(b"mine")
        with patch.object(main.shortcuts,"all_shortcuts",return_value=[]),patch.object(steam_library,"installed_games",return_value=[]):
            row,=asyncio.run(plugin.orphan_profiles())
            self.assertTrue(row["shortcutCleanup"])
            self.assertTrue(asyncio.run(plugin.forget_profile(app,row["token"])))
            self.assertTrue(asyncio.run(plugin.cleanup_shortcut(app,"stale")))
            main.records.return_value={app:self.game}
            self.assertTrue(asyncio.run(plugin.cleanup_shortcut(app,row["token"])))
            main.records.return_value={}
            self.assertEqual(asyncio.run(plugin.cleanup_shortcut(app,row["token"])),"")
            self.assertFalse((self.folder/"dxgi.dll").exists())
            self.assertTrue(mod.is_file())
            self.assertFalse(main.state(app)[1]["opti"])
            self.assertFalse(asyncio.run(plugin.orphan_profiles())[0]["shortcutCleanup"])

    def test_keep_manual_changes(self):
        with patch.object(games,"profile",side_effect=lambda *a,**kw:(self.conf/"optimako-45.toml").touch()):
            line=self.apply("env FLAG=1 %command% --a",mako=True)
        self.assertEqual(self.apply(line+" --b",False),"env FLAG=1 %command% --a --b")

    def test_preserve_foreign_mako(self):
        line="MAKO_PROFILE=legion-555 /custom/mako-launch %command% --arg"
        self.assertEqual(self.apply(line,False),line)
        with self.assertRaises(ValueError):
            self.apply(line,False,True)

    def test_steam_update_in_progress(self):
        self.game["settled"]=False
        with self.assertRaises(ValueError):
            self.apply()

    def test_manifest_validation(self):
        steam=self.home/".local/share/Steam/steamapps"
        (steam/"common").mkdir(parents=True)
        f=steam/"appmanifest_45.acf"
        for app,folder in (("45",".."),("46","Game"),("45","../Game")):
            f.write_text(f'"appid" "{app}"\n"name" "Game"\n"installdir" "{folder}"')
            self.assertFalse(steam_library.installed_games(self.home,"45",[]))

    def test_deep_vdf(self):
        with self.assertRaises(ValueError):
            shortcuts.read_binary_vdf(b"\0a\0"*50)

    def test_concurrent_mako_edit_is_preserved(self):
        conf=self.conf/"optimako-45.toml"
        conf.write_bytes(b"prior")
        def concurrent(*args,**kwargs):
            conf.write_bytes(b"external")
            raise ValueError("profile changed")
        with patch.object(games,"profile",side_effect=concurrent),self.assertRaises(ValueError):
            self.apply(mako=True)
        self.assertEqual(conf.read_bytes(),b"external")
        self.assertFalse((self.folder/"dxgi.dll").exists())

    def test_profile_preserves_following_tables(self):
        (self.runner.parent/"mako-cli").touch()
        conf=self.conf/"conf.toml"
        conf.write_text('[[profile]]\nname = "optimako-45"\nmultiplier = 3\n[other]\nkey = true\n')
        with patch.object(games.subprocess,"run") as run:
            run.return_value.returncode=0
            games.profile(self.home,"45",2,"balanced")
        self.assertIn("[other]\nkey = true",conf.read_text())
        self.assertEqual(conf.read_text().count("optimako-45"),1)

    def test_non_rt_blocked_before_modifying_files(self):
        for app in ("883710","952060","418370"):
            game=dict(self.game,appid=app,ref_mode=main.ref.plan(app),branch="dx11_non-rt")
            with self.subTest(app=app), patch.object(main,"records",return_value={app:game}):
                self.assertIn("non-RT",main.diagnostics.preflight(self.home,app,"",{},True,False,"dxgi.dll",main.records))
                with self.assertRaisesRegex(ValueError,"non-RT"):
                    main.apply(app,"",True,False,2,"balanced")
                self.assertFalse((main.SETTINGS/f"game-{app}.json").exists())
                self.assertEqual(list(self.folder.iterdir()),[self.folder/"Game.exe"])

    def test_picker_does_not_probe_every_game(self):
        with patch.object(main.steam_library,"installed_games",return_value=[self.game]), \
                patch.object(shortcuts,"all_shortcuts",return_value=[]), \
                patch.object(main.compatibility,"is_native",return_value=False) as probe:
            self.assertEqual(list(records()),["45"])
            probe.assert_not_called()
            self.assertFalse(records("45")["45"]["native"])
            probe.assert_called_once()

    def test_missing_and_changed_dll(self):
        line=self.apply()
        dll=self.folder/"OptiScaler"/self.dll.name
        def status():
            return asyncio.run(main.Plugin().game("45"))
        self.assertFalse(status()["note"])
        dll.unlink()
        self.assertTrue(status()["repair"])
        self.assertEqual(self.apply(line),line)
        self.assertFalse(status()["note"])
        dll.write_bytes(b"mine")
        self.assertFalse(status()["repair"])
        self.assertIn(dll.name,status()["note"])

    def test_preflight_leaves_game_untouched(self):
        (self.folder/"dxgi.dll").write_bytes(b"mine")
        async def check(line,hook):
            return await main.Plugin().preflight("45",line,True,False,hook)
        self.assertIn("dxgi.dll",asyncio.run(check("","dxgi.dll")))
        self.assertIn("Conflit",asyncio.run(check("WINEDLLOVERRIDES=x=n %command%","version.dll")))
        self.assertIn("Conflit possible",asyncio.run(check("","version.dll")))
        self.assertFalse(self.file.exists())

    def test_reset_one_game(self):
        ini=self.bundle/"OptiScaler.ini"
        ini.write_text("Sharpness=auto\n")
        seal_fixture(self.bundle)
        line=self.apply("--launcher-skip")
        (self.folder/"OptiScaler.ini").write_text("Sharpness=0.8\n")
        other=self.file.parent/"game-88.json"
        other.write_text("untouched")
        restored=main.apply("45",line,True,True,4,"quality",True,reset=True)["launch"]
        self.assertEqual(restored,"--launcher-skip")
        profile=asyncio.run(main.Plugin().game("45"))
        self.assertFalse(profile["opti"] or profile["mako"] or profile["hdr"])
        self.assertEqual((profile["factor"],profile["mode"]),(2,"balanced"))
        self.apply(restored)
        self.assertEqual((self.folder/"OptiScaler.ini").read_text(),"Sharpness=auto\n")
        self.assertEqual(other.read_text(),"untouched")

    def test_runtime_snapshot(self):
        proc=self.home/"proc"
        (proc/"99").mkdir(parents=True)
        (proc/"99/cmdline").write_bytes(b"S:\\folder\\Game.exe\0")
        (proc/"99/maps").write_text("abcd r-x 0 0 0 "+str((self.folder/"dxgi.dll").resolve()).replace("\\","/")+"\n")
        if sys.platform!="win32":
            self.assertEqual(main.diagnostics.mapped(self.folder,["dxgi.dll"],proc),{"dxgi.dll"})
        self.apply()
        data=main.state("45")[1]
        data["mako"]=True
        active=dict(frame_generation_active=True,applied=dict(frame_generation_enabled=True,multiplier=2))
        with patch.object(main.diagnostics,"mapped",return_value={"dxgi.dll"}),patch.object(games,"live_session",return_value=active):
            snapshot=main.diagnostics.inspect(self.home,self.home,"45",data,True)
            self.assertEqual(snapshot["loaded"],["MAKO","OptiScaler"])
            self.assertEqual(snapshot["indicators"],{"OptiScaler":True,"FSR 4 Lite":False})
            live=snapshot["live"]
            self.assertIn("MAKO ×2",live)
            self.assertIn("OptiScaler chargé",live)

        lite="OptiScaler/"+main.diagnostics.amd.UPSCALER
        with patch.object(main.diagnostics,"mapped",return_value={"dxgi.dll",lite}) as scan,patch.object(games,"live_session",return_value={"applied":{}}):
            snapshot=main.diagnostics.inspect(self.home,self.home,"45",data,True)
            self.assertIn(lite,scan.call_args.args[1])
            self.assertEqual(snapshot["loaded"],["MAKO","FSR 4 Lite chargé"])
            self.assertEqual(snapshot["indicators"],{"OptiScaler":True,"FSR 4 Lite":True})
            scan.assert_called_once()
            self.assertFalse(snapshot["issues"])
        with patch.object(main.diagnostics,"mapped",return_value=set()),patch.object(games,"live_session",return_value={}):
            snapshot=main.diagnostics.inspect(self.home,self.home,"45",data,True)
            self.assertFalse(snapshot["loaded"])
            self.assertEqual(snapshot["indicators"],{"OptiScaler":False,"FSR 4 Lite":False})
            self.assertEqual(snapshot["issues"],["OptiScaler non détecté","MAKO non détecté"])

    def test_hook_change_revalidates_installed_dll(self):
        line=self.apply()
        dll=self.folder/"OptiScaler"/self.dll.name
        dll.write_bytes(b"personal")
        with self.assertRaises(ValueError):
            self.apply(line,hook="winmm.dll")
        self.assertEqual(dll.read_bytes(),b"personal")
        self.assertTrue((self.folder/"dxgi.dll").exists())

    def test_update_preserves_late_changes(self):
        line=self.apply()
        manifest=self.file.read_bytes()
        (self.bundle/"version").write_text("0.9.6")
        seal_fixture(self.bundle)
        for name in ("OptiScaler/new-mod.dll","OptiScaler.ini","dxgi.dll"):
            with self.subTest(name=name):
                target=self.folder/name
                prior=target.read_bytes() if target.exists() else None
                def late_change(*args):
                    if running.call_count==2:
                        target.write_bytes(b"personal")
                    return False
                with patch.object(games.Target,"_is_game_running",side_effect=late_change) as running:
                    with self.assertRaises(ValueError):
                        self.apply(line)
                self.assertEqual(target.read_bytes(),b"personal")
                self.assertEqual(self.file.read_bytes(),manifest)
                if prior is None:
                    target.unlink()
                else:
                    target.write_bytes(prior)

    def test_repair_does_not_remove_new_hook(self):
        line=self.apply()
        proxy=self.folder/"dxgi.dll"
        proxy.unlink()
        def restore(*args):
            if running.call_count==2:
                proxy.write_bytes(b"personal")
            return False
        with patch.object(games.Target,"_is_game_running",side_effect=restore) as running:
            with self.assertRaises(ValueError):
                self.apply(line)
        self.assertEqual(proxy.read_bytes(),b"personal")

    def test_uninstall_preserves_late_replacement(self):
        line=self.apply()
        dll=self.folder/"OptiScaler"/self.dll.name
        def replace(*args):
            if running.call_count==2:
                dll.write_bytes(b"personal")
            return False
        with patch.object(games.Target,"_is_game_running",side_effect=replace) as running:
            with self.assertRaises(ValueError):
                self.apply(line,False)
        self.assertEqual(dll.read_bytes(),b"personal")

    def test_profile_validation_preserves_other_profile_tables(self):
        (self.runner.parent/"mako-cli").touch()
        conf=self.conf/"conf.toml"
        conf.write_text("[[profile]]\nname = 'optimako-45'\nmultiplier = 3\n[[profile]]\nname = 'other'\n")
        with patch.object(games.subprocess,"run") as run:
            run.return_value.returncode=0
            games.profile(self.home,"45",2,"balanced")
        self.assertIn("name = 'other'",conf.read_text())
        self.assertEqual(conf.read_text().count("optimako-45"),1)

    def test_hook_arriving_during_migration_is_preserved(self):
        line=self.apply()
        target=self.folder/"winmm.dll"
        def migrate(*args):
            target.write_bytes(b"personal")
            return False
        with patch.object(games,"enable_dx11",side_effect=migrate),self.assertRaises(ValueError):
            self.apply(line,hook="winmm.dll")
        self.assertEqual(target.read_bytes(),b"personal")
        self.assertEqual((self.folder/"dxgi.dll").read_bytes(),b"proxy")

    def test_failed_hook_commit_keeps_concurrent_ini_edit(self):
        line=self.apply()
        ini=self.folder/"OptiScaler.ini"
        ini.write_text("Dx11Upscaler=auto")
        def fail(*args,**kwargs):
            ini.write_bytes(b"personal")
            raise OSError("disk full")
        with patch.object(main,"save_profile",side_effect=fail),self.assertRaises(OSError):
            self.apply(line,hook="winmm.dll")
        self.assertEqual(ini.read_bytes(),b"personal")
        self.assertEqual((self.folder/"dxgi.dll").read_bytes(),b"proxy")

    def test_failed_hook_commit_rolls_back_own_ini_edit(self):
        line=self.apply()
        ini=self.folder/"OptiScaler.ini"
        ini.write_text("Dx11Upscaler=auto")
        with self.fail_manifest(),self.assertRaises(OSError):
            self.apply(line,hook="winmm.dll")
        self.assertEqual(ini.read_text(),"Dx11Upscaler=auto")

    def test_refresh_tracks_display_without_overwriting_adaptive_target(self):
        with patch.object(main.maintenance,"refresh_rate",return_value=90) as read:
            self.assertEqual(asyncio.run(main.Plugin().game("45"))["settings"]["target"],90)
            main.apply("45","",False,False,2,"balanced",settings={"target":75})
            read.return_value=120
            settings=asyncio.run(main.Plugin().game("45"))["settings"]
            self.assertEqual((settings["target"],settings["refresh"]),(75,120))

    def test_partition_limit_roundtrip(self):
        (self.runner.parent/"mako-cli").touch()
        plugin = main.Plugin()
        opts = games.tuning(dict(refresh=120, realFps=60))
        with patch.object(games.subprocess,"run") as run, patch.object(main.asyncio,"sleep"):
            run.return_value.returncode=0
            line=main.apply("45","",False,True,2,"balanced",settings=opts)["launch"]
            self.assertTrue(asyncio.run(plugin.confirm_launch("45",line)))
            for reported,steam,limit,real in [(90,None,90,60),(40,None,40,39),(None,None,None,60),
                                              (None,48,48,47),(48,0,0,60),(40,True,40,39)]:
                session=dict(state_revision=1,display_refresh_hz=90,partitioned_output_limit_fps=reported)
                applied=dict(frame_generation_enabled=True,adaptive=False,multiplier=2,
                             partitioned_real_fps=real,base_fps_cap=0,gpu_headroom_percent=0)
                with patch.object(games,"live_session",side_effect=[session,dict(session,state_revision=2,applied=applied)]):
                    result=asyncio.run(plugin.live_mako("45",2,"quality",opts,steam_limit=steam))
                self.assertEqual(result,dict(outputLimit=limit,refresh=90,appliedReal=real,appliedMultiplier=2))
                saved=main.state("45")[1]["settings"]
                self.assertEqual((saved["realFps"],saved["refresh"]),(60,90))
                self.assertIn(f"partitioned_real_fps = {real}\n",(self.conf/"optimako-45.toml").read_text())

    def test_steam_event_only_writes_changed_active_partition(self):
        plugin = main.Plugin()
        opts = games.tuning(dict(refresh=144, realFps=72))
        data = dict(mako=True, factor=2, settings=opts)
        applied = dict(frame_generation_enabled=True, multiplier=2, partitioned_real_fps=72)
        with patch.object(main,"state",return_value=(self.file,data)), patch.object(games,"profile") as write, \
                patch.object(games,"live_session",return_value=dict(applied=applied)):
            for limit in [144,0,None,True,-1]:
                asyncio.run(plugin.sync_partition("45",limit))
            write.assert_not_called()
            self.assertEqual(asyncio.run(plugin.sync_partition("45",48)),"written")
            self.assertEqual(write.call_args.kwargs["output_limit"],48)
            applied["partitioned_real_fps"]=47
            self.assertEqual(asyncio.run(plugin.sync_partition("45",0)),"written")
            self.assertEqual(opts["realFps"],72)
            data["factor"]=0
            self.assertEqual(asyncio.run(plugin.sync_partition("45",0)),"skip")
            self.assertEqual(write.call_count,2)

    def test_live_advanced_silent_after_reload_unless_conflicting(self):
        plugin = main.Plugin()
        opts = games.tuning(dict(camera="mouse",movement="left-stick",boost="extreme"))
        base = dict(state_revision=4,pid=44,applied=dict(frame_generation_enabled=True,
                    adaptive=False,multiplier=2,base_fps_cap=0,gpu_headroom_percent=0))
        async def unlocked(_):
            self.assertFalse(main.LOCK.locked())
        for revision,fields,expected in [(4,{},"Aucune nouvelle"),(5,{},""),
                (5,{"fg_camera_input":"off"},"non confirmée"),(5,{"fg_camera_input":"mouse"},""),
                (5,{"fg_motion_boost":"medium"},"non confirmée"),
                (5,{"fg_movement_input":"off"},"non confirmée")]:
            data = dict(mako=True,settings=games.tuning())
            current=dict(base,state_revision=revision,applied=dict(base["applied"]))
            current["applied"].update(fields)
            with patch.object(main,"state",return_value=(self.file,data)), patch.object(main,"save_profile"), \
                    patch.object(main.asyncio,"sleep",side_effect=unlocked), \
                    patch.object(games,"live_session",side_effect=[base,base]+[current]*11):
                result=asyncio.run(plugin.live_mako("45",2,"balanced",opts))
            if expected:
                self.assertIn(expected,result["message"])
            else:
                self.assertEqual(result,{})

    def test_profile_created_during_validation_survives_first_apply(self):
        (self.runner.parent/"mako-cli").touch()
        def concurrent(*args,**kwargs):
            self.file.parent.mkdir(exist_ok=True)
            self.file.write_bytes(b'{"original":"new","written":"new"}')
            return types.SimpleNamespace(returncode=0)
        with patch.object(games.subprocess,"run",side_effect=concurrent), self.assertRaisesRegex(ValueError,"profil a changé"):
            self.apply(opti=False,mako=True)
        self.assertEqual(main.state("45")[1]["original"],"new")
        self.assertFalse((self.conf/"conf.toml").exists())
        self.assertFalse((self.conf/"optimako-45.conf").exists())

    def test_profile_edited_during_validation_survives_apply_and_live(self):
        (self.runner.parent/"mako-cli").touch()
        plugin=main.Plugin()
        with patch.object(games.subprocess,"run") as run:
            run.return_value.returncode=0
            line=self.apply(opti=False,mako=True)
            self.assertTrue(asyncio.run(plugin.confirm_launch("45",line)))
        before={p.name:p.read_bytes() for p in self.conf.iterdir()}
        def edit(*args,**kwargs):
            data=main.state("45")[1]
            data["original"]+="new"
            self.file.write_text(main.json.dumps(data))
            return types.SimpleNamespace(returncode=0)
        with patch.object(games.subprocess,"run",side_effect=edit):
            with self.assertRaisesRegex(ValueError,"profil a changé"):
                self.apply(line,opti=False,mako=True)
            self.assertEqual(main.state("45")[1]["original"],"new")
            with patch.object(games,"live_session",return_value={"pid":45}), patch.object(main.decky,"logger",create=True):
                result=asyncio.run(plugin.live_mako("45",3,"balanced"))
            self.assertIn("profil a changé",result["error"])
            self.assertEqual(main.state("45")[1]["original"],"newnew")
        self.assertEqual({p.name:p.read_bytes() for p in self.conf.iterdir()},before)

    def test_partition_pause_does_not_save_clamped_target(self):
        (self.runner.parent/"mako-cli").touch()
        plugin = main.Plugin()
        opts = games.tuning(dict(refresh=144, realFps=72))
        with patch.object(games.subprocess,"run") as run, patch.object(main.asyncio,"sleep"):
            run.return_value.returncode=0
            line=main.apply("45","",False,True,2,"balanced",settings=opts)["launch"]
            self.assertTrue(asyncio.run(plugin.confirm_launch("45",line)))
            for factor,limit,real in [(2,48,47),(0,48,47),(2,0,72)]:
                session=dict(state_revision=1,display_refresh_hz=144)
                applied=dict(frame_generation_enabled=bool(factor),adaptive=False,multiplier=2,
                             partitioned_real_fps=real,base_fps_cap=0,gpu_headroom_percent=0)
                with patch.object(games,"live_session",side_effect=[session,dict(session,state_revision=2,applied=applied)]):
                    result=asyncio.run(plugin.live_mako("45",factor,"balanced",None,steam_limit=limit))
                self.assertEqual(result["appliedReal"],real)
                self.assertEqual(main.state("45")[1]["settings"]["realFps"],72)
                self.assertIn(f"partitioned_real_fps = {real}\n",(self.conf/"optimako-45.toml").read_text())

    def test_refresh_unavailable_keeps_saved_rate(self):
        main.apply("45","",False,False,2,"balanced",settings={"refresh":90,"target":75})
        with patch.object(main.maintenance.subprocess,"check_output",side_effect=FileNotFoundError):
            profile=asyncio.run(main.Plugin().game("45"))
        self.assertTrue(profile["refreshEstimated"])
        self.assertEqual(profile["settings"]["refresh"],90)
        self.assertEqual(profile["settings"]["target"],75)

    def test_partition_estimate_persists_until_display_detected(self):
        (self.runner.parent/"mako-cli").touch()
        plugin = main.Plugin()
        opts = games.tuning(dict(refresh=144,realFps=72))
        with patch.object(games.subprocess,"run") as run:
            run.return_value.returncode=0
            line=main.apply("45","",False,True,2,"balanced",settings=opts)["launch"]
            self.assertTrue(asyncio.run(plugin.confirm_launch("45",line)))
            with patch.object(games,"live_session",return_value={}), \
                    patch.object(main.maintenance,"refresh_rate",side_effect=[None,120]):
                result=asyncio.run(plugin.live_mako("45",2,"balanced",dict(opts,refresh=60),False))
                self.assertEqual(result,{})
                self.assertIn("partitioned_real_fps = 59\n",(self.conf/"optimako-45.toml").read_text())
                for hz,estimated in [(60,True),(120,False)]:
                    profile=asyncio.run(plugin.game("45"))
                    self.assertEqual(profile["settings"]["refresh"],hz)
                    self.assertEqual(profile["settings"]["realFps"],72)
                    self.assertEqual(profile["refreshEstimated"],estimated)

    def test_refresh_modes(self):
        for text,expected in [("gamescope connected\n  1920x1200    143.89*+",144),
                              ("eDP connected\n  900x800 60*\nDP connected primary\n  900x800 120.0 89.99*+",90),
                              ("eDP connected\n  1200x900 60.0 119.9*+",120),("",None)]:
            with patch.object(main.maintenance.subprocess,"check_output",return_value=text):
                self.assertEqual(main.maintenance.refresh_rate(),expected)

    def test_render_evidence(self):
        import os
        log=self.folder/"OptiScaler.log"
        dispatch="FSR31FeatureDx12::Evaluate Dispatch!!\n"
        log.write_text("FSR 4 loaded\n"+dispatch)
        self.assertFalse(main.diagnostics.rendering(self.folder))
        log.write_text(dispatch*4)
        for age,expected in [(-5,False),(-0.2,True),(1,True),(15,True),(16,False)]:
            with patch.object(main.diagnostics.time,"time",return_value=log.stat().st_mtime+age):
                self.assertEqual(main.diagnostics.rendering(self.folder),expected)
        os.utime(log,(1,1))
        self.assertFalse(main.diagnostics.rendering(self.folder))
        log.write_text(dispatch*4+"FSR31FeatureDx12::Evaluate _dispatch error: 1")
        with patch.object(main.diagnostics.time,"time",return_value=log.stat().st_mtime+1):
            self.assertFalse(main.diagnostics.rendering(self.folder))

    def test_injectors(self):
        (self.folder/"ReShade.ini").touch()
        self.assertIn("ReShade",main.diagnostics.preflight(self.home,"45","",{},True,False,"dxgi.dll",main.records))

    def test_repair_after_build_change(self):
        self.game["build"]="100"
        line=self.apply()
        asyncio.run(main.Plugin().confirm_launch("45",line))
        proxy=self.folder/"dxgi.dll"
        proxy.write_bytes(b"new")
        self.assertFalse(asyncio.run(main.Plugin().game("45"))["repair"])
        self.game["build"]="101"
        check=asyncio.run(main.Plugin().game("45"))
        self.assertTrue(check["repair"])
        self.assertEqual(proxy.read_bytes(),b"new")
        with self.assertRaises(ValueError):
            self.apply(line)
        with self.fail_manifest(),self.assertRaises(OSError):
            main.apply("45",line,True,False,2,"balanced",confirmed=check["replaced"])
        self.assertEqual(proxy.read_bytes(),b"new")
        main.apply("45",line,True,False,2,"balanced",confirmed=check["replaced"])
        self.assertEqual(proxy.read_bytes(),b"proxy")
        self.assertTrue(all(f.read_bytes()==b"new" for f in (self.home/"preserved").glob("*/dxgi.dll")))
        self.assertFalse(asyncio.run(main.Plugin().game("45"))["repair"])

    def test_no_repair_if_changed_again(self):
        line=self.apply()
        dll=self.folder/"OptiScaler"/self.dll.name
        dll.write_bytes(b"custom")
        confirmed=main.diagnostics.replacements(self.home,main.state("45")[1]["opti"])
        dll.write_bytes(b"custom2")
        with self.assertRaises(ValueError):
            main.apply("45",line,True,False,2,"balanced",confirmed=confirmed)
        self.assertEqual(dll.read_bytes(),b"custom2")

    def orphan_fixture(self,header=""):
        self.file.parent.mkdir(exist_ok=True)
        self.file.write_text('{"name":"old"}')
        launcher=self.conf/"optimako-45.conf"
        launcher.write_text("original")
        conf=self.conf/"conf.toml"
        conf.write_text(header+'[[profile]]\nname="optimako-45"\n[[profile]]\nname="other"\n')
        (self.runner.parent/"mako-cli").touch()
        token=games.amd.sha256_file(self.file)
        def forget():
            with patch.object(main.maintenance.steam_library,"installed_games",return_value=[]):
                main.maintenance.forget(self.home,self.file.parent,lambda:{},"45",token)
        return conf,launcher,forget

    @unittest.skipUnless(games.tomllib,"requires TOML parser")
    def test_orphan_active_quoted_key(self):
        conf,launcher,forget=self.orphan_fixture('"current_profile" = "optimako-45"\n')
        before=conf.read_bytes()
        with patch.object(games.subprocess,"run") as run:
            run.return_value.returncode=0
            with self.assertRaisesRegex(ValueError,"global actif"):
                forget()
        self.assertEqual(conf.read_bytes(),before)
        self.assertTrue(launcher.exists() and self.file.exists())

    def test_orphan_active_without_tomllib(self):
        conf,launcher,forget=self.orphan_fixture("current_profile = 'optimako-45' # active\n")
        with patch.object(games,"tomllib",None),self.assertRaisesRegex(ValueError,"global actif"):
            forget()
        self.assertTrue(launcher.exists() and self.file.exists())

    def test_orphan_failed_undo_retains_original(self):
        conf,launcher,forget=self.orphan_fixture()
        before=conf.read_bytes()
        unlink=Path.unlink
        def fail(path,*args,**kwargs):
            if path==self.file:
                launcher.write_text("personal")
                raise OSError("locked")
            return unlink(path,*args,**kwargs)
        with patch.object(games.subprocess,"run") as run,patch.object(Path,"unlink",fail):
            run.return_value.returncode=0
            with self.assertRaisesRegex(ValueError,"Récupération"):
                forget()
        work,=self.conf.glob(".optimako-forget-45-*")
        self.assertEqual((work/"old"/launcher.name).read_text(),"original")
        self.assertEqual(launcher.read_text(),"personal")
        self.assertEqual(conf.read_bytes(),before)
        self.assertTrue(self.file.exists())
        with self.assertRaisesRegex(ValueError,"interrompue"):
            forget()

    def test_orphan_launcher_edited_during_validation(self):
        conf,launcher,forget=self.orphan_fixture()
        before=conf.read_bytes()
        def edit(*args,**kwargs):
            launcher.write_text("personal")
            return types.SimpleNamespace(returncode=0)
        with patch.object(games.subprocess,"run",side_effect=edit),self.assertRaises(ValueError):
            forget()
        self.assertEqual(conf.read_bytes(),before)
        self.assertEqual(launcher.read_text(),"personal")
        self.assertTrue(self.file.exists())

    def test_orphans_recheck_and_only_remove_selected(self):
        m=main.maintenance
        self.apply("",False)
        other=self.file.with_name("game-74.json")
        other.write_text('{"name":"other"}')
        launcher=self.conf/"optimako-45.conf"
        launcher.write_text("mock")
        conf=self.conf/"conf.toml"
        conf.write_text('[[profile]]\nname = "optimako-45"\n[[profile]]\nname = "optimako-74"\n')
        (self.runner.parent/"mako-cli").touch()
        with patch.object(m.steam_library,"installed_games",return_value=[]):
            get=lambda:m.orphans(self.home,self.file.parent,lambda:{"74":{}})
            rows=get()
            self.assertEqual([x["id"] for x in rows],["45"])
            self.assertTrue(launcher.exists())
            with self.assertRaises(ValueError):
                m.forget(self.home,self.file.parent,lambda:{"45":{}},"45",rows[0]["token"])
            with patch.object(games.subprocess,"run") as run:
                run.return_value.returncode=0
                m.forget(self.home,self.file.parent,lambda:{},"45",rows[0]["token"])
        self.assertFalse(launcher.exists() or self.file.exists())
        self.assertTrue(other.exists())
        self.assertIn("optimako-74",conf.read_text())
        self.assertNotIn("optimako-45",conf.read_text())

    def install_fixture(self,version):
        (self.bundle/"version").write_text(version)
        seal_fixture(self.bundle)

    def legacy_snapshot(self,kind="opti",version="0.9.5"):
        import json,shutil
        m=main.maintenance
        root=m.root_for(kind,self.home,self.home)
        base=self.home/("previous-"+kind)
        files=m.inventory(kind,root)
        for name in files:
            dest=base/"files"/name
            dest.parent.mkdir(parents=True,exist_ok=True)
            shutil.copy2(root/name,dest)
        (base/"snapshot.json").write_text(json.dumps(dict(version=version,files=files)))
        return base

    def test_retire_verified_snapshot(self):
        m=main.maintenance
        base=self.legacy_snapshot()
        self.install_fixture("0.9.6")
        for _ in range(2):
            m.retire_snapshot(self.home,self.home,"opti")
        self.assertFalse(base.exists())
        self.assertEqual((self.bundle/"version").read_text(),"0.9.6")

    def test_retire_preserves_extra_snapshot_file(self):
        m=main.maintenance
        personal=self.legacy_snapshot()/"notes.txt"
        personal.write_text("personal")
        with self.assertRaisesRegex(ValueError,"notes.txt"):
            m.retire_snapshot(self.home,self.home,"opti")
        m.install("opti",{},self.home,self.home,"0.9.5",lambda *_:self.install_fixture("0.9.6"))
        self.assertEqual(personal.read_text(),"personal")

    def test_retire_preserves_modified_snapshot(self):
        personal=self.legacy_snapshot()/"files/OptiScaler.ini"
        personal.write_text("personal")
        with self.assertRaises(ValueError):
            main.maintenance.retire_snapshot(self.home,self.home,"opti")
        self.assertEqual(personal.read_text(),"personal")

    def test_retire_preserves_snapshot_if_live_cache_broken(self):
        base=self.legacy_snapshot()
        (self.bundle/"dxgi.dll").unlink()
        with self.assertRaises(ValueError):
            main.maintenance.retire_snapshot(self.home,self.home,"opti")
        self.assertEqual((base/"files/dxgi.dll").read_bytes(),b"proxy")

    def test_retire_preserves_snapshot_edited_during_check(self):
        m=main.maintenance
        personal=self.legacy_snapshot()/"notes.txt"
        check=m.checked_snapshot
        def edit(*args):
            result=check(*args)
            personal.write_text("personal")
            return result
        with patch.object(m,"checked_snapshot",side_effect=edit):
            m.retire_snapshot(self.home,self.home,"opti")
        self.assertEqual(personal.read_text(),"personal")

    def test_legacy_interruption_blocks_retirement_and_updates(self):
        m=main.maintenance
        base=self.legacy_snapshot()
        for operation in ("snapshot","restore"):
            journal=self.home/(".optimako-"+operation+"-opti-test")
            journal.mkdir()
            (journal/"pending").touch()
            with self.assertRaisesRegex(ValueError,"interrompue"):
                m.retire_snapshot(self.home,self.home,"opti")
            with self.assertRaisesRegex(ValueError,"interrompue"):
                m.install("opti",{},self.home,self.home,"0.9.5",lambda *_:self.fail())
            self.assertTrue(base.exists())
            (journal/"pending").unlink()

    def test_opti_channels_never_copy_previous(self):
        m=main.maintenance
        for kind,old,new in (("opti","0.9.5","0.9.6"),("nightly","nightly-20261220-08d1e649","nightly-20261221-08d1e649")):
            if kind=="nightly":
                self.bundle=self.bundle.rename(self.home/kind)
                self.install_fixture(old)
            def install(k,asset,home,cache):
                self.assertEqual(asset["previous_inventory"],m.inventory(k,self.bundle))
                self.install_fixture(asset["version"])
            with patch.object(m.shutil,"copy2",side_effect=AssertionError):
                m.install(kind,dict(version=new),self.home,self.home,old,install)
            self.assertFalse((self.home/("previous-"+kind)).exists())

    def test_no_manual_restore(self):
        m=self.mako_fixture()
        base=self.legacy_snapshot("mako","5.9.0")
        self.assertFalse(hasattr(main.Plugin,"previous_version"))
        with self.assertRaisesRegex(ValueError,"indisponible"):
            m.recover_mako(self.home,self.home,"5.9.0")
        m.retire_snapshot(self.home,self.home,"mako")
        self.assertFalse(base.exists())

    def mako_fixture(self):
        m=main.maintenance
        root=self.home/".local"
        (root/m.FILES).parent.mkdir(parents=True)
        self.runner.write_text("original")
        (root/m.ACTIVE).write_text('{"version":"5.9.0"}')
        (root/m.FILES).write_text(games.amd.sha256_file(self.runner)+"  bin/mako-launch\n")
        return m

    def test_mako_recovery_preserves_personal_addition(self):
        m=self.mako_fixture()
        def partial(*args):
            self.runner.write_text("partial")
            raise OSError("stop")
        with self.assertRaisesRegex(ValueError,"interrompue"):
            m.install("mako",{},self.home,self.home,"5.9.0",partial)
        notes=self.home/"previous-mako/files/bin/notes.txt"
        notes.write_text("personal")
        with self.assertRaisesRegex(ValueError,"notes.txt"):
            m.recover_mako(self.home,self.home,"5.9.0")
        self.assertEqual(notes.read_text(),"personal")
        self.assertEqual(self.runner.read_text(),"partial")

    def test_mako_update_preserves_changed_temporary_copy(self):
        m=self.mako_fixture()
        notes=self.home/"previous-mako/notes.txt"
        m.install("mako",{},self.home,self.home,"5.9.0",lambda *_:notes.write_text("personal"))
        self.assertEqual(notes.read_text(),"personal")
        self.assertIsNone(m.mako_journal(self.home))

    def test_mako_recovery_partial(self):
        m=self.mako_fixture()
        def partial(*args):
            self.runner.write_text("partial")
            raise OSError("stop")
        with self.assertRaisesRegex(ValueError,"interrompue"):
            m.install("mako",{},self.home,self.home,"5.9.0",partial)
        with self.assertRaisesRegex(ValueError,"interrompue"):
            m.retire_snapshot(self.home,self.home,"mako")
        self.runner.write_text("personal")
        with self.assertRaisesRegex(ValueError,"depuis"):
            m.recover_mako(self.home,self.home,"5.9.0")
        self.assertEqual(self.runner.read_text(),"personal")
        self.runner.write_text("partial")
        with patch.object(games,"live_session",side_effect=[{},{"pid":1}]):
            with self.assertRaisesRegex(ValueError,"active"):
                m.recover_mako(self.home,self.home,"5.9.0")
        self.assertEqual(self.runner.read_text(),"partial")
        m.recover_mako(self.home,self.home,"5.9.0")
        self.assertEqual(self.runner.read_text(),"original")
        self.assertEqual(next(self.home.glob("mako-recovery-*/journal/divergences-*/bin/mako-launch")).read_text(),"partial")
        self.assertIsNone(m.mako_journal(self.home))

    def test_mako_recovery_missing_after_interrupt(self):
        m=self.mako_fixture()
        def missing(*args):
            self.runner.unlink()
            raise KeyboardInterrupt()
        with self.assertRaises(KeyboardInterrupt):
            m.install("mako",{},self.home,self.home,"5.9.0",missing)
        personal=self.runner.with_name("mako-personal")
        personal.write_text("personal")
        m.recover_mako(self.home,self.home,"5.9.0")
        self.assertEqual(self.runner.read_text(),"original")
        self.assertEqual(personal.read_text(),"personal")

    def test_mako_active_blocks_restore_and_update(self):
        m=self.mako_fixture()
        with patch.object(games,"live_session",return_value={"pid":1}):
            with self.assertRaisesRegex(ValueError,"active"):
                m.install("mako",{},self.home,self.home,"5.9.0",lambda *a:self.fail())
        self.assertFalse((self.home/"previous-mako").exists())

    def test_mako_started_during_download(self):
        import tarfile
        m=self.mako_fixture()
        r=m.releases
        version=self.home/"MAKO-Renderer-version.txt"
        version.write_text("5.10.0")
        archive=self.home/"fixture.tar.xz"
        with tarfile.open(archive,"w:xz") as tar:
            tar.add(version,arcname=version.name)
        asset=dict(name=archive.name,url="fixture",sha=games.amd.sha256_file(archive),version="5.10.0")
        def download(cmd,**kwargs):
            self.assertEqual(cmd[0],"curl")
            Path(cmd[-2]).write_bytes(archive.read_bytes())
        with patch.object(r.subprocess,"run",side_effect=download) as run, \
             patch.object(r.os,"geteuid",return_value=self.home.stat().st_uid or 1,create=True), \
             patch.object(games,"live_session",side_effect=[{},{"pid":1}]):
            if not self.home.stat().st_uid:
                self.skipTest("MAKO requiert une session Linux non privilégiée")
            with self.assertRaisesRegex(ValueError,"active"):
                m.install("mako",asset,self.home,self.home,"5.9.0",r.install)
            self.assertEqual(run.call_count,1)
        self.assertFalse((self.home/"previous-mako").exists())
        self.assertIsNone(m.mako_journal(self.home))

    def test_mako_success_discards_temporary_backup(self):
        m=main.maintenance
        root=self.home/".local"
        (root/m.FILES).parent.mkdir(parents=True)
        def install(kind,version,home,cache):
            self.runner.write_text(version)
            (root/m.ACTIVE).write_text('{"version":"'+version+'"}')
            (root/m.FILES).write_text(games.amd.sha256_file(self.runner)+"  bin/mako-launch\n")
        install("mako","5.9.0",None,None)
        extra=self.conf/"conf.toml"
        extra.write_text("personal")
        m.install("mako","5.10.0",self.home,self.home,"5.9.0",install)
        self.assertFalse((self.home/"previous-mako").exists())
        self.assertIsNone(m.mako_journal(self.home))
        self.assertEqual(self.runner.read_text(),"5.10.0")
        self.assertEqual(extra.read_text(),"personal")
        for bad in ("../outside","bin/not-mako","bin/mako-x/../../oops","/bin/mako-cli"):
            self.assertFalse(m.allowed("mako",bad))

    def test_failed_update_has_no_previous(self):
        m=main.maintenance
        def install(*args):
            (self.bundle/"version").write_text("0.9.6")
            seal_fixture(self.bundle)
        m.install("opti",{},self.home,self.home,"0.9.5",install)
        def offline(*args):
            raise OSError("offline")
        with self.assertRaises(OSError):
            m.install("opti",{},self.home,self.home,"0.9.6",offline)
        self.assertFalse((self.home/"previous-opti").exists())
