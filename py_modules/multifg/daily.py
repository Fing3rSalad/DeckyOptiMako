"""Vérification quotidienne, commune à toutes les ouvertures de Decky."""
import asyncio
import json
import logging
import re
from datetime import datetime
from pathlib import Path

from . import releases, optipatcher

log = logging.getLogger(__name__)


def number(value):
    if releases.is_nightly(value):
        return (int(value[8:16]),)
    if isinstance(value,str) and re.fullmatch(optipatcher.STAMP,value):
        return tuple(map(int,re.findall(r"\d+",value)))
    if isinstance(value,str) and re.fullmatch(r"r[0-9]{1,8}",value):
        return (int(value[1:]),)
    if isinstance(value, str) and re.fullmatch(r"v?\d+\.\d+\.\d+", value):
        return tuple(map(int, value.lstrip("v").split(".")))
    return None


def action(installed, latest, checking):
    if not installed:
        return "install"
    if checking:
        return "checking"
    if releases.is_nightly(installed) != releases.is_nightly(latest):
        return "unknown"
    if releases.is_nightly(installed) and installed[:16]==latest[:16]:
        return "current" if installed==latest else "update"
    local, remote = number(installed), number(latest)
    if not local or not remote:
        return "unknown"
    return "update" if remote > local else "current"


class Daily:
    def __init__(self, path: Path):
        self.path = path
        self.task = None
        self.keys = ()
        self.notified = {}
        self.stamp = ""
        self.latest = {}
        self.success = {}
        try:
            data = json.loads(path.read_text())
            stamp = datetime.fromisoformat(data["checked"])
            self.latest = {k:v for k,v in data["latest"].items() if k in releases.SOURCES and number(v)}
            self.stamp = stamp.isoformat(timespec="minutes")
            self.notified = {k:v for k,v in data.get("notified",{}).items() if k in releases.SOURCES and number(v)}
            # Versions before 0.1.55 stored both channels under the same key.
            for values in (self.latest,self.notified):
                if releases.is_nightly(values.get("opti")):
                    values.setdefault("nightly",values.pop("opti"))
            for k,row in data.get("success",{}).items():
                if k in releases.SOURCES and isinstance(row,dict) and number(row.get("version")):
                    try:
                        date = datetime.fromisoformat(row.get("date","")).date().isoformat()
                        self.success[k] = dict(version=row["version"],date=date)
                    except (TypeError,ValueError):
                        pass
        except (OSError, ValueError, TypeError, KeyError, AttributeError):
            self.latest, self.notified, self.stamp, self.success = {}, {}, "", {}

    def record(self,key,version):
        self.latest[key] = version
        self.success[key] = dict(version=version,date=datetime.now().date().isoformat())
        self.save()

    def save(self):
        try:
            self.path.parent.mkdir(parents=True, exist_ok=True)
            tmp = self.path.with_suffix(".tmp")
            tmp.write_text(json.dumps(dict(checked=self.stamp,latest=self.latest,notified=self.notified,success=self.success)))
            tmp.replace(self.path)
        except OSError:
            log.exception("Enregistrement de la vérification quotidienne")

    def running(self):
        return self.task is not None and not self.task.done()

    def ensure(self, now=None, *, include_ref=False, include_patcher=False, include_nightly=False):
        now = now or datetime.now()
        if self.running() or self.stamp[:10] == now.date().isoformat():
            return
        self.stamp = now.isoformat(timespec="minutes")
        keys = ["opti","mako"]
        if include_nightly:
            keys.append("nightly")
        if include_ref:
            keys.append("ref")
        if include_patcher:
            keys.append("patcher")
        self.start(tuple(keys))

    def manual(self, key):
        if self.running() or key not in releases.SOURCES:
            return False
        self.start((key,))
        return True

    def start(self, keys):
        self.keys = keys
        for key in keys:
            self.latest.pop(key, None)
        # Reserve today's attempt before network I/O, even if Decky restarts.
        self.save()
        self.task = asyncio.create_task(self.check())

    async def check(self):
        slots = asyncio.Semaphore(2)
        async def fetch(key):
            try:
                async with slots:
                    asset = await asyncio.to_thread(releases.latest,key)
                if number(asset["version"]):
                    self.record(key,asset["version"])
            except Exception:
                log.exception("Vérification indisponible pour %s",key)
        await asyncio.gather(*(fetch(key) for key in self.keys))

    def status(self, installed):
        checking = self.running()
        actions = {k:action(v,self.latest.get(k),checking and k in self.keys) for k,v in installed.items()}
        alerts = {k:self.latest[k] for k,a in actions.items()
                  if a == "update" and action(self.notified.get(k),self.latest[k],False)!="current"}
        return dict(latest=self.latest.copy(), checking=checking, checked=self.stamp,
                    actions=actions, alerts=alerts, lastSuccess=self.success.copy())

    def claim(self, installed):
        alerts = self.status(installed)["alerts"]
        if alerts:
            self.notified.update(alerts)
            self.save()
        return alerts
