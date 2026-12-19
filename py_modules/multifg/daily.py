"""Vérification quotidienne, commune à toutes les ouvertures de Decky."""
import asyncio
import json
import logging
import re
from datetime import datetime
from pathlib import Path

from . import releases

log = logging.getLogger(__name__)


def number(value):
    if isinstance(value, str) and re.fullmatch(r"v?\d+\.\d+\.\d+", value):
        return tuple(map(int, value.lstrip("v").split(".")))
    return None


def action(installed, latest, checking):
    if not installed:
        return "install"
    if checking:
        return "checking"
    local, remote = number(installed), number(latest)
    if not local or not remote:
        return "unknown"
    return "update" if remote > local else "current"


class Daily:
    def __init__(self, path: Path):
        self.path = path
        self.task = None
        self.stamp = ""
        self.latest = {}
        try:
            data = json.loads(path.read_text())
            stamp = datetime.fromisoformat(data["checked"])
            self.latest = {k:v for k,v in data["latest"].items() if k in releases.SOURCES and number(v)}
            self.stamp = stamp.isoformat(timespec="minutes")
        except (OSError, ValueError, TypeError, KeyError, AttributeError):
            pass

    def save(self):
        try:
            self.path.parent.mkdir(parents=True, exist_ok=True)
            tmp = self.path.with_suffix(".tmp")
            tmp.write_text(json.dumps(dict(checked=self.stamp,latest=self.latest)))
            tmp.replace(self.path)
        except OSError:
            log.exception("Enregistrement de la vérification quotidienne")

    def running(self):
        return self.task is not None and not self.task.done()

    def ensure(self, now=None):
        now = now or datetime.now()
        if self.running() or self.stamp[:10] == now.date().isoformat():
            return
        self.stamp = now.isoformat(timespec="minutes")
        self.latest = {}
        # Reserve today's attempt before network I/O, even if Decky restarts.
        self.save()
        self.task = asyncio.create_task(self.check())

    async def check(self):
        async def fetch(key):
            try:
                asset = await asyncio.to_thread(releases.latest,key)
                if number(asset["version"]):
                    self.latest[key] = asset["version"]
                    self.save()
            except Exception:
                log.exception("Vérification indisponible pour %s",key)
        await asyncio.gather(*(fetch(key) for key in releases.SOURCES))

    def status(self, installed):
        checking = self.running()
        return dict(latest=self.latest.copy(), checking=checking, checked=self.stamp,
                    actions={k:action(v,self.latest.get(k),checking) for k,v in installed.items()})
