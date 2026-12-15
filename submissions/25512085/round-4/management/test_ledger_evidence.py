"""Network-free tests with synthetic market rows and isolated management DBs."""

from datetime import datetime, timezone
from email.message import Message
from email.utils import format_datetime
import hashlib
from io import BytesIO
import json
from pathlib import Path
import sqlite3
from tempfile import TemporaryDirectory
import time
import unittest
from unittest.mock import Mock, patch
from urllib.error import HTTPError
from urllib.parse import parse_qs, urlsplit

if __package__:
    from . import ledger_evidence as ledger
else:  # unittest discovery under the isolated release directory
    import ledger_evidence as ledger


URL = "https://synthetic-own.invalid/private-shop"
OTHER = "https://synthetic-other.invalid/private-shop"
SHOP = "온종일마트"
UNIT = "synthetic-unit-only"
ORDER = "synthetic-order-only"
BUYER = "synthetic-buyer-only"
TX = "synthetic-tx-only"
CHECKOUT = "synthetic-checkout-only"
JWT = "synthetic-jwt-only"


def digest(value):
    return hashlib.sha256(str(value).encode("utf-8")).hexdigest()


class Ledger:
    def __init__(self):
        self.rows = []
        self.requests = []

    def add(self, kind, *, round_no=4, **data):
        seq = len(self.rows) + 1
        row = {
            "seq": seq, "round": round_no, "ts": 100 + seq + 0.25,
            "kind": kind, "data": data, "prev": self.rows[-1]["hash"] if self.rows else "0" * 64,
        }
        wire = json.dumps(row, sort_keys=True, ensure_ascii=False, separators=(",", ":"),
                          allow_nan=False)
        row["hash"] = digest(wire)
        self.rows.append(row)
        return seq

    def get(self, url):
        parsed = urlsplit(url)
        if (parsed.scheme, parsed.netloc, parsed.path, parsed.fragment) != (
            "https", "market.ourolabs.ai", "/api/ledger", ""
        ):
            raise AssertionError("unexpected ledger target")
        (after,) = parse_qs(parsed.query)["after"]
        if parsed.query != f"after={int(after)}":
            raise AssertionError("unexpected ledger query")
        self.requests.append(int(after))
        return self.rows[int(after):int(after) + 500]


class ManagementLedgerTests(unittest.TestCase):
    def setUp(self):
        folder = self.enter_temp_dir()
        self.path = folder / "private-test.sqlite3"
        self.db = self.open_again()
        self.data = Ledger()
        self.data.add("round", round_no=0)
        self.data.add("join", name=SHOP, role="shop", url=URL)
        self.data.add("join", name="Synthetic other shop", role="shop", url=OTHER)

    def enter_temp_dir(self):
        directory = TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        return Path(directory.name)

    def open_again(self):
        db = ledger.open_db(self.path)
        self.addCleanup(db.close)
        return db

    def refresh(self, now=500, **kwargs):
        return ledger.sync(self.db, get=self.data.get, now=now, **kwargs)

    def baseline(self):
        order = self.data.add("order", order=ORDER, buyer=BUYER, token=JWT)
        supply = self.data.add("supply", shop=SHOP, units=[UNIT], sku="same-sku", qty=1, total=2392, tx_hash=TX)
        settle = self.data.add("settle", shop=URL, unit=UNIT, order=ORDER, amount=3064, shop_fee=240,
                               buyer=BUYER, tx_hash=TX, checkout_hash=CHECKOUT, sku="same-sku")
        return order, supply, settle

    def test_own_only_idempotent_and_private(self):
        order, supply, settle = self.baseline()
        self.data.add("supply", shop="Synthetic other shop", units=["other-unit"],
                      sku="same-sku", qty=1, total=2392)
        self.data.add("settle", shop=OTHER, unit="other-unit", order="other-order",
                      sku="same-sku", amount=9999, shop_fee=0)
        self.data.add("settle", shop="https://unjoined.invalid", unit="unseen-unit",
                      sku="same-sku", amount=9999, shop_fee=0)
        self.data.add("settle", round_no=3, shop=URL, unit="older-unit", amount=100, shop_fee=0)
        self.assertEqual(self.refresh(), {"state": "current", "through_seq": 10, "as_of": 500})
        self.db.close()
        self.db = self.open_again()
        self.assertEqual(self.refresh(now=511), {"state": "current", "through_seq": 10, "as_of": 511})
        self.assertEqual(self.data.requests, [0, 9])
        result = ledger.reconcile(self.db, {digest(UNIT): 2392})
        self.assertEqual((result["count_settled"], result["count_costed"], result["known_margin_sum"]), (1, 1, 432))
        self.assertEqual(result["latest"], [{
            "settle_seq": settle, "settled_at": 100 + settle + 0.25, "order_seq": order,
            "ordered_at": 100 + order + 0.25, "supply_seq": supply, "unit_hash": digest(UNIT),
            "order_hash": digest(ORDER), "price": 3064, "fee": 240, "net": 2824, "cost": 2392,
            "margin": 432, "cost_source": "unit_evidence",
        }])
        dumped = "\n".join(self.db.iterdump()).encode("utf-8")
        raw = self.path.read_bytes()
        for secret in (BUYER, TX, CHECKOUT, JWT, SHOP, URL, OTHER, UNIT, ORDER, "same-sku"):
            self.assertNotIn(secret.encode("utf-8"), dumped)
            self.assertNotIn(secret.encode("utf-8"), raw)

    def test_cost_fee_sealed_and_refund_unknown(self):
        _, _, first = self.baseline()
        self.data.add("supply", shop=SHOP, units=["multi-a", "multi-b", "multi-c"], qty=3, total=100)
        multi = self.data.add("settle", shop=URL, unit="multi-a", price=70, shop_fee=7)
        missing_fee = self.data.add("settle", shop=URL, unit="multi-b", price=70)
        sealed = self.data.add("settle", shop=URL, order="unseen-order", unit="sealed-unit",
                               sealed="payload", price=70, shop_fee=0)
        refunded = self.data.add("settle", shop=URL, unit="late-refund", price=70, shop_fee=0)
        self.data.add("refund", unit="late-refund")
        inline_unknown = self.data.add("settle", shop=URL, unit="unknown-refund", price=70, shop_fee=0,
                                       refund_amount=None)
        self.refresh()
        given = {digest(UNIT): 2391, digest("multi-b"): 6, digest("late-refund"): 5,
                 digest("sealed-unit"): 5, digest("unknown-refund"): 5}
        r = ledger.reconcile(self.db, given)
        by_seq = {row["settle_seq"]: row for row in r["latest"]}
        self.assertEqual((r["count_settled"], r["count_costed"], r["count_margined"]), (6, 3, 0))
        self.assertIsNone(r["known_margin_sum"])
        self.assertIsNone(by_seq[first]["cost"])
        self.assertIsNone(by_seq[multi]["cost"])
        self.assertEqual(by_seq[multi]["net"], 63)
        self.assertIsNone(by_seq[missing_fee]["net"])
        for key in ("unit_hash", "order_seq", "supply_seq", "price", "fee", "cost", "margin"):
            self.assertIsNone(by_seq[sealed][key])
        for seq in (refunded, inline_unknown):
            self.assertIsNone(by_seq[seq]["margin"])
        self.assertEqual(ledger.reconcile(self.db, {})["known_margin_sum"], 432)
        self.assertIsNone(ledger.reconcile(self.db, {digest(UNIT): None})["known_margin_sum"])
        multi_exact = ledger.reconcile(self.db, {digest("multi-a"): 11})
        self.assertEqual(multi_exact["count_margined"], 2)
        self.assertEqual(multi_exact["known_margin_sum"], 484)

    def test_historical_shop_join_ignores_buyers_but_conflicting_shop_blocks_sealed(self):
        historical_url = "https://synthetic-historical.invalid/shop"
        self.data.add("join", round_no=3, name=SHOP, role="shop", url=historical_url)
        self.data.add("join", round_no=3, name="Synthetic buyer", role="buyer", url=historical_url)
        self.data.add("join", name="Synthetic buyer", role="buyer", url=historical_url)
        self.data.add("join", round_no=3, name="Unspecified role", url=historical_url)
        self.data.add("join", round_no=5, name="Future shop", role="shop", url=historical_url)
        self.data.add("supply", round_no=3, shop=SHOP, unit=UNIT, qty=1, total=1)
        self.data.add("settle", round_no=3, shop=historical_url, sealed="older")
        self.data.add("settle", unit=UNIT, amount=2, shop_fee=0)
        sealed = self.data.add("settle", shop=historical_url, sealed="synthetic")
        self.assertEqual(self.refresh()["state"], "current")
        view = ledger.reconcile(self.db, {})
        self.assertEqual(view["count_settled"], 1)
        row = view["latest"][0]
        self.assertEqual(row["settle_seq"], sealed)
        self.assertTrue(all(row[key] is None for key in ("unit_hash", "supply_seq", "price", "fee", "margin")))
        self.data.add("join", name="Different shop", role="shop", url=historical_url)
        self.assertEqual(self.refresh(now=501)["state"], "current")
        self.assertEqual(ledger.reconcile(self.db, {})["count_settled"], 0)

    def test_conflicting_attribution_fails_closed_and_unit_lookup_is_unbounded_by_latest(self):
        _, _, first = self.baseline()
        for i in range(26):
            self.data.add("settle", shop=URL, unit=f"new-unit-{i}", price=3, shop_fee=0)
        self.data.add("settle", shop=OTHER, unit=UNIT, price=1, shop_fee=0)
        self.refresh()
        view = ledger.reconcile(self.db, {})
        self.assertEqual(view["count_settled"], 27)
        self.assertEqual(len(view["latest"]), 25)
        self.assertNotIn(first, {row["settle_seq"] for row in view["latest"]})
        self.assertEqual(ledger.settled_units(self.db, [digest(UNIT), "not-a-digest"]), {digest(UNIT)})
        self.data.add("join", name="Conflicting owner", role="shop", url=URL)
        self.refresh(now=501)
        self.assertEqual(ledger.reconcile(self.db, {})["count_settled"], 0)
        self.assertEqual(ledger.settled_units(self.db, [digest(UNIT)]), set())

    def test_supply_join_by_unit_without_inference_and_duplicate_unit_no_margin(self):
        self.data.add("supply", shop=SHOP, unit=UNIT, qty=1, total=10, sku="same-sku")
        self.data.add("supply", shop="Other", unit="other", qty=1, total=2, sku="same-sku")
        self.data.add("settle", unit=UNIT, amount=20, shop_fee=3)
        self.data.add("settle", shop=URL, unit="other", amount=20, shop_fee=3)
        self.data.add("settle", sku="same-sku", unit="unknown", amount=20, shop_fee=3)
        self.refresh()
        self.assertEqual(ledger.reconcile(self.db, {})["known_margin_sum"], 7)
        self.data.add("settle", shop=URL, unit=UNIT, order="checkout-two", amount=20, shop_fee=3)
        self.refresh(now=501)
        self.assertIsNone(ledger.reconcile(self.db, {})["known_margin_sum"])
        self.assertEqual(ledger.settled_units(self.db, [digest(UNIT)]), {digest(UNIT)})

    def test_corrupt_new_row_rolls_back_entire_page_and_overlap_is_rehashed(self):
        self.baseline()
        self.refresh()
        end = len(self.data.rows)
        seq = self.data.add("settle", shop=URL, unit="valid-row-before-corrupt", price=7, shop_fee=1)
        self.data.add("settle", shop=URL, unit="corrupt", price=8, shop_fee=1)
        bad = self.data.rows[-1]["data"]
        bad["price"] = 9
        expected = {"state": "error", "through_seq": end, "as_of": 500}
        self.assertEqual(self.refresh(now=510), expected)
        self.assertEqual(ledger.reconcile(self.db, {})["count_settled"], 1)
        self.assertNotIn(digest("valid-row-before-corrupt"),
                         ledger.settled_units(self.db, [digest("valid-row-before-corrupt")]))
        overlap = self.data.rows[end - 1]["data"]
        bad["price"] = 8
        overlap["amount"] = 0  # Keep the original hash claim; recomputation must still fail.
        self.assertEqual(self.refresh(now=511), expected)
        overlap["amount"] = 3064
        self.assertEqual(self.refresh(now=512)["through_seq"], seq + 1)
        self.assertEqual(ledger.reconcile(self.db, {})["count_settled"], 3)

    def test_catch_up_limit_and_retry_after_persist_across_reopen(self):
        for _ in range(510):
            self.data.add("grant")
        self.assertEqual(self.refresh(max_pages=1), {"state": "catching_up", "through_seq": 500, "as_of": None})
        self.assertEqual(self.refresh(now=501), {"state": "current", "through_seq": 513, "as_of": 501})
        self.assertEqual(self.data.requests, [0, 499])
        for status, header, stamp in ((429, "17", 510), (503, format_datetime(
                datetime.fromtimestamp(617, timezone.utc), usegmt=True), 600)):
            headers = Message()
            headers["Retry-After"] = header
            with patch.object(ledger, "_get", side_effect=HTTPError(ledger._BASE, status, "", headers, None)):
                self.assertEqual(ledger.sync(self.db, now=stamp),
                                 {"state": "backoff", "through_seq": 513, "as_of": 501, "retry_after": 17})
            self.db.close()
            self.db = self.open_again()
            with patch.object(ledger, "_get") as network:
                self.assertEqual(ledger.sync(self.db, now=stamp + 5)["retry_after"], 12)
                network.assert_not_called()
        with patch.object(ledger, "_get", side_effect=TimeoutError("synthetic-private-error")):
            self.assertEqual(ledger.sync(self.db, now=617),
                             {"state": "error", "through_seq": 513, "as_of": 501})
        with patch.object(ledger, "_get") as network:
            self.assertEqual(ledger.sync(self.db, now=617)["state"], "backoff")
            network.assert_not_called()
        self.assertEqual(self.refresh(now=618)["as_of"], 618)

    def test_retention_cap_rolls_back_and_non_management_db_rejected(self):
        self.baseline()
        with patch.object(ledger, "_MAX_ROWS", 2):
            self.assertEqual(self.refresh(), {"state": "error", "through_seq": 0, "as_of": None})
        self.assertEqual(ledger.reconcile(self.db, {})["count_settled"], 0)
        self.assertEqual(self.refresh()["state"], "current")
        # Existing files must never be silently initialized or migrated.
        path = self.path.with_name("different.sqlite3")
        path.touch(mode=0o600)
        conn = sqlite3.connect(path)
        conn.execute("CREATE TABLE original (value TEXT)")
        conn.close()
        original = path.read_bytes()
        with self.assertRaises(ValueError):
            ledger.open_db(path)
        self.assertEqual(path.read_bytes(), original)

    def test_transport_request_policy_and_byte_cap(self):
        class Response(BytesIO):
            status = 200
            headers = {}

        opener = Mock()
        opener.open.return_value = Response(b"[]")
        with patch.object(ledger, "build_opener", return_value=opener) as build:
            url = ledger._BASE + "0"
            self.assertEqual(ledger._download(url, time.monotonic() + 1), [])
            proxy, redirect = build.call_args.args
            self.assertEqual(proxy.proxies, {})
            self.assertIsNone(redirect.redirect_request(None, None, 302, "", {}, "https://synthetic.invalid"))
            request = opener.open.call_args.args[0]
            self.assertEqual((request.full_url, request.get_method()), (url, "GET"))
            self.assertEqual(opener.open.call_args.kwargs["timeout"], ledger._TIMEOUT)
            with self.assertRaises(ValueError):
                ledger._download(url + "&extra=1", time.monotonic() + 1)
            self.assertEqual(opener.open.call_count, 1)
            opener.open.return_value = Response(b" " * 9)
            with patch.object(ledger, "_MAX_BYTES", 8), self.assertRaises(ValueError):
                ledger._download(url, time.monotonic() + 1)


if __name__ == "__main__":
    unittest.main()
