import sys
import tempfile
import unittest
from datetime import datetime, timedelta
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"py_modules"))
from multifg import daily


class DailyTests(unittest.IsolatedAsyncioTestCase):
    def test_numeric_comparison(self):
        for local, remote, result in [
            ("5.9.0","5.10.0","update"), ("0.9.5","v0.9.5","current"),
            ("5.10.1","5.9.0","current"), ("0.9.5",None,"unknown"),
            ("0.9.5","nightly","unknown"), ("","0.9.5","install")]:
            self.assertEqual(daily.action(local,remote,False),result)

    async def test_once_per_local_day(self):
        now=datetime(2026,12,19,23,58)
        with tempfile.TemporaryDirectory() as tmp, patch.object(daily.releases,"latest") as fetch:
            path=Path(tmp)/"versions.json"
            fetch.side_effect=lambda k:dict(version={"opti":"0.9.5","mako":"5.10.0"}[k])
            first=daily.Daily(path)
            for _ in range(10):
                first.ensure(now)
            self.assertEqual(first.status({"opti":"0.9.5"})["actions"]["opti"],"checking")
            await first.task
            second=daily.Daily(path)
            second.ensure(now+timedelta(minutes=1))
            self.assertIsNone(second.task)
            self.assertEqual(fetch.call_count,2)
            self.assertEqual(second.status({"opti":"0.9.5","mako":"5.9.0"})["actions"],
                             {"opti":"current","mako":"update"})
            second.ensure(now+timedelta(minutes=2))
            await second.task
            self.assertEqual(fetch.call_count,4)

    async def test_offline_not_retried_on_reopen(self):
        def partial(k):
            if k=="mako":
                raise OSError("offline")
            return dict(version="0.9.5")
        with tempfile.TemporaryDirectory() as tmp, patch.object(daily.releases,"latest",side_effect=partial) as fetch:
            path=Path(tmp)/"versions.json"
            a=daily.Daily(path)
            with self.assertLogs("multifg.daily",level="ERROR"):
                a.ensure()
                await a.task
            b=daily.Daily(path)
            b.ensure()
            self.assertIsNone(b.task)
            self.assertEqual(fetch.call_count,2)
            self.assertEqual(b.status({"opti":"0.9.5","mako":"5.9.0"})["actions"],
                             {"opti":"current","mako":"unknown"})
