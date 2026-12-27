import sys
import tempfile
import unittest
from datetime import datetime, timedelta
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"py_modules"))
from multifg import daily


class DailyTests(unittest.IsolatedAsyncioTestCase):
    def test_invalid_cached_notices_cannot_suppress_recheck(self):
        with tempfile.TemporaryDirectory() as tmp:
            file=Path(tmp)/"daily.json"
            file.write_text('{"checked":"2026-12-20","latest":{"mako":"5.7.0"},"notified":[]}')
            state=daily.Daily(file)
            self.assertEqual(state.stamp,"")
            self.assertEqual(state.latest,{})

    def test_numeric_comparison(self):
        for local, remote, result in [
            ("5.9.0","5.10.0","update"), ("0.9.5","v0.9.5","current"),
            ("5.10.1","5.9.0","current"), ("0.9.5",None,"unknown"),
            ("0.9.5","nightly","unknown"), ("","0.9.5","install")]:
            self.assertEqual(daily.action(local,remote,False),result)

    async def test_patcher_only_once_when_installed(self):
        with tempfile.TemporaryDirectory() as tmp, patch.object(daily.releases,"latest") as api:
            path=Path(tmp)/"versions.json"
            latest="2026-12-15 18:15:56"
            api.side_effect=lambda k:dict(version=latest if k=="patcher" else "1.0.0")
            d=daily.Daily(path)
            d.ensure(include_patcher=True)
            await d.task
            self.assertEqual(api.call_count,3)
            installed={"patcher":"2026-12-14 18:15:56"}
            self.assertEqual(d.claim(installed),{"patcher":latest})
            again=daily.Daily(path)
            again.ensure(include_patcher=True)
            self.assertIsNone(again.task)
            self.assertEqual(again.claim(installed),{})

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

    async def test_failed_check_keeps_dated_success_without_stale_alert(self):
        with tempfile.TemporaryDirectory() as tmp, patch.object(daily.releases,"latest") as api:
            path=Path(tmp)/"daily.json"
            d=daily.Daily(path)
            api.return_value=dict(version="r1500")
            d.ensure(include_ref=True)
            await d.task
            previous=d.success["ref"]
            self.assertEqual(previous,dict(version="r1500",date=datetime.now().date().isoformat()))
            api.side_effect=OSError("offline")
            with self.assertLogs("multifg.daily",level="ERROR"):
                self.assertTrue(d.manual("ref"))
                await d.task
            restored=daily.Daily(path)
            restored.ensure()
            self.assertIsNone(restored.task)
            info=restored.status({"ref":"r1480"})
            self.assertEqual(info["lastSuccess"]["ref"],previous)
            self.assertEqual(info["actions"]["ref"],"unknown")
            self.assertNotIn("ref",info["latest"])
            self.assertEqual(info["alerts"],{})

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

    async def test_manual_check_and_persistent_notifications(self):
        installed={"opti":"0.9.5","mako":"5.9.0"}
        remote=dict(installed)
        with tempfile.TemporaryDirectory() as tmp, patch.object(daily.releases,"latest") as fetch:
            path=Path(tmp)/"versions.json"
            fetch.side_effect=lambda k:dict(version=remote[k])
            cache=daily.Daily(path)
            now=datetime(2026,12,19,10)
            cache.ensure(now)
            await cache.task
            self.assertEqual(cache.claim(installed),{})
            fetch.reset_mock()
            remote["opti"]="0.9.6"
            self.assertTrue(cache.manual("opti"))
            self.assertFalse(cache.manual("mako"))
            self.assertEqual(cache.status(installed)["actions"],{"opti":"checking","mako":"current"})
            await cache.task
            cache.ensure(now+timedelta(hours=1))
            fetch.assert_called_once_with("opti")
            self.assertEqual(cache.stamp,"2026-12-19T10:00")
            self.assertEqual(cache.claim({"opti":""}),{})
            self.assertEqual(cache.claim(installed),{"opti":"0.9.6"})
            self.assertEqual(cache.claim(installed),{})
            cache=daily.Daily(path)
            self.assertEqual(cache.claim(installed),{})
            remote["mako"]="5.10.0"
            cache.ensure(now+timedelta(days=1))
            await cache.task
            self.assertEqual(cache.claim(installed),{"mako":"5.10.0"})
            remote.update(opti="0.9.7",mako="5.11.0")
            cache.ensure(now+timedelta(days=2))
            await cache.task
            self.assertEqual(cache.claim(installed),remote)

    async def test_ref_in_same_daily_check(self):
        with tempfile.TemporaryDirectory() as tmp, patch.object(daily.releases,"latest") as api:
            path=Path(tmp)/"daily.json"
            api.side_effect=lambda k:dict(version="r1481" if k=="ref" else "1.0.0")
            d=daily.Daily(path)
            d.ensure(include_ref=True)
            await d.task
            self.assertEqual(d.claim({"ref":"r1480"}),{"ref":"r1481"})
            d=daily.Daily(path)
            d.ensure(include_ref=True)
            self.assertEqual(d.claim({"ref":"r1480"}),{})
            self.assertEqual(api.call_count,3)

    async def test_no_repeat_when_release_list_goes_backwards(self):
        with tempfile.TemporaryDirectory() as tmp:
            d=daily.Daily(Path(tmp)/"daily.json")
            d.latest["mako"]="5.11.0"
            installed={"mako":"5.9.0"}
            self.assertTrue(d.claim(installed))
            for version in ("5.10.0","5.11.0"):
                d.latest["mako"]=version
                self.assertEqual(d.claim(installed),{})
