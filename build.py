"""Assemble le ZIP installable par Decky Loader."""
import ast
import json
from pathlib import Path
from zipfile import ZipFile, ZIP_DEFLATED

version = json.loads(Path("package.json").read_text())["version"]
out = Path("out") / f"OptiMako-{version}.zip"
out.parent.mkdir(exist_ok=True)
files = [Path(p) for p in ("plugin.json","package.json","main.py","dist/index.js","LICENSE","CREDITS.md","README.md")]
files.extend(Path("py_modules/multifg") / name for name in ("defaults.json","optipatcher.json"))
files.extend(Path("py_modules").rglob("*.py"))
files.extend(p for p in Path("licenses").rglob("*") if p.is_file())
with ZipFile(out,"w",compression=ZIP_DEFLATED) as z:
    for file in sorted(files):
        if file.suffix == ".py":
            ast.parse(file.read_text(encoding="utf-8"),feature_version=(3,10))
        z.write(file,"OptiMako/"+file.as_posix())
with ZipFile(out) as z:
    assert z.testzip() is None
print(out)
