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


# Promises are a pre-close behaviour: the 12/8 wind-down (shop.assortment) stops them, so these run before it.
@patch("shop.assortment.NO_NEW_SKU_AFTER", 10 ** 12)
@patch("shop.assortment.NO_RESTOCK_AFTER", 10 ** 12)
class PromiseTests(unittest.TestCase):
    def note(self, cover, restock=True):
        with patch("shop.assortment.live.cover_days", return_value=cover), \
                patch("shop.assortment.will_restock", return_value=restock), \
                patch.object(nb, "price_lines", lambda *a, **k: []), \
                patch.object(nb, "_catalog_sku_for", return_value="G82c2dc86"), \
                patch.object(nb.live, "remember_preorder") as preorder, patch.object(nb, "remember_promise") as promise:
            text = nb.companion_note({}, TEXT, UNITS, "G159be1f8", 1000, "손님", said="취나물 (G159be1f8)")
        return text, preorder.called, promise.called

    def test_no_promise_while_restock_cannot_keep_it(self):
        text, preorder, promise = self.note(1.6)
        self.assertIn("자반고등어는 지금 없습니다", text)
        self.assertNotIn("들여놓", text)
        self.assertFalse(preorder or promise)

    def test_a_promise_while_restock_can_keep_it(self):
        text, preorder, promise = self.note(1.2)
        self.assertIn("들여놓고", text)
        self.assertTrue(preorder and promise)

    def test_no_promise_for_what_restock_will_not_bring(self):          # 12/3 audit: promises nobody came back for
        text, preorder, promise = self.note(1.2, restock=False)
        self.assertIn("들여놓을 계획이 없습니다", text)
        self.assertFalse(promise)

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
            # 12/3: a promise alone no longer brings a SKU the market does not move fast enough for us
            with patch("shop.assortment.live.cover_days", return_value=1.2):
                self.assertTrue(all(r["priority"] == 0 for r in assortment_plan(**args)))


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


class WrongProductGuardTests(unittest.TestCase):
    """Whatever path picks the SKU, a product the customer did not name is never the answer to one they did."""
    UNITS = [{"sku": "G159be1f8", "name": "[반찬천국] 취나물"},
             {"sku": "Ge7c7a1f6", "name": "크리넥스 3겹 데코&소프트 와이드 35mX24롤"},
             {"sku": "G0467ce40", "name": "2026년 햅쌀 씻어나온쌀 5kg 상등급"},
             {"sku": "G82c2dc86", "name": "Fresh 노르웨이산 자반고등어 /1손 (2미) / 대 / 800g 내외"}]

    def test_todays_wrong_answers_are_blocked(self):
        cases = [("노르웨이산 자반고등어나 집 반찬으로 먹을 생선 있나요?", "G159be1f8"),   # 22:04
                 ("혼자 먹을 시금치가 필요해요. 결제서 부탁해요.", "Ge7c7a1f6"),             # 12:33
                 ("독도사랑 새청무 쌀 5kg 재고가 아직 있나요?", "G0467ce40")]               # 10:00 (other 5 kg rice)
        for text, wrong in cases:
            self.assertTrue(nb.offered_mismatch(text, self.UNITS, wrong), text)

    def test_right_answers_pass(self):
        self.assertEqual(nb.offered_mismatch("자반고등어 2미 소비기한 알려주세요", self.UNITS, "G82c2dc86"), [])
        self.assertEqual(nb.offered_mismatch("취나물 있나요", self.UNITS, "G159be1f8"), [])
        self.assertEqual(nb.offered_mismatch("G0467ce40 주세요", self.UNITS, "G0467ce40"), [])     # code given
        self.assertEqual(nb.offered_mismatch("지난번 그거 들어왔나요?", self.UNITS, "G159be1f8"), [])  # nothing named
        self.assertEqual(nb.offered_mismatch("햅쌀 5kg 있나요", self.UNITS, "G0467ce40"), [])

    def test_alternatives_are_only_of_the_same_kind(self):
        with patch.object(nb, "price_lines", lambda p, u, skus, now, limit=6, text="": [s for s in skus[:limit]]):
            veg = nb.stock_summary({}, self.UNITS, 0, "시금치 있나요")
            nothing = nb.stock_summary({}, self.UNITS, 0, "가자미 있나요")
        self.assertIn("G159be1f8", veg)                            # 취나물 is a vegetable like 시금치
        self.assertNotIn("Ge7c7a1f6", veg)                         # tissues are not
        self.assertNotIn("Ge7c7a1f6", nothing)


class PersonalPriceTests(unittest.TestCase):
    def cap(self, info, shop_price=None):
        with patch.object(nb.live, "customer", return_value=info), \
                patch.object(nb.live, "shop_price", return_value=shop_price), \
                patch.object(nb, "_category_of_sku", return_value="식품>두부"):
            return nb.personal_cap("이난임", "G5c96ee78", "seochanit")

    def test_a_known_household_is_priced_under_its_usual_shop(self):
        info = {"cats": {"식품>두부": {"shop": "lee-sungsoo", "price": 3200, "sku": "G5c96ee78"}}}
        self.assertEqual(self.cap(info, shop_price=3000), (2940, 3000))               # 2% under that shop now
        self.assertEqual(self.cap(dict(info, sensitive=True), shop_price=3000), (2880, 3000))   # 4% if sensitive
        self.assertEqual(self.cap(info), (3136, 3200))                                # else what it paid for it

    def test_unknown_households_and_our_own_shop_get_no_cap(self):
        self.assertEqual(self.cap({}), (None, None))
        mine = {"cats": {"식품>두부": {"shop": "seochanit", "price": None, "sku": "Gother"}}}
        self.assertEqual(self.cap(mine, shop_price=3000), (None, None))


class SourceHygieneTests(unittest.TestCase):
    def test_no_control_characters_in_code(self):
        # 12/2: a patch wrote a backspace (\x08) into a regex, silently dropping every size from the forum notices
        import pathlib
        import re
        for path in [*pathlib.Path("shop").glob("*.py"), *pathlib.Path(".").glob("*.py")]:
            text = path.read_text(encoding="utf-8")
            self.assertIsNone(re.search(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]", text), str(path))
