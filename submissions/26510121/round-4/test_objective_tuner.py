"""Objective estimator v2 and the knob tuner: models are judged on hours they never saw, an adopted objective is
what strategy changes are judged on, and the tuner steps a knob toward it and learns from its own verdicts."""
import json
import os
import random
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import dashboard_watch as dw
import objective_model as om


def synthetic_panel(hours=12, shops=30, seed=3):
    """Ranks follow cash x turnover (cash alone mis-orders the shops that hoard stock)."""
    rng = random.Random(seed)
    base = [{"name": f"s{i}", "cash": rng.randint(-300_000, 2_000_000), "units": rng.randint(5, 60),
             "sales": rng.randint(5, 120)} for i in range(shops)]
    panel = []
    for h in range(hours):
        rows = []
        for b in base:
            cash = b["cash"] + h * rng.randint(-5_000, 20_000)
            turnover = b["sales"] / (b["units"] + 1)
            rows.append({"name": b["name"], "cash": cash, "book": cash, "stock_units": b["units"],
                         "stock_cost": b["units"] * 5000, "cash_24h": 0, "settles": b["sales"] * 3,
                         "settles_24h": b["sales"], "buyers_24h": b["sales"] // 2, "turnover": turnover,
                         "_truth": om.percentiles([0])[0]})
        cols = om.columns(rows)
        truth = [c * t for c, t in zip(cols["cash"], cols["turnover"])]
        order = sorted(range(len(rows)), key=lambda i: -truth[i])
        for rank, i in enumerate(order, 1):
            rows[i]["rank"] = rank
        panel.append((h * 3600, rows))
    return panel


class EstimatorTests(unittest.TestCase):
    def test_a_better_combination_is_found_and_adopted_on_held_out_hours(self):
        result = om.select(synthetic_panel(), {"cash": 0.73, "settles": 0.22})
        self.assertIsNotNone(result)
        best = result["candidates"][result["best"]]
        self.assertGreater(best["top"], result["candidates"]["current"]["top"])
        self.assertTrue(result["adopt"])
        self.assertTrue(any("turnover" in k for k in result["weights"]))

    def test_nothing_is_adopted_without_a_clear_win(self):
        panel = synthetic_panel()
        truth_weights = {"cash*turnover": 1.0}
        result = om.select(panel, truth_weights)
        self.assertFalse(result["adopt"])                 # the weights in force are already right


class TunerTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.policy_file = Path(folder.name) / "policy.json"
        self.stack = [patch.object(dw, "POLICY_FILE", self.policy_file)]
        for p in self.stack:
            p.start()
            self.addCleanup(p.stop)

    def write_objective(self, weights):
        self.policy_file.write_text(json.dumps({"values": {}, "objective": {"weights": weights}}), encoding="utf-8")

    def test_term_weights_fold_features_and_products(self):
        self.write_objective({"cash": 0.6, "cash*turnover": 0.4})
        terms = dw.term_weights()
        self.assertAlmostEqual(terms["cash"], 0.8)
        self.assertAlmostEqual(terms["settles"], 0.1)
        self.assertAlmostEqual(terms["stock"], -0.1)
        self.assertGreater(dw.objective_delta({"cash": 1, "settles": 0, "stock": 0, "buyers": 0}), 0)

    @patch.object(dw, "PINNED_KNOBS", set())
    def test_a_step_goes_toward_the_objective_and_flips_after_a_worse_verdict(self):
        self.write_objective({"cash": 1.0})
        policy = {"values": {}, "history": []}
        step = dw.tune_knobs(policy, [], 10_000_000)
        self.assertIsNotNone(step)
        name, value = next(iter(step["param"].items()))
        self.assertEqual(name, "min_unit_profit")         # cash-only objective: raise the profit floor
        self.assertGreater(value, dw.DEFAULT_POLICY[name])
        verdict = [{"title": "[자동] " + step["title"], "verdict": "worse"}]
        dw.tune_knobs(policy, verdict, 10_000_000 + 60)
        self.assertEqual(policy["tuning"][name]["dir"], -1)
        self.assertLess(policy["tuning"][name]["score"], 0)

    def test_no_step_while_every_knob_rests(self):
        self.write_objective({"cash": 1.0})
        policy = {"values": {}, "history": [], "tuning": {k: {"at": 10_000_000} for k in dw.KNOBS}}
        self.assertIsNone(dw.tune_knobs(policy, [], 10_000_000 + 60))

    def test_a_pinned_knob_moves_only_on_an_operator_approval(self):
        self.write_objective({"cash": 1.0})                 # the objective that pushed min_unit_profit up
        policy = {"values": {"min_unit_profit": 250}, "history": []}
        step = dw.tune_knobs(policy, [], 10_000_000)
        self.assertTrue(step is None or "min_unit_profit" not in step["param"])
        strategy = {}
        for source in ("자동", "되돌림", "재판"):
            self.assertFalse(dw.apply_policy(policy, {"min_unit_profit": 800}, "t", 1, strategy, source))
        self.assertEqual(policy["values"]["min_unit_profit"], 250)
        self.assertTrue(dw.apply_policy(policy, {"min_unit_profit": 300}, "t", 1, strategy, "승인"))
        self.assertEqual(policy["values"]["min_unit_profit"], 300)



class RegimeTests(unittest.TestCase):
    """12/8: wind-down tuning (stale_after_h 6, stock_hold_min 30, bundle_bps 0) stayed after the close moved."""
    def test_each_regime_keeps_its_own_knobs_and_memory(self):
        policy = {"values": {"stale_after_h": 12, "bundle_bps": 250, "min_unit_profit": 250}, "history": [],
                  "tuning": {"stale_after_h": {"dir": 1, "score": 2}}, "regime": "normal", "regime_at": 0}
        strategy = {}
        with patch.object(dw, "current_regime", return_value="wind-down"):
            self.assertTrue(dw.switch_regime(policy, 1000, strategy))
        self.assertEqual(policy["tuning"], {})                               # the wind-down learns on its own
        policy["values"].update(stale_after_h=6, bundle_bps=0)               # what the tuner did in the wind-down
        policy["tuning"] = {"stale_after_h": {"dir": -1, "score": 3}}
        with patch.object(dw, "current_regime", return_value="normal"):
            self.assertTrue(dw.switch_regime(policy, 5000, strategy))
        self.assertEqual((policy["values"]["stale_after_h"], policy["values"]["bundle_bps"]), (12, 250))
        self.assertEqual(policy["tuning"], {"stale_after_h": {"dir": 1, "score": 2}})
        self.assertEqual(policy["regimes"]["wind-down"]["values"]["stale_after_h"], 6)
        self.assertEqual(policy["history"][-1]["source"], "체제")
        with patch.object(dw, "current_regime", return_value="normal"):
            self.assertFalse(dw.switch_regime(policy, 6000, strategy))      # no switch, no change

    def test_a_verdict_reaching_back_past_the_switch_is_left_out(self):
        policy = {"regime_at": 10_000}
        results = [{"title": "a", "changed_at": 12_000, "window_h": 1.0},      # window starts 8,400: crosses
                   {"title": "b", "changed_at": 20_000, "window_h": 2.0}]      # starts 12,800: inside
        self.assertEqual([r["title"] for r in dw.in_regime(policy, results)], ["b"])

    def test_the_regime_follows_the_wind_down_start_in_assortment(self):
        start = dw.wind_down_start()
        self.assertIsInstance(start, int)
        self.assertEqual(dw.current_regime(start - 1), "normal")
        self.assertEqual(dw.current_regime(start), "wind-down")



if __name__ == "__main__":
    unittest.main()
