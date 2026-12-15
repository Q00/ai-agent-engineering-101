"""Compare the quote diagnostics with the v1.64 purchase and rejection decisions."""
from pathlib import Path
import json
from unittest.mock import mock_open, patch

from tests import test_restock_budget as fixture


class RestockRejectionTests(fixture.RestockBudgetTests):
    def setUp(self):
        draft = Path(fixture.DRAFT).with_name("agent.v1.65.json")
        with patch.object(fixture, "DRAFT", draft):
            super().setUp()

    def test_live_margin_includes_comparator_and_floor(self):
        self.call_seconds = 0
        self.quote_cost = 4000
        case = self.fixture(fixture.NOW)
        case["trend"]["prices"][fixture.RICE]["B"]["n"] = 19
        output = self.run_restock({"fixture": case}, self.kit)
        self.assertEqual(output["quote_rejections"][0], [
            fixture.RICE, "live margin -1240", -1240,
            [["B", 4000, "B:p25*1", 3000, 19, 4420, -1240]],
        ])
        self.assertEqual(len(output["quote_rejections"]), len(output["log"]))
        observation = json.dumps({"ok": True, "result": output})[:2000]
        start = observation.index('"quote_rejections": ') + len('"quote_rejections": ')
        self.assertEqual(json.JSONDecoder().raw_decode(observation[start:])[0], output["quote_rejections"])
        self.kit.pay.assert_not_called()

    def test_fallback_and_food_guard_record_actual_adjustments(self):
        audit = self.run_restock.__globals__["rejection"]
        units = [{"grade": "A", "cost": 1000}, {"grade": "B", "cost": 900}]
        prices = {"B": {"p25": 1290, "n": 3}}
        _, _, _, lot = audit(fixture.LEEK, "live margin -1", units, prices, -1)
        self.assertEqual(lot[0], ["A", 1000, "B:p25*0.85", 1096.5, 3, 1330, -124.465])
        self.assertEqual(lot[1], ["B", 900, "B:p25*1", 1290, 3, 1227, 167.1])

        self.call_seconds = 0
        self.quote_price = 1000
        case = self.fixture(fixture.NOW, price={fixture.RICE: 1290, fixture.LEEK: 500})
        case["trend"]["prices"][fixture.RICE]["B"]["n"] = 3
        output = self.run_restock({"fixture": case}, self.kit)
        self.assertEqual(output["quote_rejections"][0], [
            fixture.RICE, "food quote", 67.1,
            [["B", 1000, "B:p25*0.97", 1251.3, 3, 1330, 28.787]],
        ])
        self.kit.pay.assert_not_called()

    def test_paid_quote_keeps_the_existing_result(self):
        self.call_seconds = 0
        self.quote_price = 1000
        self.kit.pay.side_effect = None
        self.kit.pay.return_value = "fixture-transaction"
        original = self.run_restock.__globals__["httpx"].post
        def transport(url, *, json, **kwargs):
            if "tx_hash" in json:
                return fixture.SimpleNamespace(status_code=200)
            response = original(url, json=json, **kwargs)
            payload = dict(response.json(), quote="fixture-quote")
            return fixture.SimpleNamespace(status_code=402, json=lambda: payload)
        self.run_restock.__globals__["httpx"].post = transport
        self.run_restock.__globals__["open"] = mock_open()
        case = self.fixture(fixture.NOW)
        output = self.run_restock({"fixture": case}, self.kit)
        self.assertNotIn("quote_rejections", output)
        self.assertTrue(all(row["bought"] for row in output["log"]))
        self.assertEqual(self.kit.pay.call_count, len(output["log"]))
