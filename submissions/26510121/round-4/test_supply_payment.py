"""Regression tests for the official two-step wholesale payment contract."""

from hashlib import sha256
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import Mock

from shop.assortment import reconcile_window_payment
from shop.store import Conflict, Store
from shop.wholesale import run as run_wholesale
from shop.supply_payment import (
    begin_supply_transfer, pending_deliveries, reconcile_deliveries, record_supply_delivery, transfer_for_quote,
)


class SupplyPaymentTests(unittest.TestCase):
    def setUp(self):
        self.recipient = "0x" + "1" * 40
        self.digest = "0x" + sha256(b"quote-fixture").hexdigest()
        self.quote = {"quote": "quote-fixture", "expires_in": 45, "total": 50, "goods": 40, "storage": 10, "forum_fees": 0,
                      "pay": {"to": self.recipient, "wei": "500", "data": self.digest}}
        self.constraints = {"observed_at": 100, "now": 101, "p95_seconds": 5,
                            "expected_to": self.recipient, "max_wei": 500, "credit_wei": 10}

    def test_confirm_uses_the_original_string_and_hash_exactly(self):
        payment = transfer_for_quote(self.quote, **self.constraints)
        tx = "0x" + "2" * 64
        self.assertEqual(payment.wei, 500)
        self.assertEqual(payment.confirmation(tx), {"quote": "quote-fixture", "tx_hash": tx})
        with self.assertRaises(ValueError):
            payment.confirmation("unknown")

    def test_rejects_object_quote_stale_amount_or_digest(self):
        invalid = (dict(self.quote, quote=self.quote), dict(self.quote, expires_in=5),
                   dict(self.quote, pay=dict(self.quote["pay"], wei="501")),
                   dict(self.quote, pay=dict(self.quote["pay"], data=self.digest + "00")),
                   dict(self.quote, total=49), dict(self.quote, pay=dict(self.quote["pay"], wei="490")))
        for body in invalid:
            with self.subTest(body=body), self.assertRaises(ValueError):
                transfer_for_quote(body, **self.constraints)

    def test_timeout_retry_preserves_the_original_transfer_even_after_quote_expiry(self):
        with TemporaryDirectory() as folder:
            store = Store(Path(folder) / "state.db")
            store.initialize()
            tx = "0x" + "2" * 64
            pay = Mock(return_value=tx)
            first = begin_supply_transfer(store, self.quote, shop="fixture", pay=pay, **self.constraints)
            retry = begin_supply_transfer(store, self.quote, shop="fixture", pay=pay, **dict(self.constraints, now=180))
            self.assertEqual(first, retry)
            with self.assertRaises(Conflict):
                record_supply_delivery(store, operation_id=first["operation_id"], shop="fixture",
                                       tx_hash=tx, total=49, verified_at=181)
            receipt = {"operation_id": first["operation_id"], "shop": "fixture", "tx_hash": tx, "total": 50, "verified_at": 181}
            self.assertTrue(record_supply_delivery(store, **receipt))
            self.assertFalse(record_supply_delivery(store, **receipt))
            self.assertEqual(begin_supply_transfer(store, self.quote, shop="fixture", pay=pay, **dict(self.constraints, now=182))["action"], "settled")
            pay.assert_called_once_with(self.recipient, 500, self.digest)

    def test_uncertain_transfer_blocks_another_payment_from_the_wallet(self):
        with TemporaryDirectory() as folder:
            store = Store(Path(folder) / "state.db")
            store.initialize()
            pay = Mock(side_effect=TimeoutError())
            with self.assertRaises(TimeoutError):
                begin_supply_transfer(store, self.quote, shop="fixture", pay=pay, **self.constraints)
            self.assertEqual(begin_supply_transfer(store, self.quote, shop="fixture", pay=pay, **self.constraints)["action"], "reconcile")
            other = "quote-other"
            digest = "0x" + sha256(other.encode()).hexdigest()
            quote = dict(self.quote, quote=other, pay=dict(self.quote["pay"], data=digest))
            with self.assertRaises(Conflict):
                begin_supply_transfer(store, quote, shop="fixture", pay=pay, **self.constraints)
            pay.assert_called_once()

    def test_public_delivery_recovers_a_lost_confirmation_without_another_payment(self):
        with TemporaryDirectory() as folder:
            store = Store(Path(folder) / "state.db")
            store.initialize()
            tx = "0x" + "2" * 64
            pay = Mock(return_value=tx)
            attempt = begin_supply_transfer(store, self.quote, shop="fixture", pay=pay, **self.constraints)
            pending = pending_deliveries(store, "fixture")
            data = {"shop": "fixture", "tx_hash": tx, "total": 40, "storage": 10, "fees": 0}
            row = {"kind": "supply", "round": 4, "ts": 120.5, "data": data}
            wrong_total = dict(row, data=dict(data, fees=1))
            wrong_shop = dict(row, data=dict(data, shop="different"))
            old_delivery = dict(row, ts=100)
            self.assertEqual(reconcile_deliveries(store, "fixture", pending, [wrong_total, wrong_shop, old_delivery]), 0)
            self.assertEqual(reconcile_deliveries(store, "fixture", pending, [row, row]), 1)
            self.assertEqual(store.operation_status(attempt["operation_id"]), "settled")
            self.assertEqual(pending_deliveries(store, "fixture"), {})
            pay.assert_called_once()

    def test_kit_denial_and_unknown_rpc_error_have_different_wallet_states(self):
        for message, action, state in [
            ("PermissionError: no wallet capability for this call", "wallet_refused_before_send", "released"),
            ("PermissionError: 500 wei is above permission.pay_limit (1 credits)", "wallet_refused_before_send", "released"),
            ("ReadTimeout: connection stopped", "transfer_hash_unknown", "pending"),
            ("RuntimeError: maroo rpc: insufficient funds", "transfer_hash_unknown", "pending"),
        ]:
            with self.subTest(message=message), TemporaryDirectory() as folder:
                store = Store(Path(folder) / "state.db")
                store.initialize()
                pay = Mock(side_effect=PermissionError(message))
                result = begin_supply_transfer(store, self.quote, shop="fixture", pay=pay, **self.constraints)
                self.assertEqual((result["action"], store.operation_status(result["operation_id"])), (action, state))
                self.assertEqual(store.has_pending_supply("4", "fixture"), state == "pending")
                pay.assert_called_once()

    def test_receipt_timeout_reuses_hash_and_original_quote_after_expiry(self):
        tx = "0x" + "a" * 64
        with TemporaryDirectory() as folder:
            store = Store(Path(folder) / "state.db")
            store.initialize()
            pay = Mock(side_effect=PermissionError(f"TimeoutError: transfer {tx} has no receipt after 90 s"))
            first = begin_supply_transfer(store, self.quote, shop="fixture", pay=pay, **self.constraints)
            self.assertEqual(first["action"], "await_receipt")
            self.assertIn(tx, pending_deliveries(store, "fixture"))

            def confirm(envelope):
                self.assertEqual(envelope, {"status": 402, "body": self.quote, "observed_at": 100})
                retry = begin_supply_transfer(store, envelope["body"], shop="fixture", pay=pay,
                                              **dict(self.constraints, now=900))
                self.assertEqual(retry["confirmation"], {"quote": self.quote["quote"], "tx_hash": tx})
                record_supply_delivery(store, operation_id=retry["operation_id"], shop="fixture",
                                       tx_hash=tx, total=50, verified_at=901)
                return {"ok": True}

            operation = first["operation_id"]
            unavailable = Mock(return_value={"status": 503})
            for reason in ("confirmation_not_verified", "confirmation_already_requested"):
                result = reconcile_window_payment(store, operation, "fixture", {"opens_at": 300}, unavailable, 301)
                self.assertEqual(result["reason"], reason)
            unavailable.assert_called_once()
            result = reconcile_window_payment(store, operation, "fixture", {"opens_at": 900}, confirm, 900)
            self.assertEqual(result["action"], "supply_reconciled")
            pay.assert_called_once()

    def test_registered_reconcile_command_recovers_expired_legacy_quote_from_ledger(self):
        from types import SimpleNamespace
        from unittest.mock import patch

        tx = "0x" + "b" * 64
        with TemporaryDirectory() as folder:
            store = Store(Path(folder) / "state.db")
            store.initialize()
            wallet = Mock(return_value=tx)
            original = begin_supply_transfer(store, self.quote, shop="fixture", pay=wallet, **self.constraints)
            # Earlier registrations persisted the transfer hash without the quote envelope.
            with store.connection(write=True) as db:
                db.execute("DELETE FROM observation WHERE source='supply_quote'")
            event = {"kind": "supply", "round": 4, "ts": 125,
                     "data": {"shop": "fixture", "tx_hash": tx, "total": 40, "storage": 10, "fees": 0}}
            kit = SimpleNamespace(market="https://fixture.invalid", name="fixture", pay=wallet, token=lambda role: "fixture")
            post = Mock(status_code=404, is_success=False)
            post.json.return_value = {"error": "quote unavailable"}
            get = Mock(status_code=200, is_success=True)
            get.json.return_value = [event]
            with patch("shop.wholesale.prepare_store", return_value=store), patch("shop.wholesale.httpx.post", return_value=post) as confirm, patch(
                "shop.wholesale.httpx.get", return_value=get
            ) as fetch:
                result = run_wholesale({"op": "reconcile_supply"}, kit)
            self.assertEqual(result["action"], "supply_reconciled")
            self.assertEqual(store.operation_status(original["operation_id"]), "settled")
            confirm.assert_called_once()
            self.assertEqual(confirm.call_args.kwargs["json"], {"quote": self.quote["quote"], "tx_hash": tx})
            self.assertEqual([call.args[0] for call in fetch.call_args_list], ["https://fixture.invalid/api/ledger?after=-500"])
            wallet.assert_called_once()
