from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from promotion_watch import choose_publication, forum_slice, main
from rank_watch import check_settlements
from shop.forum_outreach import attributed_thread, discovery_metrics, select_forum_reply
from shop.store import Store


SKU = "G08f8a849"
CATALOG = [{"sku": SKU, "name": "청산 햅쌀 5kg"}, {"sku": "G12345678", "name": "청산 햅쌀 2kg"}]
OWN = {"name": "seochanit", "stock": {SKU: 1}}


def post(ident, text, *, author="customer", role="buyer", ts=990, thread=None):
    return {"id": ident, "text": text, "author": author, "role": role, "round": 4, "ts": ts, "thread": thread}


class ForumOutreachTests(unittest.TestCase):
    def test_real_request_displaces_broadcast_and_respects_variant_and_budget(self):
        buyer = post(12, "쌀 5kg 구해요. B등급 13,000 credits 이하")
        selected = select_forum_reply([buyer], [], CATALOG, OWN["stock"], shop="seochanit", now=1000)
        self.assertEqual((selected.thread, selected.sku, selected.grade, selected.budget), (12, SKU, "B", 13000))
        addressed = dict(buyer, text="seochanit " + buyer["text"])        # replies go to those who address us
        choice = choose_publication(CATALOG, [addressed], [], OWN, 1000, None, (SKU, "competitive"), (SKU,))
        self.assertEqual(choice[0], "reply:12")
        self.assertIn("thread=12, refs=[]", choice[1])
        self.assertIn('"thread": 12,', choice[1])                # a bare integer: forum_ops rejects "12"
        self.assertNotIn(buyer["text"], choice[1])
        wrong_pack = post(12, "쌀 2kg 구해요")
        self.assertIsNone(select_forum_reply([wrong_pack], [], CATALOG, OWN["stock"], shop="seochanit", now=1000))

    def test_closed_request_and_competitor_purchase_do_not_draw_ads(self):
        buyers = [post(12, "쌀 5kg 구해요"), post(14, "쌀 5kg 다른가게에서 샀어요", ts=995)]
        self.assertIsNone(select_forum_reply(buyers, [], CATALOG, OWN["stock"], shop="seochanit", now=1000))
        declined = post(15, "다른가게 쌀 5kg 알아봤는데 오늘은 안 샀어요")
        self.assertIsNone(select_forum_reply([declined], [], CATALOG, OWN["stock"], shop="seochanit", now=1000))

    def test_support_targets_the_buyer_comment_below_our_own_post(self):
        shop_entry = post(9, "쌀 안내", author="seochanit", role="shop")
        comment = post(12, "돈이 나갔는데 결제가 안됐어요", thread=9)
        result = choose_publication(CATALOG, [comment], [shop_entry], OWN, 1000, None, None, (SKU,))
        self.assertEqual(result[0], "reply:12")
        self.assertIn("같은 거래", result[1])
        answer = post(13, "같은 대화에서 확인하겠습니다", author="seochanit", role="shop", thread=12)
        self.assertIsNone(choose_publication(CATALOG, [comment], [shop_entry, answer], OWN, 1000, None, None, (SKU,)))

    def test_our_public_reply_is_read_back_once_before_attribution(self):
        with TemporaryDirectory() as folder:
            store = Store(Path(folder) / "state.sqlite3")
            store.initialize()
            buyer = post(12, "쌀 5kg 구해요")
            answer = post(13, f"seochanit에 #12 {SKU} 문의", author="seochanit", role="shop", thread=12)
            for now in (1000, 1001):
                self.assertIsNone(choose_publication(CATALOG, [buyer], [answer], OWN, now, store, None, ()))
            self.assertIsNone(choose_publication(CATALOG, [buyer], [], OWN, 1002, store, None, ()))
            self.assertEqual(attributed_thread(store, f"#12 {SKU} 가격 확인", SKU, 1002), 12)
            self.assertIsNone(attributed_thread(store, f"#999 {SKU}", SKU, 1002))

    def test_reply_reader_backfills_when_recent_shop_page_started_too_late(self):
        earlier, latest = post(25, "old"), post(125, "new")
        feed = {"/api/forum?role=shop&limit=100": [latest],
                "/api/forum?role=shop&since=19&limit=100": [earlier, latest]}
        with patch("promotion_watch.get", side_effect=feed.__getitem__):
            self.assertEqual(forum_slice("shop", 19), [earlier, latest])

    def test_watch_dispatches_the_reply_through_the_existing_operator_route(self):
        with TemporaryDirectory() as folder:
            runtime = Path(folder)
            database = runtime / "negotiation" / "state.sqlite3"
            Store(database).initialize()
            checkpoint = runtime / "promotion-watch-state.json"
            # our own root post 320 s ago: past the 300 s posting gap, inside the 360 s notice gap, so the
            # customer's request takes the slot
            endpoints = {"/api/restock": {"round": 4},
                         "/api/forum?role=shop&limit=100": [post(5, "쌀 안내", author="seochanit", role="shop", ts=680)],
                         "/api/catalog": CATALOG, "/api/shops": {"shops": [OWN]}, "/api/ledger?after=-500": [],
                         "/api/forum?role=buyer&limit=100": [post(12, "seochanit 쌀 5kg 구해요")]}
            with patch("promotion_watch.RUNTIME", runtime), patch("promotion_watch.STATE", checkpoint), patch(
                "promotion_watch.checkpoint", side_effect=lambda value: checkpoint.write_text(f'{{"last_signal":{value}}}')
            ), patch("sys.argv", ["promotion_watch.py", "--once"]), patch("promotion_watch.time.time", return_value=1000), patch(
                "promotion_watch.get", side_effect=endpoints.__getitem__
            ), patch("promotion_watch.urlopen"), patch("promotion_watch.json.load", return_value={"agent": "seochanit"}), patch(
                "promotion_watch.notify"
            ) as notify:
                # The persisted checkpoint uses json.loads; only the mini-app response uses json.load.
                self.assertEqual(main(), 0)
            notify.assert_called_once()
            self.assertIn("thread=12", notify.call_args.kwargs["text"])

    def test_market_audit_does_not_count_buyer_talk_as_a_settlement(self):
        shops = [{"name": "seochanit", "url": "https://own.example"}, {"name": "competitor"}]
        posts = [post(9, "쌀 안내", author="seochanit", role="shop"), post(10, "감사해요", thread=9),
                 post(11, "문의에 답변", author="seochanit", role="shop", thread=10)]
        talks = [{"round": 4, "ts": 990, "to": "competitor", "to_role": "shop", "from_role": "buyer"}]
        ledger = [{"round": 4, "ts": 990, "kind": "settle", "data": {"shop": "https://own.example/", "amount": 500, "shop_fee": 215}}]
        results = discovery_metrics(posts, talks, ledger, shops, start=980, end=1000)
        self.assertEqual(dict(results["seochanit"]), {"posts": 1, "replies": 1, "buyer_mentions": 1,
                                                     "settled": 1, "visible_net_credits": 285})
        self.assertEqual(dict(results["competitor"]), {"buyer_inbox_events": 1})

    def test_latest_settlement_is_checked_while_an_old_checkout_is_still_pending(self):
        with TemporaryDirectory() as folder:
            store = Store(Path(folder) / "state.sqlite3")
            store.initialize()
            recent = [{"seq": 5001, "ts": 900}]
            history = [{"seq": 1, "ts": 100}, {"seq": 2, "ts": 130}]
            pages = {"/api/ledger?after=-500": recent, "/api/ledger?after=0": history, "/api/ledger?after=2": []}
            with patch("rank_watch.get", side_effect=pages.__getitem__), patch(
                "rank_watch.pending_sales", return_value={"older": ("id", {"iat": 120})}
            ), patch("rank_watch.reconcile_stock_sales", return_value=0) as reconcile:
                self.assertEqual(check_settlements(store, None), 2)
            self.assertEqual([call.args[-1] for call in reconcile.call_args_list], [recent, history])
