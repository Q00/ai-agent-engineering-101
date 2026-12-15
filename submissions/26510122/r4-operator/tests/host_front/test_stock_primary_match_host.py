import json
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "src/r4_operator_host"))
from stock_primary_match_host import refresh_stock_primary_matches


class StockPrimaryMatchHostTest(unittest.TestCase):
    def prepare(self):
        return {"status": "prepared", "scope": "f" * 64, "valid_until": 200,
                "pairs": [
                    {"id":"private-pair-1", "queries":["칫솔"], "sku":"G00000001",
                     "name":"칫솔 거치대", "category":"욕실", "kind":"goods"},
                    {"id":"private-pair-2", "queries":["칫솔"], "sku":"G00000002",
                     "name":"칫솔", "category":"욕실", "kind":"goods"},
                    {"id":"private-pair-3", "queries":["치약"], "sku":"G00000003",
                     "name":"세정 제품", "category":"욕실", "kind":"goods"},
                ]}

    def test_one_public_batch_records_exact_native_scope(self):
        source = self.prepare()
        calls, model = [], []
        def tool(args, *, timeout):
            calls.append((args, timeout))
            return source if args["op"] == "prepare" else {"status":"recorded"}

        def evaluate(evidence, questions, *, timeout):
            model.append((evidence, questions, timeout))
            return {"pair_0":"different_use", "pair_1":"primary", "pair_2":None}

        result = refresh_stock_primary_matches(tool, evaluate, deadline=25, clock=lambda:100, tick=lambda:10)
        self.assertEqual(result, {"status":"recorded", "model_calls":1, "pairs":3})
        self.assertEqual(len(model), 1)
        self.assertEqual(model[0][2], 10)
        payload = json.dumps(model[0], ensure_ascii=False)
        self.assertNotIn(source["scope"], payload)
        self.assertNotIn("private-pair", payload)
        self.assertEqual(calls[-1], ({"op":"record", "scope":source["scope"],
                                      "results":[{"id":"private-pair-1","match":"different_use"},
                                                 {"id":"private-pair-2","match":"primary"},
                                                 {"id":"private-pair-3","match":"unknown"}]}, 5))

    def test_unavailable_and_expired_scope_do_not_record(self):
        def forbidden(*args, **kwargs):
            self.fail("unexpected operation")
        result = refresh_stock_primary_matches(forbidden, forbidden, deadline=5, tick=lambda:0)
        self.assertEqual(result["model_calls"], 0)
        result = refresh_stock_primary_matches(lambda *a, **k: {"status":"idle"}, forbidden,
                                               deadline=15, tick=lambda:0)
        self.assertEqual(result["status"], "idle")
        source = self.prepare()
        calls = []
        def prepare_only(args, *, timeout):
            calls.append(args["op"])
            self.assertEqual(args["op"], "prepare")
            return source

        ticks = iter((0, 0, 25))
        result = refresh_stock_primary_matches(
            prepare_only, lambda *a, **k: {"pair_0":"primary","pair_1":"unknown","pair_2":"different_use"},
            deadline=25, tick=lambda:next(ticks), clock=lambda:100)
        self.assertEqual(result["status"], "scope_expired")
        self.assertEqual(calls, ["prepare"])

    def test_once_launcher_restores_argv_after_original_exit(self):
        from types import SimpleNamespace
        from unittest.mock import patch
        from stock_primary_match_once import run_existing_demand
        source, operator = Path("/owned/run_once.py"), Path("/owned")
        previous = sys.argv

        def original(path, *, run_name):
            self.assertEqual(run_name, "__main__")
            self.assertEqual(sys.argv, [str(source), "--operator", str(operator),
                                        "--manifest-sha256", "fixture-pin"])
            raise SystemExit(0)

        with patch("stock_primary_match_once.runpy", SimpleNamespace(run_path=original)):
            run_existing_demand(source, operator, "fixture-pin")
        self.assertIs(sys.argv, previous)
