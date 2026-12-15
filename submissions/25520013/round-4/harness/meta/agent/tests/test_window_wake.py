from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import Mock, patch
from types import SimpleNamespace

from harness import standing_buy, window_wake


class WindowWakeTests(TestCase):
    def test_saved_late_order_claims_next_actual_window_once(self):
        with TemporaryDirectory() as folder:
            root = Path(folder)
            order = root / "order.json"
            attempts = root / "attempts.jsonl"
            now = 10000
            kit = SimpleNamespace()
            test_buy = Mock(return_value="OK\n요청 12개 · 견적 4개 · 매입 확정 1개\n")
            items = [{"sku":"G08f8a849","qty":5},{"sku":"G380d677e","qty":3},{"sku":"G0746760c","qty":4}]
            with patch.multiple(standing_buy,ORDER=order,ATTEMPTS=attempts):
                with patch.object(standing_buy.time,"time",return_value=now):
                    standing_buy.save_late(items, {"opens_at":now-85,"open":True})
                self.assertIsNone(standing_buy.state()["pending"]["opens_at"])
                announced = {"open":False,"opens_at":now+1191,"closes_at":now+1371}
                with patch.object(standing_buy.time,"time",return_value=now+1170):
                    self.assertIsNone(standing_buy.execute(kit,announced,execute_buy=test_buy))
                window = dict(announced,open=True)
                with patch.object(standing_buy.time,"time",return_value=now+1195):
                    result=standing_buy.execute(kit,window,execute_buy=test_buy)
                    self.assertIn("매입 확정 1개",result)
                    self.assertIsNone(standing_buy.execute(kit,window,execute_buy=test_buy))
                self.assertEqual(test_buy.call_count,1)
                self.assertEqual([r["qty"] for r in test_buy.call_args.args[0]],[5,3,4])
                self.assertIn("매입 확정 1개",standing_buy.observation()[0])

    def test_prefers_existing_loop_and_only_schedules_one_phase_per_window(self):
        with TemporaryDirectory() as folder:
            root=Path(folder)
            buy=root/"agent/toolsrc/buy/logic.py"
            buy.parent.mkdir(parents=True)
            buy.write_text("SCHEDULE_STANDING = True")
            (root/window_wake.STATE).parent.mkdir(parents=True)
            now=10000
            status=Mock(return_value=dict(opens_at=now+40,closes_at=now+220,open=False))
            with patch.object(window_wake,"api_status",status), patch.object(window_wake.subprocess,"Popen") as launch:
                window_wake.arm(root,now)
                window_wake.arm(root,now+3)
            self.assertEqual(launch.call_count,1)
            self.assertEqual(launch.call_args.args[0][-2:],[str(now+40),"before"])
