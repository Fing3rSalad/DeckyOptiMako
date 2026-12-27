"""Run once per trusted local build, e.g. py scripts/benchmark.py 0.1.132."""
import gc
import inspect
import json
from pathlib import Path
import sys
import tempfile
import time
import tracemalloc
import types
from unittest.mock import patch
from zipfile import ZipFile

ROOT = Path(__file__).resolve().parents[1]


def measure(label, fn, n):
    gc.collect()
    cpu = time.process_time()
    start = time.perf_counter()
    for _ in range(n):
        fn()
    elapsed = time.perf_counter()-start
    cpu = time.process_time()-cpu
    gc.collect()
    tracemalloc.start()
    try:
        fn()
        peak = tracemalloc.get_traced_memory()[1]
    finally:
        tracemalloc.stop()
    print(f"{label:23} {n:4} {cpu*1000/n:10.3f} {elapsed*1000/n:10.3f} {peak/1024:10.1f}",flush=True)


def sessions(home, games):
    folder = home/".config/mako-render/runtime-state"
    folder.mkdir(parents=True)
    (home/".var/app").mkdir(parents=True)
    proc = home/"proc"
    for i in range(1000,1300):
        p = proc/str(i)
        p.mkdir(parents=True)
        (p/"stat").write_text("0 (dummy) S "+"0 "*18+"12")
    last = list(proc.glob("[0-9]*"))[-1]
    (last/"stat").write_text("0 (dummy) S "+"0 "*18+"42")
    (last/"status").write_text("NSpid: 1234 45")
    (last/"root").mkdir()
    (last/"root/.flatpak-info").write_text("name=com.test.Game")
    hints = "hint" in inspect.signature(games.live_session).parameters
    def confirm():
        kwargs = dict(hint={}) if hints else {}
        for _ in range(13):
            state = games.live_session(home,"45",proc,**kwargs)
            assert state["pid"]==45
    for i in range(6):
        (folder/f"{i}-frame-generation-1.json").write_text(json.dumps(dict(
            pid=i+2,applied=dict(name="optimako-45"),process_start_ticks=23)))
        if i in (0,5):
            final = list(folder.glob("*-frame-generation-*.json"))[-1]
            saved = final.read_text()
            final.write_text(json.dumps(dict(pid=45,applied=dict(name="optimako-45"),process_start_ticks=42)))
            measure(f"13 lookups, {i} stale",confirm,3)
            final.write_text(saved)


def proxies(home, external):
    for name in ("dxgi.dll","d3d11.dll","dinput8.dll","xinput1_3.dll"):
        with (home/name).open("wb") as f:
            f.write(b"MZ")
            f.truncate(4<<20)
    game = dict(install_path=str(home),install_found=True,_executables=[])
    def preview():
        assert not external.inspect(game,"",{})
    def cold():
        if hasattr(external,"_preview_proxy"):
            external._preview_proxy.cache_clear()
        preview()
    measure("4 DLL cold",cold,12)
    measure("4 DLL warm",preview,12)


class Response:
    def __init__(self,size):
        self.left = size
        self.stdout = self

    def read(self,n):
        n = min(n,self.left)
        self.left -= n
        return b"x"*n

    def __enter__(self):
        return self

    def __exit__(self,*args):
        pass

    def wait(self,**kwargs):
        return 0

    def poll(self):
        return 0


def pages(releases):
    for size in (1<<20,8<<20):
        def read():
            try:
                value = releases._page("dummy")
                assert len(value)==size
                assert size<=getattr(releases,"PAGE_LIMIT",size)
                releases.parse_release_list(value,"example")
            except ValueError:
                assert size>releases.PAGE_LIMIT
        with patch.object(releases.subprocess,"Popen",lambda *a,**kw:Response(size)), \
                patch.object(releases.subprocess,"check_output",lambda *a,**kw:b"x"*size):
            measure(f"page {size>>20} MiB",read,12)


def profiles(home,games):
    path = home/".config/mako-render/conf.toml"
    cli = home/".local/bin/mako-cli"
    cli.parent.mkdir(parents=True)
    cli.touch()
    def validator(*args,**kwargs):
        return types.SimpleNamespace(returncode=0)
    with patch.object(games.subprocess,"run",validator):
        games.profile(home,"45",2,"balanced")
        prefix,section = path.read_text().split('name = "optimako-45"')
        prefix = prefix.rsplit("[[profile]]",1)[0]
        for n in (100,500):
            path.write_text(prefix+"".join(f'[[profile]]\nname = "optimako-{i+45}"'+section for i in range(n)))
            factor = 2
            def change():
                nonlocal factor
                factor = 5-factor
                games.profile(home,"45",factor,"balanced")
            change()
            measure(f"edit {n} profiles",change,24)
            assert path.read_text().count("[[profile]]")==n+1


def deploy(fixtures,games):
    r = fixtures.Reliability()
    try:
        r.setUp()
        r.game["_executables"] = [r.folder/"Game.exe"]
        with r.dll.open("wb") as f:
            f.truncate(32<<20)
        games.amd.SHA412 = games.amd.sha256_file(r.dll)
        fixtures.seal_fixture(r.bundle)
        for i in range(200):
            (r.folder/str(i)).mkdir()
        def install():
            line = r.apply()
            assert (r.folder/"dxgi.dll").exists()
            # Include removal to reset the same fixture for each cycle.
            r.apply(line,False)
            r.file.unlink(missing_ok=True)
        measure("install + remove",install,6)
    finally:
        r.doCleanups()


def run(version):
    if version not in ("0.1.131","0.1.132"):
        raise ValueError(version)
    with tempfile.TemporaryDirectory() as tmp:
        base = Path(tmp)
        with ZipFile(ROOT/"out"/f"OptiMako-{version}.zip") as z:
            assert json.loads(z.read("OptiMako/package.json"))["version"]==version
            z.extractall(base)
        root = base/"OptiMako"
        sys.path[:0] = [str(root),str(root/"py_modules"),str(ROOT/"tests")]
        sys.modules["decky"] = types.SimpleNamespace(DECKY_USER_HOME=tmp,DECKY_PLUGIN_RUNTIME_DIR=tmp,
                                                     DECKY_PLUGIN_SETTINGS_DIR=tmp)
        import main
        import test_reliability as fixtures
        from multifg import external,games,releases
        assert all(Path(m.__file__).is_relative_to(root) for m in (main,games,external,releases))
        print(version,"                     n     CPU ms    wall ms   peak KiB")
        pages(releases)
        proxies(base,external)
        profiles(base,games)
        deploy(fixtures,games)
        sessions(base,games)


if __name__=="__main__":
    run(sys.argv[1])
