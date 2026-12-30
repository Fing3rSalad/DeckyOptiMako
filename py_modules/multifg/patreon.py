"""Elden Ring Patreon shortcut and removal of the beta 12 startup task."""
import hashlib
from pathlib import Path
import tempfile
from . import cleanup

URL = "https://www.patreon.com/collection/170306?view=expanded"
LINK = "ERSS-FG Patreon.desktop"
LINK_DATA = (f"[Desktop Entry]\nType=Link\nName=ERSS-FG Patreon\nIcon=internet-web-browser\n"
             f"URL={URL}\nX-OptiMako-Profile=1245620\n").encode()
OLD_LINK = LINK_DATA.replace(URL.encode(), b"https://www.patreon.com/posts/125972766")
START = Path(".config/autostart/optimako-erss-fg.desktop")
SCRIPT = Path(".config/optimako/1245620/patreon-once.py")


def entry(home):
    return ("[Desktop Entry]\nType=Application\nName=OptiMako ERSS-FG\nOnlyShowIn=KDE;\n"
            f'Exec=/usr/bin/python3 -I "{home/SCRIPT}"\n'
            "Terminal=false\nStartupNotify=false\n").encode()


def matches(path, data):
    return (not path.is_symlink() and path.is_file() and path.stat().st_nlink == 1
            and path.stat().st_size == len(data) and path.read_bytes() == data)


def retire_beta12(home):
    try:
        if cleanup.regular(home,START) and matches(home/START,entry(home)):
            (home/START).unlink()
        script = home/SCRIPT
        if cleanup.regular(home,SCRIPT) and script.stat().st_size == 3760:
            digest = hashlib.sha256(script.read_bytes()).hexdigest()
            if digest == "03ec85694552cf625377f882bb438d1a8693372ead2f6a778e32ac2fe0389876":
                script.unlink()
    except OSError:
        pass


def downloads(home):
    from . import plugin_update
    folder = plugin_update.downloads(home)
    if not folder.exists() and folder == home/"Downloads" and (home/"Descargas").is_dir():
        return home/"Descargas"
    return folder


def shortcut(home):
    folder = downloads(home)
    if folder == home or not cleanup.safe(home,folder.relative_to(home)):
        raise ValueError("Invalid Downloads directory")
    return folder/LINK


def prepare(home):
    try:
        path = shortcut(home)
        path.parent.mkdir(parents=True,exist_ok=True)
        try:
            with path.open("xb") as f:
                f.write(LINK_DATA)
        except FileExistsError:
            if matches(path,LINK_DATA):
                return True
            if not matches(path,OLD_LINK):
                return False
            with tempfile.TemporaryDirectory(dir=path.parent) as temp:
                staged = Path(temp)/LINK
                staged.write_bytes(LINK_DATA)
                if not matches(path,OLD_LINK):
                    return False
                staged.replace(path)
        return True
    except (OSError,ValueError):
        return False


def reset(home):
    retire_beta12(home)
    try:
        path = shortcut(home)
        if matches(path,LINK_DATA) or matches(path,OLD_LINK):
            path.unlink()
    except (OSError,ValueError):
        pass
