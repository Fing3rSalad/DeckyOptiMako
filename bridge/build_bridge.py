"""Build the OptiMako variant from the unmodified upstream tag archive with MSVC."""
from pathlib import Path
import hashlib, subprocess, zipfile, tempfile, shutil
root = Path(__file__).resolve().parent
archive = root.parent/"out/bridge-source.zip"
assert hashlib.sha256(archive.read_bytes()).hexdigest() == "3fd3d0f8eb4989413d9214ce859072c01cc513d8ae3352f29c30967e672a55d0"
with tempfile.TemporaryDirectory(dir=root.parent/"out") as tmp:
    with zipfile.ZipFile(archive) as z:
        z.extractall(tmp)
    src = Path(tmp)/"UnityUpscalerBridge-0.5.2"
    shutil.copyfile(root/"optimako_scale.h",src/"optimako_scale.h")
    main = src/"main.cpp"
    code = main.read_text(encoding="utf-8")
    a = code.index("static DWORD WINAPI SummaryThread")
    b = code.index("BOOL APIENTRY DllMain", a)
    main.write_text(code[:a]+'''#include "optimako_scale.h"
static DWORD WINAPI SummaryThread(void*)
{
    for (unsigned tick = 0; ; ++tick) {
        if (tick % 5 == 0) LogCompatSummary();
        PollOptiMakoScale();
        Sleep(400);
    }
}

'''+code[b:],encoding="utf-8")
    (src/"OPTIMAKO.txt").write_text("OptiMako 1.0.4 modifies main.cpp and adds optimako_scale.h for live URP scaling. Based on https://github.com/cdozdil/UnityUpscalerBridge/releases/tag/v0.5.2 (GPL-3.0). Run build.bat using Visual Studio C++ and Windows SDK.\n")
    with zipfile.ZipFile(root/"source.zip","w") as out:
        for p in sorted(src.rglob("*")):
            if p.is_file():
                out.writestr(zipfile.ZipInfo(p.relative_to(src).as_posix()),p.read_bytes(),zipfile.ZIP_DEFLATED)
    subprocess.run(["cmd.exe","/c","build.bat"],cwd=src,check=True)
    shutil.copyfile(src/"UnityUpscalerBridge.asi",root/"UnityUpscalerBridge.asi")
