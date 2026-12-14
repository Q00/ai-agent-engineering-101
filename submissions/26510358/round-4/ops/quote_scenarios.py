"""Replay the two margin refusals with an offline market and no paying wallet."""
import importlib.util
import json
import os
import subprocess
import sys
import tempfile
from pathlib import Path
from types import SimpleNamespace


def replay(tool):
    row = {"item": "egg", "sku": "egg", "held_now": 0, "target_held": 2, "ask_demand": 2,
           "price_caps": {"B": 1500, "C": 1400}}
    files = {"agent_limits.json": {"set_at": "2026-11-28 23:10", "max_pay_per_call": 25000, "max_pay_per_day": 28000},
             "owner_limits.json": {"min_balance": 3500000}, "harness_check.json": {"restock": [row]}}
    out = {}
    cases = (
        ("below_unit_floor", [("B", 1280)], "below_unit_floor", 1275, 1280, ["B"], 5),
        # 12-10 owner: lot_margin excludes sunk storage (goods + network_fee only) so accrued storage never deadlocks buys.
        ("lot_margin", [("B", 1250)], "lot_margin", 1275, 1250, ["B"], 75),
        ("mixed_unit_floor", [("B", 1200), ("C", 1182)], "below_unit_floor", 1176, 1182, ["C"], 6),
        ("mixed_lot_margin", [("B", 1250), ("C", 1150)], "lot_margin", 2451, 2400, ["B", "C"], 49),
    )
    for name, units, error, net, cost, grades, shortfall in cases:
        goods = sum(amount for _, amount in units)
        total = goods + 30
        quote = {"quote": "fixture", "goods": goods, "storage": 30, "total": total,
                 "pay": {"wei": total * 1000, "to": "0x" + "1" * 40, "data": "0x"},
                 "units": [{"sku": "egg", "grade": grade, "cost": amount} for grade, amount in units]}
        fixtures = {"/api/chain": (200, {"credit_wei": 1000, "network_fee_credits": 100, "market_fee_bps": 100}),
                    "/api/inventory": (200, {"balance": 3600000, "units": []}), "quote": (402, quote)}
        args = {"mode": "buy", "now": 1795875103, "sku": "egg", "item": "egg", "qty": len(units), "files": files, "fixtures": fixtures}
        result = tool.run(args, SimpleNamespace(testing=True))
        expected = {"expected_net": net, "goods_cost": cost, "grades": grades, "storage": 30, "network_fee": 100, "shortfall": shortfall}
        values = result.get("margin") or {}
        out[name] = result.get("ok") is False and result.get("error") == error and all(values.get(k) == v for k, v in expected.items())
    # 12-10: profitable B lot with large sunk storage (5,000) must NOT be refused by lot_margin (1275 >= 1000 + 100).
    sunk_quote = {"quote": "fixture-sunk", "goods": 1000, "storage": 5000, "total": 6000,
                  "pay": {"wei": 6000 * 1000, "to": "0x" + "1" * 40, "data": "0x"},
                  "units": [{"sku": "egg", "grade": "B", "cost": 1000}]}
    sunk_fixtures = {"/api/chain": (200, {"credit_wei": 1000, "network_fee_credits": 100, "market_fee_bps": 100}),
                     "/api/inventory": (200, {"balance": 3600000, "units": []}),
                     "quote": (402, sunk_quote),
                     "confirm": (200, {"units": [{"unit": "u-sunk", "sku": "egg", "grade": "B", "cost": 1000}]})}
    sunk_args = {"mode": "buy", "now": 1795875103, "sku": "egg", "item": "egg", "qty": 1, "files": files, "fixtures": sunk_fixtures}
    sunk_res = tool.run(sunk_args, SimpleNamespace(testing=True, pay=lambda *a, **kw: "0x" + "2" * 64))
    out["sunk_storage_allowed"] = sunk_res.get("ok") is True and sunk_res.get("error") != "lot_margin"
    return out


def check_file(logic):
    with tempfile.TemporaryDirectory() as work:
        proc = subprocess.run([sys.executable, "-IB", str(Path(__file__).resolve()), str(logic.resolve())], cwd=work,
                              env={"PATH": os.defpath}, capture_output=True, text=True, timeout=10, check=True)
        return json.loads(proc.stdout)


if __name__ == "__main__":
    sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "kit"))
    from forge_runner import guard
    guard({"write": ["tmp/test"]}, Path.cwd(), signer=None)
    spec = importlib.util.spec_from_file_location("quote_tool", sys.argv[1])
    tool = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(tool)
    print(json.dumps(replay(tool)))
