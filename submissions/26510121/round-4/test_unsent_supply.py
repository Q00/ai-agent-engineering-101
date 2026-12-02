"""12/3 03:42: a wallet RuntimeError left a supply quote pending without a transaction hash and every restock window
stopped for 4h45m. The chain proves an unsent transfer (the wallet nonce did not move since the last confirmed
supply transfer); only then is the hold released."""
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

import promotion_watch as pw
from shop.store import Store

LAST = "0x" + "dc" * 32


def chain(nonce_of_last, latest, queued):
    def rpc(method, *params):
        return {"eth_getTransactionByHash": {"from": "0xabc", "nonce": hex(nonce_of_last)},
                "eth_getTransactionCount": hex(latest if params[-1] == "latest" else queued)}[method]
    return rpc


class UnsentSupplyTests(unittest.TestCase):
    def setUp(self):
        folder = TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.store = Store(Path(folder.name) / "state.sqlite3")
        self.store.initialize()
        # the last confirmed supply transfer
        self.store.open_operation("supply:done", "4", "supply", "seochanit", "done", 900, 100)
        self.store.pending("supply:done", 101)
        self.store.complete("supply:done", f"supply-tx:{LAST}", -3000, 110)
        # the one whose wallet call failed
        self.op = "supply:stuck"
        self.store.open_operation(self.op, "4", "supply", "seochanit", "stuck", 1000, 200)
        self.store.observe("4", "supply_quote", self.op, 200, 200, {"status": 402, "observed_at": 200,
                                                                    "body": {"expires_in": 120}})
        self.store.pending(self.op, 201)
        self.store.observe("4", "supply_wallet_error", self.op, 202, 202, {"type": "RuntimeError"})

    def test_released_when_the_wallet_sent_nothing(self):
        with patch.object(pw, "_rpc", side_effect=chain(169, 170, 170)):
            self.assertTrue(pw.release_unsent_supply(self.store, self.op, 2000))
        self.assertEqual(self.store.operation_status(self.op), "released")

    def test_kept_when_the_wallet_moved_or_has_a_queued_transfer(self):
        for latest, queued in ((171, 171), (170, 171)):
            with patch.object(pw, "_rpc", side_effect=chain(169, latest, queued)):
                self.assertFalse(pw.release_unsent_supply(self.store, self.op, 2000))
        self.assertEqual(self.store.operation_status(self.op), "pending")

    def test_kept_while_the_quote_could_still_be_paid_or_without_a_wallet_error(self):
        with patch.object(pw, "_rpc", side_effect=chain(169, 170, 170)):
            self.assertFalse(pw.release_unsent_supply(self.store, self.op, 400))      # quote + 5 min not passed
        self.assertEqual(self.store.operation_status(self.op), "pending")

    def test_kept_when_the_chain_cannot_answer(self):
        with patch.object(pw, "_rpc", side_effect=OSError("down")):
            self.assertFalse(pw.release_unsent_supply(self.store, self.op, 2000))
        self.assertEqual(self.store.operation_status(self.op), "pending")


if __name__ == "__main__":
    unittest.main()
