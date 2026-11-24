"""Ranking evidence must survive common confounders before it is recorded."""

from dataclasses import replace
import unittest

from shop.ranking import board_snapshot, isolated_change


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
