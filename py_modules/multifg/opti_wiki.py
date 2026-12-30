"""Read the public OptiScaler wiki locally, without sending game names."""
import html
import re
import subprocess
import threading
import time
import unicodedata

URL = "https://raw.githubusercontent.com/wiki/optiscaler/OptiScaler/Compatibility-List.md"
LOCK = threading.Lock()
SECTIONS = {"Upscaler mods support": "mod", "Luma Unreal Engine": "luma",
            "Unity Upscaler Bridge": "unity"}
STATUS = {"✅": "yes", "➖": "partial", "❌": "no"}
LINK = re.compile(r"\[([^\]\n]+)\]\(([^)\n]+)\)")


def key(title):
    title = unicodedata.normalize("NFD", title.casefold().replace("™", "").replace("&", "and"))
    return "".join(c for c in title if c.isalnum())


def plain(cell):
    cell = LINK.sub(r"\1", cell).replace("**", "").replace(chr(96), "")
    return html.unescape(re.sub(r"<br\s*/?>", "\n", cell, flags=re.I)).strip()


def parse(source):
    section = ""
    entries = {}
    for line in source.splitlines():
        if line.startswith("## "):
            section = SECTIONS.get(line[3:].strip(), "")
        if not line.startswith("|"):
            continue
        cells = [c.strip() for c in line.split("|")[1:]]
        if len(cells) >= 4 and cells[:2] == ["Game", "Compatibility"] and "OptiPatcher" in cells[3]:
            section = "main"
        if not section or len(cells) < {"main": 5, "unity": 6}.get(section, 4):
            continue
        title, status, inputs = cells[:3]
        if status not in STATUS:
            continue
        name = plain(title)
        if section == "unity":
            # Unity columns: title, compatibility, upscaling, inputs, API, notes.
            inputs = cells[3] if cells[3] != "-" else ""
            notes = cells[5]
        else:
            notes = cells[4 if section == "main" else 3]
        entry = dict(name=name, status=STATUS[status], section=section, inputs=plain(inputs),
                     patcher=section == "main" and "✨" in cells[3], notes=plain(notes))
        if key(name):
            entries.setdefault(key(name), []).append(entry)
    return entries


def validated(source):
    entries = parse(source)
    # Reject incomplete responses and unexpected table changes.
    if len(entries) < 500 or not any(e["section"] == "unity" for rows in entries.values() for e in rows):
        raise ValueError("Incomplete compatibility list")
    return entries


def lookup(cache, title, fetch):
    path = cache / "optiscaler-wiki.md"
    with LOCK:
        entries = None
        stale = True
        try:
            entries = validated(path.read_text(encoding="utf8"))
            stale = not 0 <= time.time() - path.stat().st_mtime < 86400
        except (OSError, ValueError):
            pass
        if stale:
            try:
                source = fetch(URL)
                entries = validated(source)
                stale = False
                cache.mkdir(parents=True, exist_ok=True)
                temp = path.with_suffix(".tmp")
                temp.write_text(source, encoding="utf8")
                temp.replace(path)
            except (OSError, ValueError, subprocess.SubprocessError):
                if entries is None:
                    return {"error": True}
    rows = entries.get(key(title), [])
    if len({r["name"].casefold().replace("’", "'") for r in rows}) > 1:
        rows = [r for r in rows if r["name"].casefold() == title.casefold()]
    return {"rows": rows, "stale": stale}
