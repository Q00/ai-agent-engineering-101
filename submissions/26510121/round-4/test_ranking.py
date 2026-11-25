"""Ranking evidence must survive common confounders before it is recorded."""

from dataclasses import replace
import unittest

from rank_audit import compare
from shop.ranking import board_snapshot, isolated_change, logged_own_action, own_ledger_actions, own_rank_delta


def board(at, seq, alpha, beta, *, alive=True, round_number=4, only=True):
    shops = [{"name": "Alpha", "owner": {"login": "a"}, "rank": alpha, "alive": alive,
              "card": "https://alpha.example/.well-known/agent-card.json"},
             {"name": "Beta", "owner": {"login": "b"}, "rank": beta, "alive": True}]
    return board_snapshot({"round": round_number, "current": 4, "ranks_only": only, "shops": shops}, at, seq)


def settle(seq, shop="https://alpha.example"):
    return {"seq": seq, "round": 4, "kind": "settle", "data": {"shop": shop}}


class RankingTests(unittest.TestCase):
    def test_keeps_repeatable_single_shop_change(self):
        first = board(10, 100, 2, 1)
        second = board(55, 101, 1, 2)
        last = replace(second, at=100)
        evidence = isolated_change(first, second, last, [settle(101)])
        self.assertEqual(evidence["actor"], "@a")
        self.assertEqual(evidence["event_counts"], {"settle": 1})
        self.assertEqual((evidence["rank_before"], evidence["rank_after"]), (2, 1))

    def test_excludes_activity_from_multiple_shops_and_missing_ledger(self):
        first = board(10, 100, 2, 1)
        second = board(55, 102, 1, 2)
        last = replace(second, at=100)
        self.assertIsNone(isolated_change(first, second, last, [settle(101), settle(102, "Beta")]))
        self.assertIsNone(isolated_change(first, second, last, [settle(102)]))
        self.assertIsNone(isolated_change(first, second, last, [settle(101), settle(102, "unknown")]))

    def test_excludes_board_changes_during_confirmation_or_liveness_transition(self):
        first = board(10, 100, 2, 1)
        second = board(55, 101, 1, 2)
        self.assertIsNone(isolated_change(first, second, board(100, 101, 2, 1), [settle(101)]))
        self.assertIsNone(isolated_change(first, second, replace(second, at=59), [settle(101)]))
        offline = board(55, 101, 1, 2, alive=False)
        self.assertIsNone(isolated_change(first, offline, replace(offline, at=100), [settle(101)]))

    def test_observes_entry_to_rank_separately_and_requires_official_round(self):
        first = board(10, 100, None, 1)
        second = board(55, 101, 2, 1)
        self.assertTrue(isolated_change(first, second, replace(second, at=100), [settle(101)])["newly_ranked"])
        self.assertIsNone(board(10, 100, None, 1, round_number=3))
        self.assertIsNone(board(10, 100, None, 1, only=False))

    def test_own_action_checks_before_and_after_and_reports_concurrent_trade(self):
        first, last = board(10, 100, None, 1), board(55, 102, 1, 2)
        own = {"seq": 101, "ts": 25, "round": 4, "kind": "supply", "data": {"shop": "Alpha"}}
        other = settle(102, "Beta")
        action = own_ledger_actions([own, other], {"Alpha"})[0]
        ev = own_rank_delta(action, [first, last], [own, other], "@a")
        self.assertTrue(ev["newly_ranked"])
        self.assertIsNone(ev["places_gained"])
        self.assertEqual(ev["other_visible_events"], {"settle": 1})
        self.assertEqual(ev["own_visible_events"], {"supply": 1})
        self.assertTrue(ev["ledger_complete"])
        self.assertFalse(own_rank_delta(action, [first, last], [own], "@a")["ledger_complete"])

    def test_own_log_drops_payload_and_checks_success_metadata(self):
        event = {"action": "reply", "ts": 25, "args": {"text": "customer data", "data": {"checkout_jwt": "opaque"}},
                 "observation": "sent"}
        action = logged_own_action(event, "observation")
        self.assertEqual((action.kind, action.outcome), ("checkout", "sent"))
        self.assertNotIn("opaque", repr(action))
        self.assertNotIn("customer data", repr(action))
        self.assertIsNone(logged_own_action(dict(event, action="inspect_market"), "read"))
        posted = {"action": "forum_ops", "ts": 25, "args": {"op": "post", "text": "promotion"},
                  "observation": '{"ok":true,"result":{"post":1007}}'}
        action = logged_own_action(posted, "forum")
        self.assertEqual((action.kind, action.outcome), ("forum_campaign", "confirmed"))
        campaign = dict(posted, action="local_campaign_post", observation='{"ok":true,"result":{"post":{"post":1018}}}')
        self.assertEqual(logged_own_action(campaign, "flash").outcome, "confirmed")
        self.assertIsNone(logged_own_action(dict(campaign, observation='{"ok":true,"result":{"dry_run":true}}'), "draft"))

    def test_public_audit_reconciles_old_card_and_sale_fees(self):
        state = board(10, 100, 1, 2)
        events = [
            {"kind": "join", "data": {"role": "shop", "name": "Alpha", "url": "https://old.example/"}},
            {"kind": "settle", "data": {"shop": "https://old.example", "amount": 2500, "shop_fee": 235, "buyer": "fixture"}},
            {"kind": "supply", "data": {"shop": "Alpha", "qty": 2, "total": 1700, "storage": 12, "fees": 3}},
        ]
        result = compare(state, events)
        top = result["ranked"][0]
        self.assertEqual((top["cash_proxy"], top["sell_through"], top["buyers"]), (550, .5, 1))
        self.assertEqual(result["associations"]["cash_proxy"], {"higher_rank_has_more": 1, "non_tied_pairs": 1})

    def test_sealed_sales_count_without_inventing_amounts_buyers_or_fees(self):
        state = board(10, 100, 1, 2)
        events = [
            {"kind": "settle", "data": {"shop": "Alpha", "amount": 2500, "shop_fee": 242, "buyer": "fixture"}},
            {"kind": "settle", "data": {"shop": "Alpha", "sealed": True, "order": "sealed-order"}},
            {"kind": "settle", "data": {"shop": "Beta", "amount": 2000, "shop_fee": 230, "buyer": "other"}},
        ]
        result = compare(state, events)
        top = result["ranked"][0]
        self.assertEqual((top["settled"], top["visible_unique_buyers"], top["visible_sale_amounts"]), (2, 1, 1))
        for field in ("gross", "cash_proxy", "buyers"):
            with self.subTest(field=field):
                self.assertIsNone(top[field])
                self.assertEqual(result["associations"][field]["non_tied_pairs"], 0)
        self.assertEqual(result["ranked"][1]["cash_proxy"], 1770)
