from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from promotion_watch import campaign_waiting, current_restock_round, demand_focus, dispatch_restock, due_at, operator_text
from shop.store import Store


class PromotionWatchTests(unittest.TestCase):
    def test_closed_window_dispatches_only_confirmation_for_a_known_payment(self):
        with TemporaryDirectory() as directory:
            runtime = Path(directory)
            store = Store(runtime / "negotiation" / "state.sqlite3")
            store.initialize()
            op = "supply:old"
            store.open_operation(op, "4", "supply", "seochanit", "old", 900, 800)
            store.pending(op, 801)
            window = {"round": 4, "open": False, "opens_at": 1200, "closes_at": 1380, "now": 1000}
            app = {"agent": "seochanit", "forged": {"wholesale_ops": "registered"}}
            with patch("promotion_watch.RUNTIME", runtime), patch("promotion_watch.urlopen"), patch(
                "promotion_watch.json.load", return_value=app
            ), patch("promotion_watch.notify", return_value=200) as notify, patch("promotion_watch.time.time", return_value=1000):
                self.assertEqual(dispatch_restock(window), "transfer_hash_unknown")
                notify.assert_not_called()
                store.observe("4", "supply_transfer", op, 801, 801, {"confirmation": {"tx_hash": "fixture"}})
                self.assertEqual(dispatch_restock(window), "dispatched")
                self.assertEqual(dispatch_restock(window), "awaiting_tool")
                notify.assert_called_once()
                self.assertIn("op=reconcile_supply", notify.call_args.kwargs["text"])
                self.assertNotIn("fill_assortment", notify.call_args.kwargs["text"])

    def test_lost_dispatch_can_retry_but_two_watchers_and_started_fill_cannot_duplicate_it(self):
        with TemporaryDirectory() as directory:
            runtime = Path(directory)
            app = {"agent": "seochanit", "forged": {"wholesale_ops": "registered"}}
            with patch("promotion_watch.RUNTIME", runtime), patch("promotion_watch.urlopen"), patch(
                "promotion_watch.json.load", return_value=app
            ), patch("promotion_watch.notify", side_effect=[TimeoutError(), 200]) as dispatch, patch(
                "promotion_watch.time.time"
            ) as clock:
                window = {"round": 4, "open": True, "opens_at": 1000, "closes_at": 1180, "now": 1001}
                clock.return_value = window["now"]
                self.assertEqual(dispatch_restock(window), "dispatch_unconfirmed")
                self.assertEqual(dispatch_restock(window), "awaiting_tool")
                clock.return_value = window["now"] = 1067
                self.assertEqual(dispatch_restock(window), "dispatched")
                store = Store(runtime / "negotiation" / "state.sqlite3")
                store.claim_work("4", "restock", "seochanit:1000", 1068, 240)
                clock.return_value = window["now"] = 1070
                self.assertEqual(dispatch_restock(window), "tool_started")
                self.assertEqual(dispatch.call_count, 2)
        with self.assertRaises(ValueError):
            current_restock_round({"error": "temporary"})

    def test_due_honors_both_public_posts_and_recent_local_nudges(self):
        posts = [{"author": "seochanit", "role": "shop", "round": 4, "ts": 900},
                 {"author": "other", "role": "shop", "round": 4, "ts": 990},
                 {"author": "seochanit", "role": "buyer", "round": 4, "ts": 995}]
        self.assertEqual(due_at(posts, 1000, 800), 1201)
        self.assertEqual(due_at(posts, 1000, 980), 1201)
        self.assertEqual(due_at(posts, 1230, 1210), 1345)
        confirmed = [*posts, dict(posts[0], ts=1229)]
        self.assertEqual(due_at(confirmed, 1230, 1210), 1530)
        self.assertIsNone(due_at([{"ts": 990}] * 100, 1000, 980))

    def test_regular_stock_qualifies_and_discount_copy_keeps_the_requested_format(self):
        message = operator_text(12)
        self.assertIn("유통기한이 넉넉한 재고도", message)
        self.assertIn("[마감임박]", message)
        self.assertIn("고유 구매자와 정산", message)

    def test_buyer_demand_updates_card_and_recent_posts_rotate_to_other_stock(self):
        eggs, rice = "G11111111", "G22222222"
        catalog = [{"sku": sku, "name": name, "kind": "food", "list_price": 5000}
                   for sku, name in ((eggs, "계란"), (rice, "쌀"))]
        shops = {"shops": [{"name": "seochanit", "stock": {eggs: 1, rice: 5}}]}
        buyer = {"role": "buyer", "round": 4, "author": "household", "ts": 998,
                 "id": 10, "text": "계란 구해요"}
        shop_post = {"role": "shop", "round": 4, "author": "seochanit", "ts": 999, "text": f"계란 {eggs}"}
        priority, promote = demand_focus(catalog, shops, [], [buyer], [shop_post], 1000)
        self.assertEqual(priority, (eggs, rice))
        self.assertEqual(promote, (rice,))
        self.assertIn(rice, operator_text(12, focus=promote))
        self.assertIn("op=price_list", operator_text(12, focus=promote))   # 12/2: one verified price list per post

    def test_next_slot_retries_the_original_discount_until_publicly_confirmed(self):
        sku = "G3314c8d9"
        with TemporaryDirectory() as temp:
            state = Path(temp) / "state.sqlite"
            store = Store(state)
            store.initialize()
            ref = f"conversion:{sku}:100"
            store.observe("4", f"campaign_price:{sku}", ref, 100, 100,
                          {"event_ref": ref, "price": 5415, "valid_until": 1300, "unit_ids": ["u1", "u2"]})
            ordinary = {"author": "seochanit", "role": "shop", "round": 4, "text": f"{sku} 판매 안내"}
            self.assertEqual(campaign_waiting([ordinary], sku, 110, state), (sku, "conversion"))
            self.assertIn(f"sku={sku}", operator_text(12, (sku, "conversion")))
            posted = dict(ordinary, text=f"[마감임박] {sku} 5,415 credits · 할인 종료 01-01 09:21 KST")
            self.assertIsNone(campaign_waiting([ordinary, posted], sku, 111, state))
            self.assertIsNone(campaign_waiting([], sku, 1300, state))
            store.observe("4", "campaign_price:other", "competitive:other:B:100", 100, 100,
                          {"event_ref": "competitive:other:B:100", "price": 3150, "valid_until": 500,
                           "unit_ids": ["u3", "u4"]})
            self.assertEqual(campaign_waiting([ordinary], None, 110, state), ("other", "competitive"))
