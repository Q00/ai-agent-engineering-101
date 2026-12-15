import os
os.environ.setdefault("SHOP_LIVE_SIGNALS", "0")  # the live signals file must not change expected results
import json
from pathlib import Path
import sqlite3
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

import dashboard_watch
from promotion_watch import choose_publication, market_movers
from shop.forum_outreach import forum_reply_prompt, select_forum_reply
from shop.presence import village_first

SKU, MOVER = "G08f8a849", "G0aaaaaaa"
CATALOG = [{"sku": SKU, "name": "청산 햅쌀 5kg"}, {"sku": MOVER, "name": "친환경 두부 300g"}]
OWN = {"name": "seochanit", "stock": {SKU: 1}}


def post(ident, text, *, author="customer", ts=990):
    return {"id": ident, "text": text, "author": author, "role": "buyer", "round": 4, "ts": ts, "thread": None}


def settle(sku, ts):
    return {"round": 4, "kind": "settle", "ts": ts, "data": {"sku": sku, "shop": "peer"}}


# Promises are a pre-close behaviour: the 12/8 wind-down (shop.assortment) stops them, so these run before it.
@patch("shop.assortment.NO_NEW_SKU_AFTER", 10 ** 12)
@patch("shop.assortment.NO_RESTOCK_AFTER", 10 ** 12)
class PreorderReplyTests(unittest.TestCase):
    def test_request_for_a_fast_mover_we_lack_gets_a_next_window_promise(self):
        buyer = post(21, "두부 300g 구해요", author="민지")
        self.assertIsNone(select_forum_reply([buyer], [], CATALOG, OWN["stock"], shop="seochanit", now=1000))
        reply = select_forum_reply([buyer], [], CATALOG, OWN["stock"], shop="seochanit", now=1000, movers={MOVER})
        self.assertEqual((reply.kind, reply.sku, reply.thread, reply.author), ("preorder", MOVER, 21, "민지"))
        prompt = forum_reply_prompt(reply, "seochanit")
        self.assertIn("다음 도매 입고", prompt)
        self.assertIn(f"#21 {MOVER}", prompt)
        self.assertNotIn(buyer["text"], prompt)

    def test_stock_on_hand_still_wins_over_a_promise(self):
        posts = [post(21, "두부 300g 구해요", ts=995), post(22, "쌀 5kg 구해요", ts=990)]
        reply = select_forum_reply(posts, [], CATALOG, OWN["stock"], shop="seochanit", now=1000, movers={MOVER})
        self.assertEqual((reply.kind, reply.sku), ("offer", SKU))

    def test_movers_need_four_market_sales_in_three_hours_and_no_stock(self):
        now = 20_000
        ledger = [settle(MOVER, now - 60 * i) for i in range(4)] + [settle(SKU, now - 60 * i) for i in range(5)]
        ledger += [settle("G0bbbbbbb", now - 60 * i) for i in range(3)]
        ledger += [settle("G0ccccccc", now - 4 * 3600) for _ in range(6)]
        with patch("shop.live.cover_days", return_value=0.8):
            self.assertEqual(market_movers(ledger, OWN, now), {MOVER})
        with patch("shop.live.cover_days", return_value=1.6):    # restock would refuse a new SKU: promise nothing
            self.assertEqual(market_movers(ledger, OWN, now), set())

    def test_choosing_a_promise_records_it_for_restock(self):
        buyer = post(21, "seochanit 두부 300g 구해요", author="민지")      # replies go to those who address us
        with patch("shop.live.remember_preorder") as remember:
            kind, _ = choose_publication(CATALOG, [buyer], [], OWN, 1000, None, None, (), movers={MOVER})
        self.assertEqual(kind, "reply:21")
        remember.assert_called_once_with(MOVER, 1000)


class Item:
    def __init__(self, sku, name):
        self.sku, self.name = sku, name


class VillageCardTests(unittest.TestCase):
    def test_top_village_needs_lead_the_card(self):
        items = [Item("A1", "청산 햅쌀 5kg"), Item("B2", "푸른 샴푸 500ml"), Item("C3", "시금치 한단")]
        needs = {"생활용품": {"weight": 0.17, "words": ["샴푸", "치약"]},
                 "채소": {"weight": 0.10, "words": ["시금치", "알 "]},
                 "쌀": {"weight": 0.03, "words": ["쌀"]}}
        self.assertEqual(village_first(items, needs), ("B2", "C3"))
        self.assertEqual(village_first(items, {}), ())


class RollbackTests(unittest.TestCase):
    def test_an_approved_price_cut_judged_worse_reverts_to_the_earlier_value(self):
        policy = {"values": {"list_target_bps": 7000, "stock_soft_cap": 24}, "approved": [], "auto_at": {},
                  "history": [{"at": 10, "source": "자동", "title": "재고 줄이기", "values": {"stock_soft_cap": 24}},
                              {"at": 20, "source": "승인", "title": "정가 대비 39%", "values": {"list_target_bps": 7000}}]}
        strategy = {}
        results = [{"title": "[승인] 정가 대비 39%: {'list_target_bps': 7000}", "verdict": "worse", "objective_delta": -0.3}]
        self.assertTrue(dashboard_watch.rollback_worse(policy, results, 100, strategy))
        self.assertEqual(policy["values"]["list_target_bps"], 7200)            # nothing earlier: the default
        self.assertEqual(policy["history"][-1]["source"], "되돌림")
        self.assertFalse(dashboard_watch.rollback_worse(policy, results, 200, strategy))   # once only

    def test_flat_or_manual_changes_stay(self):
        policy = {"values": {"list_target_bps": 7000}, "history": [], "approved": [], "auto_at": {}}
        results = [{"title": "[승인] x", "verdict": "flat", "objective_delta": 0},
                   {"title": "[되돌림] y", "verdict": "worse", "objective_delta": -1}]
        self.assertFalse(dashboard_watch.rollback_worse(policy, results, 100, {}))


class RejudgeTests(unittest.TestCase):
    """12/2: the approved 0.70 price was judged on 0.6 h (a rollback came 0.65 h before it), so never judged."""
    def policy(self):
        return {"values": {"list_target_bps": 7000, "stock_soft_cap": 24}, "approved": [], "auto_at": {},
                "history": [{"at": 10, "source": "되돌림", "title": "되돌림: 상한", "values": {"stock_soft_cap": 24}},
                            {"at": 20, "source": "승인", "title": "견적 대비 정산 39%", "values": {"list_target_bps": 7000}}]}

    def test_a_cut_short_change_is_switched_back_then_restored_if_that_is_worse(self):
        import dashboard_watch as d
        policy, strategy = self.policy(), {}
        cut = [{"title": "[승인] 견적 대비 정산 39%: {'list_target_bps': 7000}", "verdict": "pending",
                "window_h": 0.6, "changed_at": 20, "objective_delta": 1.5}]
        self.assertFalse(d.schedule_rejudge(policy, cut, 20 + d.MIN_WINDOW - 1, strategy))   # not old enough yet
        self.assertTrue(d.schedule_rejudge(policy, cut, 20 + d.MIN_WINDOW, strategy))
        self.assertEqual(policy["values"]["list_target_bps"], 7200)                          # the earlier value
        self.assertFalse(d.schedule_rejudge(policy, cut, 20 + 2 * d.MIN_WINDOW, strategy))   # once only
        title = strategy["actions"][0]["title"]
        self.assertTrue(title.startswith("[재판]"))
        verdict = [{"title": title, "verdict": "worse", "objective_delta": -0.4}]
        self.assertTrue(d.rollback_worse(policy, verdict, 30_000, strategy))
        self.assertEqual(policy["values"]["list_target_bps"], 7000)                          # the change was better


class ReplyFilterTests(unittest.TestCase):
    def test_unaddressed_replies_give_way_to_notices(self):
        from promotion_watch import choose_publication
        catalog = [{"sku": "G08f8a849", "name": "청산 햅쌀 5kg"}]
        own = {"name": "seochanit", "stock": {"G08f8a849": 1}}
        buyer = {"id": 12, "text": "쌀 5kg 구해요", "author": "손님", "role": "buyer", "round": 4, "ts": 990, "thread": None}
        notice = {"id": 5, "text": "x", "author": "seochanit", "role": "shop", "round": 4, "ts": 500, "thread": None}
        kind, _ = choose_publication(catalog, [buyer], [notice], own, 1000, None, None, ("G08f8a849",))
        self.assertEqual(kind, "announcement")                         # no reply to an unaddressed request
        rival = dict(buyer, text="다른 가게에서 쌀 5kg 15,000크레딧이래요. 구해요")
        kind, _ = choose_publication(catalog, [rival], [notice], own, 1000, None, None, ("G08f8a849",))
        self.assertEqual(kind, "reply:12")                             # a quoted rival price we undercut


class LearnTests(unittest.TestCase):
    def test_only_valid_model_proposals_are_kept(self):
        from shop.lexicon_learn import validate
        body = {"terms": ["계란", "세제", "쌈채소"], "learned": {}}
        proposals = {"세탁세재": "세제", "샀어": "계란", "잎야채": "쌈채소", "냉장고": "가전제품", "abc": "계란"}
        self.assertEqual(validate(proposals, body, {"샀어"}), {"세탁세재": "세제", "잎야채": "쌈채소"})

    def test_a_desk_refusal_is_named_and_pauses_the_next_calls(self):
        import io
        import tempfile
        import urllib.error
        from pathlib import Path
        from shop import lexicon_learn
        with tempfile.TemporaryDirectory() as tmp:
            tmp = Path(tmp)
            (tmp / "lexicon.json").write_text('{"terms": ["계란"], "unmatched_customer_words": {"달걀": 3}}',
                                              encoding="utf-8")
            refusal = urllib.error.HTTPError("u", 429, "Too Many", {}, io.BytesIO(b'{"error": "budget"}'))
            calls = []

            def refuse(kit, prompt):
                calls.append(prompt)
                raise refusal
            with patch.object(lexicon_learn, "DESK_STATE", tmp / "desk.json"), \
                    patch.object(lexicon_learn.lexicon, "HERE", tmp / "lexicon.json"), \
                    patch.object(lexicon_learn.lexicon, "LEARNED_FILE", tmp / "learned.json"), \
                    patch.object(lexicon_learn, "_complete", refuse):
                first = lexicon_learn.refresh(None, now=1000)
                self.assertEqual((first["status"], first["reason"]), ("HTTP 429", '{"error": "budget"}'))
                self.assertEqual(first["paused_until"], 1000 + 6 * 3600)
                self.assertEqual(lexicon_learn.refresh(None, now=2000)["action"], "paused")
                self.assertEqual(len(calls), 1)
                self.assertTrue(lexicon_learn.desk_paused(2000, tmp / "desk.json"))
                second = lexicon_learn.refresh(None, now=1000 + 6 * 3600)   # pause over: one more try, longer pause
                self.assertEqual(second["paused_until"], 1000 + 6 * 3600 + 12 * 3600)
                with patch.object(lexicon_learn, "_complete", lambda kit, prompt: '{"달걀": "계란"}'):
                    learned = lexicon_learn.refresh(None, now=10 ** 6)
                self.assertEqual(learned["action"], "learned")
                self.assertFalse((tmp / "desk.json").exists())
                rule = urllib.error.HTTPError("u", 403, "Forbidden", {}, io.BytesIO(
                    b'{"error":{"reason":"not_the_kit"}}'))
                with patch.object(lexicon_learn, "_complete", lambda kit, prompt: (_ for _ in ()).throw(rule)):
                    refused = lexicon_learn.refresh(None, now=10 ** 6)
                self.assertTrue(lexicon_learn.desk_paused(10 ** 6 + 365 * 86400, tmp / "desk.json"))   # for good


class NamedProductTests(unittest.TestCase):
    def test_the_product_the_customer_named_beats_one_expiring_sooner(self):
        from shop.negotiation_bridge import loose_stock_sku, stocked_matches
        units = [{"sku": "G0467ce40", "name": "2026년 햅쌀 씻어나온쌀 5kg 상등급", "expires_at": 100},
                 {"sku": "G08f8a849", "name": "독도사랑 새청무 쌀 5kg / 26년산 햅쌀 / 상등급", "expires_at": 200}]
        text = "집에서 먹을 쌀을 사려고요. 독도사랑 새청무쌀 5kg B등급 재고가 있나요?"
        self.assertEqual(stocked_matches(text, units), ["G08f8a849"])
        self.assertEqual(loose_stock_sku(text, units), "G08f8a849")
        self.assertEqual(stocked_matches("쌀 5kg 있나요", units), ["G0467ce40"])   # no name named: turn over first


# Promises are a pre-close behaviour: the 12/8 wind-down (shop.assortment) stops them, so these run before it.
@patch("shop.assortment.NO_NEW_SKU_AFTER", 10 ** 12)
@patch("shop.assortment.NO_RESTOCK_AFTER", 10 ** 12)
class CompanionTests(unittest.TestCase):
    """12/2: 김동규 asked for 잎채소·상추, 취나물 and 계란 and heard only about 취나물."""
    UNITS = [{"sku": "G159be1f8", "name": "[반찬천국] 취나물"},
             {"sku": "G1f5bc355", "name": "당일수확 GAP인증 쌈채소 모듬 4종 1kg"}]
    TEXT = "집에서 비빔밥 해 먹을 신선한 잎채소나 상추가 있는지, 나물 반찬으로 취나물이 있는지요. 계란도 있으면 알려주세요."

    def test_synonyms_reach_our_stock(self):
        from shop.negotiation_bridge import stocked_matches, with_synonyms
        self.assertEqual(set(stocked_matches(with_synonyms(self.TEXT), self.UNITS)), {"G159be1f8", "G1f5bc355"})
        self.assertNotIn("생수", with_synonyms("나물 반찬"))

    def test_other_items_are_priced_or_promised_and_recorded(self):
        from shop import negotiation_bridge as nb
        with patch.object(nb, "price_lines", lambda p, u, skus, now, limit=6, text="": [f"{s} 5,940 credits" for s in skus]),                 patch.object(nb, "_catalog_sku_for", return_value="Gab7c8b3d"), patch("shop.assortment.will_restock", return_value=True),                 patch.object(nb.live, "remember_preorder") as preorder, patch.object(nb, "remember_promise") as promise:
            note = nb.companion_note({}, nb.with_synonyms(self.TEXT), self.UNITS, "G159be1f8", 1000, "김동규",
                                     said="취나물 (G159be1f8)")
        self.assertIn("G1f5bc355 5,940 credits", note)
        self.assertIn("계란은 지금 없습니다", note)
        self.assertIn("계란은 다음 도매 창에서 들여놓고", note)
        self.assertNotIn("비빔밥", note)                                     # a dish, not a product to stock
        preorder.assert_called_once_with("Gab7c8b3d", 1000)
        promise.assert_called_once_with("김동규", "Gab7c8b3d", 1000)


class CoverTests(unittest.TestCase):
    def test_units_older_than_48_hours_do_not_count_as_cover(self):
        with TemporaryDirectory() as folder:
            db = sqlite3.connect(Path(folder) / "m.sqlite")
            db.execute("create table events (seq integer primary key, ts real, round int, kind text, data text)")
            db.execute("create table shop_urls (url text unique, name text)")
            now = 300_000
            rows = [(now - 50 * 3600, "supply", {"shop": "seochanit", "qty": 2, "total": 20000, "units": ["old1", "old2"]}),
                    (now - 3600, "supply", {"shop": "seochanit", "qty": 1, "total": 6000, "units": ["new1"]}),
                    (now - 1800, "supply", {"shop": "peer", "qty": 1, "total": 9999, "units": ["p1"]}),
                    (now - 600, "settle", {"shop": "seochanit", "unit": "old2", "amount": 11000})]
            db.executemany("insert into events (ts, round, kind, data) values (?, 4, ?, ?)",
                           [(ts, kind, json.dumps(d)) for ts, kind, d in rows])
            db.commit()
            data = {"me": {"stock_cost": 16000}, "_own_settles": [{"ts": now - 600, "amount": 11000}]}
            with patch.object(dashboard_watch, "store", return_value=db):
                self.assertEqual(set(dashboard_watch.own_units(now)), {"old1", "new1"})
                net = 11000 - 110 - 210
                self.assertEqual(dashboard_watch.cover_days(data, now), round(6000 / net, 2))
            db.close()


if __name__ == "__main__":
    unittest.main()
