import io
from pathlib import Path
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from approved_forge import canonical
import approved_forge_market as market
from approved_forge_supply_idle import SupplyActivity, snapshot_idle, target, track_supply_calls
import approved_forge_worker as worker


class SupplyIdleTests(unittest.TestCase):
    def test_wait_for_active_and_recent_calls_and_journal(self):
        with tempfile.TemporaryDirectory() as tmp:
            project = Path(tmp).resolve() / "project"
            path = target(project)
            path.parent.mkdir(parents=True)
            seconds, journal = [1000], [True]
            tracker = SupplyActivity(project, clock=lambda: seconds[0], mono=lambda: seconds[0],
                                     journal_check=lambda *_: journal[0])
            self.assertFalse(tracker.idle())
            seconds[0] += 155
            tracker._publish()
            self.assertTrue(snapshot_idle(path, seconds[0]))

            @track_supply_calls
            def call(_, name, mode):
                self.assertFalse(tracker.idle())
                self.assertFalse(snapshot_idle(path, seconds[0]))
                seconds[0] += 160  # Still not idle while a tool is in progress.
                self.assertFalse(tracker.idle())
                return name

            tb = SimpleNamespace(forge_supply_activity=tracker)
            self.assertEqual(call(tb, "supply_batch", "call"), "supply_batch")
            self.assertFalse(tracker.idle())
            seconds[0] += 155
            journal[0] = False
            self.assertFalse(tracker.idle())
            journal[0] = True
            tracker._publish()
            self.assertTrue(snapshot_idle(path, seconds[0]))
            self.assertFalse(snapshot_idle(path, seconds[0] + 6))

    def test_activity_publish_failure_does_not_start_supply(self):
        project = Path("unused")
        tracker = SupplyActivity(project)
        with patch.object(tracker, "_publish", side_effect=PermissionError):
            run = track_supply_calls(lambda *_: self.fail("must not run without recording busy"))
            result = run(SimpleNamespace(forge_supply_activity=tracker), "supply_stock", "call")
        self.assertFalse(result["ok"])
        self.assertEqual(tracker.active, 0)

    def test_winerror_5_retries_then_skips_work(self):
        class Response(io.BytesIO):
            status = 200

            def geturl(self):
                return market.RESTOCK_URL

        denied = PermissionError("sharing")
        denied.winerror = 5
        document = {"open": False, "now": 1000, "opens_at": 1030}
        read = lambda *_, **__: Response(canonical(document))
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "restock.json"
            replace = market.os.replace
            pauses = []
            with patch.object(market.os, "replace", side_effect=[denied, None]) as move:
                move.side_effect = lambda a, b: (_ for _ in ()).throw(denied) if move.call_count == 1 else replace(a, b)
                self.assertTrue(market.refresh_restock(path, fetch=read, clock=lambda: 1000, pause=pauses.append))
            self.assertEqual(pauses, [0.1])
            pauses.clear()
            with patch.object(market.os, "replace", side_effect=denied) as failed:
                self.assertIsNone(market.refresh_restock(path, fetch=read, clock=lambda: 1000, pause=pauses.append))
            self.assertEqual(failed.call_count, 3)
            self.assertEqual(pauses, [0.1, 0.2])
            self.assertEqual(list(Path(tmp).iterdir()), [path])
        service = SimpleNamespace(enabled=lambda: True,
                                  work_once=lambda: self.fail("must skip cycle"))
        with patch.object(worker, "refresh_restock", return_value=None):
            self.assertTrue(worker.step(service))


if __name__ == "__main__":
    unittest.main()
