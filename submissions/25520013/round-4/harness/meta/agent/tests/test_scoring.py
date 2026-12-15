#!/usr/bin/env python3
"""The decision record and its scoring (scoring.py). Pure tests: no shop, no model, no network.

  /usr/bin/python3 -m unittest -v tests.test_scoring        (from the agent folder)
"""

import json
import os
from pathlib import Path
import shutil
import sys
import tempfile
import time
import unittest

A = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, A)
import scoring as S  # noqa: E402


class ConcurrentDeploys(unittest.TestCase):
    def test_watch_stack_preserves_the_earlier_evaluation_end(self):
        prior = {"version": "v1.63", "ts": 1000, "status": "watch", "eval_h": 6}
        self.assertEqual(S.stacked_eval_hours([prior], 1900, 2), 5.75)
        self.assertEqual(S.stacked_eval_hours([prior], 1900, 6), 6)

    def test_tool_judgment_can_use_later_version_with_disjoint_tools(self):
        first = {"version": "v1.63", "ts": 1000, "status": "watch",
                 "scope": {"tools": ["policy"], "skus": []}}
        later = {"version": "v1.62", "ts": 1700, "status": "watch",
                 "scope": {"tools": ["card_writer"], "skus": ["rice"]}}
        sample = {"ts": 10000, "active_version": "v1.62", "window_from": 2000, "book_ts": 9999}
        deps = [first, later]
        S.record_concurrent_deploys(deps)
        self.assertEqual(first["concurrent_deploys"][0]["version"], "v1.62")
        self.assertEqual(later["concurrent_deploys"][0]["version"], "v1.63")
        self.assertIsNone(S.deploy_measurement_problem(
            first, sample, {"metric": "tool_fail_rate_pct", "tool": "policy"}, deps
        ))
        self.assertIn("cannot be separated", S.deploy_measurement_problem(
            first, sample, {"metric": "sales_3h"}, deps
        ))

NOW = 1796195639
M = {
    "watchdog": {"last": {"ts": NOW - 200, "rank": 6, "cash": 106577, "stock_cost": 607176}},
    "customers": {"asks_window": 104, "signed_window": 87},
    "tools": {"restock": {"calls": 42, "fails": 3}, "memo": {"calls": 0, "fails": 0}},
}
SC = {"window": {"share": 0.1775, "our_sales": 63, "our_revenue_unsealed": 490330, "our_buys": {"total": 488620},
                 "sku": [{"sku": "G1", "ours": 21}, {"sku": "G2", "ours": 0}]}}
MX = S.metrics(M, SC)


def answer(**k):
    p = {
        "action": "none",
        "alternatives": [{"option": "v1.42b 배포", "why_not": "점유율 변화가 z -0.52로 잡음이다"}, {"option": "롤백", "why_not": "되돌릴 배포가 없다"}],
        "expected": {"metric": "share_3h_pct", "tool": None, "sku": None, "from": 17.75, "to": 17.0, "within_hours": 6, "text": "점유율이 17% 안팎에 머문다"},
        "check": {"metric": "share_3h_pct", "tool": None, "sku": None, "op": ">=", "value": 15.0, "after_hours": 6, "text": "6시간 뒤 점유율 15% 이상"},
        "confidence": 0.7,
    }
    p.update(k)
    return p


def decision(ts, **k):
    rec, _ = S.record(answer(**{x: k.pop(x) for x in list(k) if x in ("check", "expected", "confidence", "alternatives")}), MX, ts)
    return dict({"ts": ts, "run": "r", "action": "none", "version": None, "ok": True, "decision": rec}, **k)


class Metrics(unittest.TestCase):
    def test_proposal_schema_exposes_every_scoring_metric(self):
        props = json.loads(Path(A, "schema.json").read_text())["properties"]
        for field in ("expected", "check"):
            self.assertEqual(props[field]["properties"]["metric"]["enum"], list(S.METRICS))

    def test_values_come_from_the_measurement(self):
        self.assertEqual((MX["rank"], MX["cash"], MX["cash_plus_stock"]), (6, 106577, 713753))
        self.assertEqual((MX["share_3h_pct"], MX["sales_3h"], MX["revenue_3h"], MX["buys_3h"]), (17.75, 63, 490330, 488620))
        self.assertEqual(MX["signed_rate_pct"], 83.7)
        self.assertEqual(S.value(MX, "tool_fail_rate_pct", tool="restock"), 7.14)
        self.assertIsNone(S.value(MX, "tool_fail_rate_pct", tool="memo"))  # no calls: no rate
        self.assertEqual((S.value(MX, "sku_sales_3h", sku="G1"), S.value(MX, "sku_sales_3h", sku="G2")), (21, 0))
        self.assertIsNone(S.value(MX, "sku_sales_3h", sku="G9"))  # not in the list: unknown, not 0
        self.assertIsNone(S.value(MX, "profit"))

    def test_missing_numbers_are_none(self):
        mx = S.metrics({}, {"error": "x"})
        self.assertTrue(all(mx[k] is None for k in ("rank", "cash", "cash_plus_stock", "share_3h_pct", "signed_rate_pct")))


class Record(unittest.TestCase):
    def test_a_complete_record_has_no_gaps_and_gets_baseline_and_time(self):
        rec, gaps = S.record(answer(), MX, NOW)
        self.assertEqual(gaps, [])
        self.assertEqual((rec["check"]["baseline"], rec["check"]["at"], rec["confidence"]), (17.75, NOW + 6 * 3600, 0.7))
        self.assertEqual(len(rec["alternatives"]), 2)

    def test_gaps(self):
        cases = (
            (dict(alternatives=[{"option": "하나", "why_not": "이유"}]), "alternatives"),
            (dict(alternatives=[{"option": "하나", "why_not": ""}, {"option": "둘", "why_not": "이유"}]), "alternatives"),
            (dict(expected=None), "no expected effect"),
            (dict(check=None), "no check criterion"),
            (dict(check=dict(answer()["check"], metric="profit")), "not one the program can measure"),
            (dict(check=dict(answer()["check"], metric="tool_fail_rate_pct")), "names no tool"),
            (dict(check=dict(answer()["check"], metric="sku_sales_3h", sku="G9")), "cannot be measured"),
            (dict(check=dict(answer()["check"], op="about")), "check.op"),
            (dict(confidence=1.4), "confidence"),
            (dict(confidence=None), "confidence"),
        )
        for change, word in cases:
            _, gaps = S.record(answer(**change), MX, NOW)
            self.assertTrue(any(word in g for g in gaps), (change, gaps))
        self.assertTrue(S.record("nonsense", MX, NOW)[1])

    def test_a_check_earlier_than_six_hours_is_moved_and_said(self):
        rec, gaps = S.record(answer(check=dict(answer()["check"], after_hours=3)), MX, NOW)
        self.assertEqual((rec["check"]["after_hours"], rec["check"]["at"]), (6, NOW + 6 * 3600))
        self.assertTrue(len(gaps) == 1 and gaps[0].startswith("adjusted:"))


class Owner(unittest.TestCase):
    def test_only_the_three_kinds_stay(self):
        kept, moved = S.split_owner([
            {"item": "환불 r2 250 승인", "kind": "money", "basis": "돈이 나간다"},
            {"item": "kit 교체", "kind": "irreversible", "basis": "되돌릴 수 없다"},
            {"item": "v1.44는 새 host가 필요", "kind": "blocked", "basis": "new_host 한도"},
            {"item": "초안 테스트 고치기", "kind": "draft", "basis": "x"},
            {"item": "송금 대조", "kind": "money", "basis": ""},
            "옛 형식의 문장",
            {"kind": "money"},
        ])
        self.assertEqual([x["kind"] for x in kept], ["money", "irreversible", "blocked"])
        self.assertEqual(moved, ["초안 테스트 고치기", "송금 대조", "옛 형식의 문장"])
        tasks = S.own_tasks([{"task": "대조함", "when": "done", "result": "일치"}, {"task": "다음에", "when": "later", "result": ""}, "x"], moved)
        self.assertEqual([(t["when"], bool(t.get("moved_by_code"))) for t in tasks],
                         [("done", False), ("next_cycle", False), ("next_cycle", True), ("next_cycle", True), ("next_cycle", True)])

    def test_flags_need_their_id_in_the_answer(self):
        fl = ["F1: share fell", "F2: SKU G2 fell", "F12: rank fell"]
        p = {"reason": "F12 때문에 배포", "next_candidates": ["F1: 가격 규칙 확인"], "own_tasks": []}
        self.assertEqual(S.unanswered(fl, p), ["F2: SKU G2 fell"])
        self.assertEqual(S.unanswered(fl, {"next_candidates": ["F12: x"]}), fl[:2])


class Score(unittest.TestCase):
    START = NOW - S.DAY
    DEP = {"version": "v1.42b", "ts": START - 10, "restarted_at": START, "status": "kept"}
    DEC = {"ts": START - 20, "action": "deploy_queue", "version": "v1.42b"}

    def test_adjacent_intervals_keep_observations_separate_from_24h_verdict(self):
        from scorecard import adjacent_windows

        releases = [dict(version=f"v{i}", restarted_at=t, status="kept")
                    for i,t in enumerate((1000, 4600, 6400))]
        def event(seq, at, kind, shop="lee-sungsoo", **data):
            return dict(seq=seq, ts=at, kind=kind, data=dict(data, shop=shop))
        events = [event(1, 999, "settle"), event(2, 2000, "settle"),
                  event(3, 2100, "supply", qty=2, total=3000),
                  event(4, 4600, "settle"), event(5, 4800, "settle", shop="peer"),
                  event(6, 6100, "supply", qty=1, total=800),
                  event(7, 6400, "settle")]
        book = [dict(ts=at, balance=cash) for at,cash in ((999,10000),(4599,8000),(6399,8200))]
        windows = adjacent_windows(events, releases, 6410, book)
        self.assertEqual(len(windows), 1)
        x = windows[0]
        self.assertEqual((x["before"]["sales"], x["after"]["sales"]), (1,1))
        self.assertEqual((x["before"]["buy_units"], x["after"]["buy_units"]), (2,1))
        self.assertEqual((x["before"]["buy_total"], x["after"]["buy_total"]), (3000,800))
        self.assertEqual((x["before"]["cash_change"], x["after"]["cash_change"]), (-2000,200))
        new,_ = S.run([], [], [], 6410, {"adjacent_windows": windows}, releases)
        self.assertEqual(new[0]["method"], S.ADJACENT_METHOD)
        self.assertEqual(new[0]["per_hour_change"], dict(sales=1,buy_units=0,buy_total=-1400,cash_change=2400))
        self.assertEqual(S.decision_history(new)[0], {})
        self.assertEqual(S.run([], [], new, 6420, {"adjacent_windows": windows}, releases), ([], []))
        self.assertEqual(adjacent_windows(events[:-1], releases, 6410, book), [])
        public = [dict(ts=at, balance=cash) for at,cash in ((999,20500),(4500,18000),(6399,19000))]
        fallback = adjacent_windows(events, releases, 6410, book[:-1], public)[0]
        self.assertEqual((fallback["before"]["cash_source"], fallback["after"]["cash_change"]), ("public",1000))

    def test_no_change_is_counted_without_a_check_and_blocked_is_ignored(self):
        d = {"ts": self.START, "action": "none"}
        blocked = dict(self.DEC, deployed=False)
        new, waiting = S.run([d, blocked], [], [], NOW, {}, [self.DEP])
        self.assertEqual([s["verdict"] for s in new], [S.NO_CHANGE])
        self.assertEqual(waiting, [])
        self.assertEqual(S.run([d, blocked], [], new, NOW + 1, {}, [self.DEP]), ([], []))

    def test_scores_only_after_24_hours_with_both_metrics(self):
        before = {"cash_sales_24h": 1000, "share": .15, "se": .02}
        after = {"cash_sales_24h": 2000, "share": .16, "se": .02}
        mx = {"decision_windows": {str(self.START): [before, after]}}
        new, waiting = S.run([self.DEC], [], [], NOW - 1, mx, [self.DEP])
        self.assertEqual(new, [])
        self.assertEqual(waiting[0]["check"]["at"], NOW)
        row = S.score(self.DEC, NOW, mx, [self.DEP])
        self.assertEqual(row["verdict"], S.RIGHT)
        self.assertEqual(row["cash_sales_change"], 1000)
        self.assertAlmostEqual(row["share_change_se"], .028284, places=5)
        after["cash_sales_24h"] = 500
        self.assertEqual(S.score(self.DEC, NOW, mx, [self.DEP])["verdict"], S.WRONG)
        after["share"] = .25
        self.assertEqual(S.score(self.DEC, NOW, mx, [self.DEP])["verdict"], S.UNKNOWN)

    def test_overlaps_and_missing_data_have_different_outcomes(self):
        real_overlap = {"version": "v9", "ts": self.START + 1}
        after_window = {"version": "v10", "ts": NOW}
        self.assertEqual(S.score(self.DEC, NOW, {}, [self.DEP, real_overlap])["verdict"], S.OVERLAP)
        self.assertEqual(S.score(self.DEC, NOW, {}, [self.DEP, after_window])["verdict"], S.UNKNOWN)

    def test_deferred_decision_matches_its_dispatch_even_after_fifteen_minutes(self):
        dep = dict(self.DEP, meta_run="original")
        d = dict(self.DEC, ts=self.START - 3600, deferred=True, deployed=False, run="original")
        self.assertIs(S.decision_deploy(d, [dep]), dep)
        self.assertIsNone(S.decision_deploy(dict(d, run="another"), [dep]))

    def test_disjoint_overlapping_release_uses_exact_product_economics(self):
        import scorecard

        def sale(seq, ts, shop, sku, amount):
            return {"seq": seq, "ts": ts, "kind": "settle",
                    "data": {"shop": shop, "sku": sku, "unit": f"unit-{seq}", "amount": amount}}

        ev = [
            sale(1, self.START - S.DAY, "lee-sungsoo", "rice", 1000),
            sale(2, self.START, "lee-sungsoo", "rice", 2000),
            sale(3, self.START + 5, "lee-sungsoo", "bread", 10000),
            sale(4, NOW, "lee-sungsoo", "rice", 800),
        ]
        book = [{"ts": self.START, "bought": [
            {"unit": "unit-1", "cost": 300}, {"unit": "unit-2", "cost": 300},
        ]}]
        dep = dict(self.DEP, scope={"decision_skus": ["rice"]})
        peer = {"version": "v9", "ts": self.START + 1, "scope": {"decision_skus": ["bread"]}}
        mx = {"decision_windows": scorecard.decision_windows(ev, [dep, peer], NOW, ev[0]["ts"], book)}
        row = S.score(self.DEC, NOW, mx, [dep, peer])
        self.assertEqual((row["verdict"], row["decision_skus"]), (S.RIGHT, ["rice"]))
        self.assertEqual(row["margin_change"], 990)
        self.assertAlmostEqual(row["cash_per_h_change"], 990 / 24)
        self.assertEqual(S.score(self.DEC, NOW, mx, [dep, dict(peer, scope={})])["verdict"], S.OVERLAP)
        baseline = {"version": "v8", "ts": self.START - 1, "scope": {"decision_skus": ["rice"]}}
        self.assertEqual(S.score(self.DEC, NOW, mx, [dep, peer, baseline])["verdict"], S.OVERLAP)
        self.assertEqual(S.score(self.DEC, NOW, {}, [dep, peer])["verdict"], S.UNKNOWN)

    def test_no_change_records_do_not_evict_deployment_outcomes(self):
        rows = [{"method": S.DECISION_METHOD, "source": "labpc", "verdict": S.OVERLAP}]
        rows += [{"method": S.DECISION_METHOD, "source": "labpc", "verdict": S.NO_CHANGE}] * 12
        tallies, recent = S.decision_history(rows)
        self.assertEqual(tallies["labpc"], {S.OVERLAP: 1, S.NO_CHANGE: 12})
        self.assertEqual(recent, rows[:1])

    def test_public_ledger_windows_have_exact_boundaries(self):
        import scorecard

        def sale(seq, ts, shop, amount):
            return {"seq": seq, "ts": ts, "kind": "settle", "data": {"shop": shop, "amount": amount}}

        ev = [
            sale(1, self.START - S.DAY, "lee-sungsoo", 1000),
            sale(2, self.START, "lee-sungsoo", 2000),
            sale(3, self.START, "peer", 3000),
            sale(4, NOW, "lee-sungsoo", 4000),
        ]
        result = scorecard.decision_windows(ev, [self.DEP], NOW, ev[0]["ts"])
        before, after = result[str(self.START)]
        self.assertEqual((before["ours"], after["ours"], after["total"]), (1, 1, 2))
        self.assertEqual(after["share"], .5)
        self.assertAlmostEqual(after["se"], .353553, places=5)


class Peer(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="r4meta-peer-")

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def test_a_diagnosis_file_with_a_decision_block_is_scored_like_ours(self):
        t0 = NOW - 7 * 3600
        block = dict(answer(), decided_at=time.strftime("%Y-%m-%d %H:%M", time.localtime(t0)), version=None, deployed=False)
        block["check"] = dict(block["check"], baseline=16.2)
        name = time.strftime("%Y%m%d-%H%M", time.localtime(t0)) + ".diagnosis.md"
        open(f"{self.tmp}/{name}", "w").write("## 진단\n\n본문\n\n```decision\n" + json.dumps(block, ensure_ascii=False, indent=1) + "\n```\n")
        bare = time.strftime("%Y%m%d-%H%M", time.localtime(t0 - 10800)) + ".diagnosis.md"
        open(f"{self.tmp}/{bare}", "w").write("## 진단\n\n결정 칸이 없는 옛 파일\n")
        open(f"{self.tmp}/queue.md", "w").write("not a diagnosis\n")
        open(f"{self.tmp}/broken.diagnosis.md", "w").write("```decision\n{not json\n```\n")
        peers = S.peer_decisions(self.tmp)
        self.assertEqual(sorted((d["id"], bool(d.get("no_block"))) for d in peers if d["ts"]), [(bare, True), (name, False)])
        d = next(d for d in peers if d["id"] == name)
        self.assertEqual((d["source"], d["action"], d["decision"]["check"]["baseline"], d["record_gaps"]), ("orca", "none", 16.2, []))
        self.assertEqual(abs(d["ts"] - t0) < 60, True)
        new, waiting = S.run([decision(NOW - 3600)], peers, [], NOW, MX, [])
        got = {s["id"]: (s["source"], s["verdict"]) for s in new}
        self.assertEqual(got[name], ("orca", S.NO_CHANGE))
        self.assertNotIn(bare, got)
        self.assertEqual(waiting, [])
        again, _ = S.run([], peers, new, NOW + 10800, MX, [])
        self.assertEqual([s["id"] for s in again if s["id"] in (name, bare)], [])

    def test_no_folder_is_no_peer(self):
        self.assertEqual(S.peer_decisions(self.tmp + "/missing"), [])


if __name__ == "__main__":
    unittest.main(verbosity=2)
