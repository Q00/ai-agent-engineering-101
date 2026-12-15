"""Offline supply_batch tests: no live config, client, credentials, or transfers."""
import hashlib
import json
import os
import socket
import tempfile
import unittest
from contextlib import contextmanager
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock, patch

import build_supply_batch_cost_candidate as builder


SKU = "G00000001"
NOW = 1800000000
WEI = 10**15
CAP_PATH = "app/market-control/moving_avg_costs.json"
CATALOG_RUN = "runs/20270115T080000.000000Z"
TEMP_BASE = Path(tempfile.gettempdir()) / "opencode"


def write_doc(path, data):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".fixture-tmp")
    tmp.write_text(json.dumps(data), encoding="utf-8")
    tmp.replace(path)


def cap_doc(a=100, b=80, **overrides):
    # Same document structure and numeric types as sync_moving_avg_costs().
    return {
        "updated_at": NOW - 60, "window_hours": 24, "ttl_seconds": 86400,
        "cap_multiplier": 1.10, "costs": {SKU: {"A": a, "B": b, "all": 90}},
        **overrides,
    }


def unit(grade="A", **fields):
    return {"sku": SKU, "grade": grade, "kind": "food", "expires_at": NOW + 172800, **fields}


@contextmanager
def workspace():
    original = Path.cwd()
    with tempfile.TemporaryDirectory(dir=TEMP_BASE if TEMP_BASE.is_dir() else None) as path:
        os.chdir(path)
        try:
            yield Path(path)
        finally:
            os.chdir(original)


def load_logic(raw, path=builder.SOURCE):
    ns = {"__file__": str(path)}
    exec(compile(raw, str(path), "exec"), ns)
    return ns


class SupplyBatchCostCandidateTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.original = builder.SOURCE.read_bytes()
        cls.candidate = builder.candidate_bytes()

    def setUp(self):
        for target in ("socket.socket", "socket.create_connection", "urllib.request.build_opener"):
            stub = patch(target, side_effect=AssertionError("network is forbidden"))
            stub.start()
            self.addCleanup(stub.stop)

    def exercise(self, goods, units, *, caps=cap_doc(), replace_before_pay=None,
                 source=None, kind="food", storage=7, charged=None, price=500,
                 balance=5000, raw=None, nested=False, qty=None):
        ns = load_logic(self.candidate if raw is None else raw)
        response = ns["_Response"]
        qty = len(units) if qty is None else qty
        kit = SimpleNamespace(market="mock-only", token=Mock(return_value="synthetic"),
                              pay=Mock(return_value="synthetic-confirmation"))
        quote_count = confirms = inventory_reads = 0
        replaced = False
        live_window = {"open": True, "opens_at": NOW - 5, "closes_at": NOW + 600,
                       "now": NOW, "round": 4}
        total = goods + storage
        q = {"quote": {"quote_id": "synthetic-quote"}, "goods": goods, "storage": storage,
             "total": total, "pay": {"to": "mock-only", "wei": str((total if charged is None else charged) * WEI)}}
        (q["quote"] if nested else q)["units"] = units

        def get(path, headers=None):
            nonlocal inventory_reads, replaced
            if path == "/api/restock":
                body = live_window
            elif path == "/api/catalog":
                body = [{"sku": SKU, "kind": kind, "list_price": price}]
            elif path == "/api/inventory":
                inventory_reads += 1
                if replace_before_pay is not None and inventory_reads == 3:
                    write_doc(CAP_PATH, replace_before_pay)
                    replaced = True
                body = {"balance": balance, "units": []}
            else:
                raise AssertionError(f"unexpected GET {path}")
            return response(200, json.dumps(body))

        def post(path, headers, **kwargs):
            nonlocal quote_count, confirms
            payload = kwargs["json"]
            self.assertEqual(path, "/api/supply")
            if "tx_hash" in payload:
                self.assertEqual(kit.pay.call_count, confirms + 1)
                confirms += 1
                return response(200, "{}")
            self.assertEqual(payload, {"sku": SKU, "qty": qty})
            self.assertEqual(kit.pay.call_count, 0)
            quote_count += 1
            return response(402, json.dumps(q))

        ns["_Client"] = lambda _: SimpleNamespace(get=get, post=post)
        ns["time"] = SimpleNamespace(time=lambda: NOW, monotonic=lambda: 100.0)
        doc = Mock(wraps=ns["_doc"])
        ns["_doc"] = doc
        with workspace():
            write_doc("policy.json", {"allow_restock": True, "cash_floor_credits": 30})
            write_doc("restock_owner_orders.json", {
                "updated_by": "owner",
                "orders": [] if source is None else [
                    {"sku": SKU, "qty": qty, "source": "owner", "pinned": True, "min_hours": source}
                ],
            })
            write_doc("restock_order_queue.json", {
                "updated_by": "auto-ops-predict", "catalog_run": CATALOG_RUN,
                "orders": [{"sku": SKU, "qty": qty}] if source is None else [],
            })
            write_doc("market_input/restock_demand_review.json", {
                "mode": "spec_review_only", "updated_at": NOW, "catalog_run": CATALOG_RUN,
                "recommendations": [{"sku": SKU, "qty": qty, "inquiry_buyers": 1, "stock": 0}],
            })
            write_doc("data/catalog-map/latest.json", {"run": CATALOG_RUN})
            table = Path("data/catalog-map") / CATALOG_RUN / "catalog_map.csv"
            table.parent.mkdir(parents=True)
            table.write_text(f"sku,name,kind,standard_item\n{SKU},fixture 1pk,{kind},fixture\n",
                             encoding="utf-8")
            if caps is not None:
                write_doc(CAP_PATH, caps)
            result = ns["run"]({}, kit)
            stages = [json.loads(line)["stage"] for line in Path(ns["JOURNAL"]).read_text().splitlines()]
        self.assertEqual(quote_count, 1)
        self.assertEqual(confirms, kit.pay.call_count)
        self.assertEqual(replaced, replace_before_pay is not None)
        self.assertTrue(result["ok"], result)
        row, = result["rows"]
        count = kit.pay.call_count
        self.assertEqual(stages, ["start", "pay", "confirmed"] if count else ["start"])
        self.assertEqual(row["status"], "bought" if count else "blocked")
        cap_reads = sum(call.args[0] == CAP_PATH for call in doc.call_args_list)
        return row["reason"].split(" · ")[0], count, cap_reads

    def test_first_quote_above_cap_and_exact_boundary(self):
        for label, goods, units, expected in (
            ("no nominal cost; over", 111, [unit()], ("cost_above_cap", 0, 1)),
            ("lower nominal cost cannot hide actual charge", 111, [unit(cost=100)], ("cost_above_cap", 0, 1)),
            ("nominal cost above cap", 100, [unit(cost=111)], ("cost_above_cap", 0, 1)),
            ("no nominal cost; exact 110", 110, [unit()], ("confirmed", 1, 2)),
            ("no nominal cost; normal B below 88", 87, [unit("B")], ("confirmed", 1, 2)),
            ("grade B limit, not A or all", 89, [unit("B")], ("cost_above_cap", 0, 1)),
        ):
            with self.subTest(label=label):
                self.assertEqual(self.exercise(goods, units, nested=True), expected)
        self.assertEqual(self.exercise(112, [unit()], caps=cap_doc(a=101)), ("confirmed", 1, 2))

    def test_latest_snapshot_blocks_inside_before_pay(self):
        for refreshed, reason in ((cap_doc(a=90), "cost_above_cap"),
                                  (cap_doc(updated_at=NOW - 86400), "cost_cap_unverified")):
            with self.subTest(reason=reason):
                self.assertEqual(self.exercise(105, [unit()], replace_before_pay=refreshed), (reason, 0, 2))

    def test_original_v4_negative_control_pays_both_over_cap_cases(self):
        self.assertEqual(self.exercise(111, [unit(cost=111)], raw=self.original), ("confirmed", 1, 1))
        self.assertEqual(self.exercise(105, [unit(cost=105)], raw=self.original, replace_before_pay=cap_doc(a=90)),
                         ("confirmed", 1, 1))

    def test_bad_snapshot_fails_closed(self):
        for bad in (None, {}, cap_doc(costs={}), cap_doc(costs={SKU: {"all": 100}}),
                    cap_doc(updated_at=NOW + 1), cap_doc(updated_at=NOW - 86400),
                    cap_doc(ttl_seconds=86401), cap_doc(window_hours=48),
                    cap_doc(cap_multiplier="1.10"), cap_doc(cap_multiplier=float("nan")),
                    cap_doc(a=True), cap_doc(a=0), cap_doc(a=float("inf"))):
            with self.subTest(snapshot=bad):
                self.assertEqual(self.exercise(90, [unit()], caps=bad), ("cost_cap_unverified", 0, 1))

    def test_multiple_units_require_exact_itemized_charges(self):
        a, b = unit(cost=110), unit("B", cost=88)
        for goods, units, expected in (
            (198, [a, b], ("confirmed", 1, 2)),
            (199, [unit(cost=111), b], ("cost_above_cap", 0, 1)),
            (199, [a, unit("B", cost=89)], ("cost_above_cap", 0, 1)),
            (198, [a, unit("B")], ("quote_unit_cost_unverified", 0, 0)),
            (199, [a, b], ("quote_unit_cost_unverified", 0, 0)),
            (200, [unit(), unit()], ("quote_unit_cost_unverified", 0, 0)),
        ):
            with self.subTest(goods=goods, units=units):
                self.assertEqual(self.exercise(goods, units), expected)

    def test_existing_guards_and_cost_input_integrity(self):
        for fields, kwargs, expected in (
            ({"kind": ""}, {}, ("confirmed", 1, 2)),
            ({"sku": "G00000002"}, {}, ("quote_unit_sku_mismatch", 0, 0)),
            ({"cost": True}, {}, ("quote_unit_cost_unverified", 0, 0)),
            ({"cost": float("nan")}, {}, ("quote_unit_cost_unverified", 0, 0)),
            ({}, {"charged": 100}, ("quote_cost_unverified", 0, 0)),
            ({}, {"qty": 2}, ("units_qty_mismatch", 0, 0)),
            ({}, {"price": 89}, ("goods_cost_above_list", 0, 1)),
            ({}, {"balance": 126}, ("cash_floor", 0, 1)),
            ({"grade": "C"}, {}, ("C_grade", 0, 0)),
            ({"expires_at": NOW + 12 * 3600}, {}, ("short_expiry<24h", 0, 0)),
            ({"expires_at": NOW + 12 * 3600}, {"source": 12}, ("confirmed", 1, 2)),
            ({"kind": "goods"}, {"kind": "goods", "caps": None}, ("confirmed", 1, 0)),
            ({"kind": "goods", "grade": "B"}, {"kind": "goods"}, ("goods_not_A", 0, 0)),
        ):
            with self.subTest(fields=fields, kwargs=kwargs):
                self.assertEqual(self.exercise(90, [unit(**fields)], **kwargs), expected)

    def test_builder_validates_bytes_and_refuses_overwrite(self):
        with workspace() as tmp:
            altered = tmp / "altered.py"
            altered.write_bytes(self.original + b"\n")
            with patch.object(builder, "SOURCE", altered):
                with self.assertRaisesRegex(ValueError, "byte hash mismatch"):
                    builder.prepare(tmp / "not-created")
            self.assertFalse((tmp / "not-created").exists())
            output = tmp / "candidate"
            sha = builder.prepare(output)
            self.assertEqual((output / "logic.py").read_bytes(), self.candidate)
            self.assertEqual(sha, hashlib.sha256(self.candidate).hexdigest())
            with self.assertRaises(FileExistsError):
                builder.prepare(output)
            self.assertEqual((output / "logic.py").read_bytes(), self.candidate)

    def test_original_v4_offline_regression_unmodified(self):
        legacy = builder.SOURCE.with_name("test.py")
        ns = load_logic(self.original)
        suite = load_logic(legacy.read_bytes(), legacy)
        stock = (builder.ROOT / "tools/supply_stock/logic.py").read_bytes()
        with workspace():
            write_doc("policy.json", {"allow_restock": False})
            local_stock = Path("tools/supply_stock/logic.py")
            local_stock.parent.mkdir(parents=True)
            local_stock.write_bytes(stock)
            result = suite["test"](ns["run"], None)
        self.assertEqual(result["real_payments"], 0)
        self.assertEqual(result["payment_flow"]["confirmed"], 2)


if __name__ == "__main__":
    unittest.main()
