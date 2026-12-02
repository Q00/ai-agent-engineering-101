"""Invariants across mechanisms added on 12/2, so that one fix never undoes another.

1. A promise to stock is made only when restock can keep it, and restock never lets a promise past the cash guard.
2. A switchback re-judgement that another change cut short restores the change it was testing (the approval).
3. The market-linked price, regular/apology discounts, campaign prices and costs compose without a price above the
   everyday one or below cost.
"""
import os
os.environ.setdefault("SHOP_LIVE_SIGNALS", "0")
import unittest
from unittest.mock import patch

import dashboard_watch as d
from shop import direct_checkout as dc
from shop import negotiation_bridge as nb
from shop.assortment import assortment_plan
from shop.policy import Market

UNITS = [{"sku": "G159be1f8", "name": "[반찬천국] 취나물"}]
TEXT = "취나물 있나요? 자반고등어도 있으면 알려주세요."


class PromiseTests(unittest.TestCase):
    def note(self, cover):
        with patch("shop.assortment.live.cover_days", return_value=cover), \
                patch.object(nb, "price_lines", lambda *a, **k: []), \
                patch.object(nb, "_catalog_sku_for", return_value="G82c2dc86"), \
                patch.object(nb.live, "remember_preorder") as preorder, patch.object(nb, "remember_promise") as promise:
            text = nb.companion_note({}, TEXT, UNITS, "G159be1f8", 1000, "손님", said="취나물 (G159be1f8)")
        return text, preorder.called, promise.called

    def test_no_promise_while_restock_cannot_keep_it(self):
        text, preorder, promise = self.note(1.6)
        self.assertIn("자반고등어는 지금 없습니다", text)
        self.assertNotIn("들여놓겠습니다", text)
        self.assertFalse(preorder or promise)

    def test_a_promise_while_restock_can_keep_it(self):
        text, preorder, promise = self.note(1.2)
        self.assertIn("들여놓겠습니다", text)
        self.assertTrue(preorder and promise)

    def test_restock_never_lets_a_promise_past_the_cash_guard(self):
        catalog = [{"sku": "G82c2dc86", "name": "자반고등어 800g", "kind": "food", "list_price": 9000, "shelf_hours": 96}]
        shops = [{"name": n, "url": f"https://{n}.invalid", "stock": {}} for n in ("own", "east", "west")]
        ledger = [{"seq": i, "ts": 990, "round": 4, "kind": "settle",
                   "data": {"sku": "G82c2dc86", "shop": ("east", "west")[i % 2], "grade": "B", "amount": 6000}}
                  for i in range(1, 6)]
        args = dict(catalog=catalog, shops=shops, ledger=ledger, posts=[], own_shop="own", now=1000)
        with patch("shop.assortment.live.preorders", return_value={"G82c2dc86": 990}):
            with patch("shop.assortment.live.cover_days", return_value=1.6):
                self.assertEqual(assortment_plan(**args), [])
            with patch("shop.assortment.live.cover_days", return_value=1.2):
                self.assertEqual([r["sku"] for r in assortment_plan(**args)], ["G82c2dc86"])


class RejudgeConflictTests(unittest.TestCase):
    def test_a_cut_switchback_restores_the_approved_value(self):
        policy = {"values": {"list_target_bps": 7200}, "approved": [], "auto_at": {}, "history": [
            {"at": 10, "source": "승인", "title": "정산 39%", "values": {"list_target_bps": 7000}},
            {"at": 20, "source": "재판", "title": "재판정: 정산 39%", "values": {"list_target_bps": 7200}}]}
        cut = [{"title": "[재판] 재판정: 정산 39%: {'list_target_bps': 7200}", "verdict": "pending",
                "window_h": 1.1, "changed_at": 20, "confounded": False}]             # cut by a later change
        self.assertTrue(d.abandon_cut_rejudge(policy, cut, 30_000, {}))
        self.assertEqual(policy["values"]["list_target_bps"], 7000)
        self.assertFalse(d.abandon_cut_rejudge(policy, cut, 31_000, {}))       # once
        running = [dict(cut[0], changed_at=30_000 - 3600, window_h=1.0)]      # still growing inside its window
        self.assertFalse(d.abandon_cut_rejudge({**policy, "rolled_back": []}, running, 30_000, {}))


class PriceCompositionTests(unittest.TestCase):
    NOW = 1_000_000

    def row(self, **extra):
        return {"sku": "G0746760c", "grade": "B", "list_price": 4580, "expires_at": self.NOW + 80 * 3600,
                "cert": {"supplied_at": self.NOW - 3600}, "unit": "u1", "cost": 1500, **extra}

    def market(self):
        return Market("4", self.NOW, self.NOW + 15, self.NOW + 180, 100, 105, 5_000_000, 0, 0)

    def test_discounts_apply_on_the_market_price_and_never_below_cost(self):
        with patch.object(dc.live, "market_price", return_value=2617):
            base, _ = dc.list_anchor_price(self.row(), 1500, self.market(), self.NOW)
            loyal, _ = dc.list_anchor_price(self.row(), 1500, self.market(), self.NOW, loyal=True)
            sorry, _ = dc.list_anchor_price(self.row(), 1500, self.market(), self.NOW, goodwill=True)
            tight, _ = dc.list_anchor_price(self.row(), 2550, self.market(), self.NOW, goodwill=True)
        self.assertTrue(sorry < loyal < base)
        self.assertGreater(tight, 2550)                                       # cost and margin still bind

    def test_a_campaign_never_charges_more_than_the_everyday_market_price(self):
        campaign = {"unit_ids": ["u1"], "price": 3300, "event_ref": "competitive:x", "unit_costs": {}}
        with patch.object(dc.live, "market_price", return_value=2617):
            price, kind, _ = dc.stock_price(self.row(), campaign, {}, market=self.market(), now=self.NOW)
        self.assertLess(price, 3300)
        self.assertEqual(kind, "market")


if __name__ == "__main__":
    unittest.main()
