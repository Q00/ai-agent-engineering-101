"""Cover food quote rejection handling before and after a restock upgrade."""

from pathlib import Path
from unittest.mock import patch

from tests import test_restock_budget as fixture
from tests import test_restock_cooldown as cooldown


class RestockFoodQuoteCooldownTests(cooldown.RestockCooldownTests):
    def setUp(self):
        draft = Path(fixture.DRAFT).with_name("agent.v1.68.json")
        with patch.object(fixture, "DRAFT", draft):
            fixture.RestockBudgetTests.setUp(self)
        self.last = {}
        self.env = self.run_restock.__globals__
        self.env["open"] = self.open_result

    def test_food_quote_with_positive_margin(self):
        now = fixture.NOW
        self.quote_price = 3000
        rice = fixture.RICE
        for current in (now, now + 1200, now + 2400):
            result = self.open_window(current, cost=2700)
            self.assertEqual(result["quote_rejections"][0][1], "food quote")
            self.assertIn(rice, result["quote_run"]["quoted"])
            self.assertEqual(result["quote_run"]["skipped"], {})
            self.assertEqual(self.last["quote_retry"][rice][1:], [None, 0])
        self.kit.pay.assert_not_called()

    def test_existing_food_cooldown_is_discarded_on_upgrade(self):
        now = fixture.NOW
        rice = fixture.RICE
        self.last = {"quote_retry": {
            rice: [now - 1200, "food quote", 2],
            fixture.LEEK: [now - 1200, "shelf<24h", 2],
        }}
        self.quote_price = 3000
        result = self.open_window(now, cost=2700)
        self.assertEqual(result["quote_run"]["quoted"], [rice])
        self.assertEqual(result["quote_run"]["skipped"], {fixture.LEEK: "shelf<24h"})
        self.assertEqual(result["quote_rejections"][0][1], "food quote")
        self.kit.pay.assert_not_called()
