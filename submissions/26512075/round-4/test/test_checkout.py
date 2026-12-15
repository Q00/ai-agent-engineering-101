from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from dataclasses import replace
import sqlite3
from threading import Barrier

from local_market import Terms, issue_checkout, settle, verified_quote
from market_case import MarketCase


class CheckoutTests(MarketCase):
    def test_two_buyers_one_payable_checkout(self):
        buyers = ["buyer-a", "buyer-b"]
        for buyer in buyers:
            self.identify(buyer, "customer")
        start = Barrier(2)

        def buy(buyer):
            with closing(sqlite3.connect(self.root / "market.db")) as db:
                price = verified_quote(db, {"order_id": buyer}, "unit-1")
                terms = Terms("unit-1", "apple", 1, price)
                start.wait(timeout=5)  # Both saw the unit before either could reserve it.
                return issue_checkout(db, buyer, terms, terms, now=1)

        with ThreadPoolExecutor(max_workers=2) as pool:
            results = list(pool.map(buy, buyers))
        winners = [buyer for buyer in results if buyer is not None]
        self.assertEqual(len(winners), 1)
        self.assertEqual(self.db.execute("SELECT order_id FROM checkout").fetchall(), [(winners[0],)])
        self.launch(order_id=winners[0])
        self.assertEqual(self.db.execute("SELECT count(*) FROM units").fetchone(), (0,))
        self.assertEqual(self.db.execute("SELECT order_id FROM settlements").fetchall(), [(winners[0],)])
        self.assertEqual(self.db.execute("SELECT seller_credits FROM balances").fetchone(), (99_900,))

    def test_identity_claim_then_verified_route(self):
        for order, route, price in [("a", "agent", 101_848), ("b", "customer", 99_900)]:
            with self.subTest(route=route):
                request = {"order_id": order, "claimed_from": "customer"}
                self.assertIsNone(verified_quote(self.db, request, "unit-1"))
                self.identify(order, route)
                self.assertEqual(verified_quote(self.db, request, "unit-1"), price)

    def test_identity_only_after_checkout_blocks_customer(self):
        request = {"order_id": "b", "claimed_from": "customer"}
        terms = Terms("unit-1", "apple", 1, 99_900)
        for _ in range(2):
            # This simulated customer opens its market order only after receiving checkout.
            if issue_checkout(self.db, "b", terms, terms, now=1):
                self.identify("b", "customer")
            self.assertIsNone(verified_quote(self.db, request, "unit-1"))
        self.assertEqual(self.db.execute("SELECT count(*) FROM checkout").fetchone(), (0,))

    def test_checkout_rechecks_terms_and_expiry(self):
        self.identify("b", "customer")
        agreed = Terms("unit-1", "apple", 1, 99_900)
        for change in [dict(unit="unit-2"), dict(sku="pear"), dict(quantity=2), dict(price=100_000)]:
            with self.subTest(change=change):
                self.assertIsNone(issue_checkout(self.db, "b", agreed, replace(agreed, **change), now=1))
        self.assertIsNone(issue_checkout(self.db, "b", agreed, agreed, now=100))
        self.assertEqual(self.db.execute("SELECT count(*) FROM checkout").fetchone(), (0,))
        # A separate still-valid offer must carry the exact accepted terms.
        with self.db:
            self.db.execute("INSERT INTO units VALUES ('unit-2','pear',90000,200)")
        fresh = Terms("unit-2", "pear", 1, 100_000)
        self.assertEqual(issue_checkout(self.db, "b", fresh, fresh, now=101), "b")
        self.assertEqual(self.db.execute("SELECT unit, sku, quantity, price FROM checkout").fetchall(),
                         [("unit-2", "pear", 1, 100_000)])

    def test_two_orders_cannot_share_payment_evidence(self):
        with self.db:
            self.db.execute("INSERT INTO units VALUES ('unit-2','apple',90000,100)")
        self.prepare("a")
        self.prepare("b", unit="unit-2")
        self.launch(order_id="a")
        self.launch("503_before_commit", 75, "b")  # B has paid and is awaiting settlement.
        transfers = self.db.execute("SELECT order_id, leg, hash FROM transfers").fetchall()
        hashes = {order: {leg: h for o, leg, h in transfers if o == order} for order in ("a", "b")}
        self.assertEqual(len({h for _, _, h in transfers}), 4)
        before = self.db.execute("SELECT * FROM balances").fetchone()
        for leg in ("goods", "fee"):
            with self.subTest(leg=leg), self.assertRaisesRegex(ValueError, "does not match"):
                settle(self.db, "b", {**hashes["b"], leg: hashes["a"][leg]})
        self.assertEqual(self.db.execute("SELECT * FROM balances").fetchone(), before)
        self.assertEqual(self.db.execute("SELECT unit FROM units").fetchall(), [("unit-2",)])
        self.assertEqual(self.db.execute("SELECT order_id FROM settlements").fetchall(), [("a",)])
        self.launch(order_id="b")
        self.assertEqual(self.db.execute("SELECT order_id, goods, fee FROM settlements ORDER BY order_id").fetchall(),
                         [(o, hashes[o]["goods"], hashes[o]["fee"]) for o in ("a", "b")])
        self.assertEqual(self.db.execute("SELECT count(*) FROM transfers").fetchone(), (4,))

    def check_route(self, route, expected_profit, expected_wallet, expected_customer, transfers):
        self.prepare(route=route)
        self.launch()
        wallet, customer, seller = self.db.execute("SELECT * FROM balances").fetchone()
        self.assertEqual((wallet, customer), (expected_wallet, expected_customer))
        self.assertEqual(seller - 90_000, expected_profit)
        self.assertEqual(self.db.execute("SELECT leg, amount FROM transfers ORDER BY rowid").fetchall(),
                         transfers)

    def test_customer_checkout_uses_credits(self):
        self.check_route("customer", 9_900, 500_000, 400_100, [])

    def test_agent_checkout_uses_transfers(self):
        self.check_route("agent", 10_620, 397_344, 500_000, [("goods", 100_620), ("fee", 2_036)])
