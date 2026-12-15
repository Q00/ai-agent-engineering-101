"""Local model of the seller's purchase budget. Amounts are integer credits."""
import sqlite3
import tempfile
import unittest
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from pathlib import Path
from threading import Barrier


def limits(starting_credits):
    operating = starting_credits // 3
    return operating, operating // 2


def reserve(path, amount):
    # Check and reserve in one write so concurrent orders see the updated total.
    with closing(sqlite3.connect(path)) as db, db:
        result = db.execute("""
            UPDATE budget SET reserved = reserved + ?
            WHERE ? BETWEEN 1 AND per_order
              AND ? <= operating - spent - reserved
        """, (amount, amount, amount))
        return result.rowcount == 1


class PurchaseBudgetTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.path = Path(temp.name) / "budget.db"
        with closing(sqlite3.connect(self.path)) as db, db:
            db.execute("CREATE TABLE budget (operating INTEGER, per_order INTEGER, "
                       "spent INTEGER, reserved INTEGER)")
            db.execute("INSERT INTO budget VALUES (?, ?, 0, 0)", limits(5_000_000))

    def test_per_order_boundary(self):
        self.assertEqual(limits(5_000_000), (1_666_666, 833_333))
        self.assertFalse(reserve(self.path, 833_334))
        self.assertTrue(reserve(self.path, 833_333))

    def test_round_down_at_both_steps(self):
        self.assertEqual(limits(5_000_003), (1_666_667, 833_333))
        self.assertEqual(limits(5), (1, 0))

    def test_spent_and_reserved_both_reduce_available_budget(self):
        with closing(sqlite3.connect(self.path)) as db, db:
            db.execute("UPDATE budget SET spent=800000, reserved=800000")
        self.assertFalse(reserve(self.path, 66_667))
        self.assertTrue(reserve(self.path, 66_666))
        self.assertFalse(reserve(self.path, 1))

    def test_concurrent_orders_compete_for_last_allocation(self):
        self.assertTrue(reserve(self.path, 833_333))
        start = Barrier(2)

        def order():
            start.wait(timeout=5)
            return reserve(self.path, 833_333)

        with ThreadPoolExecutor(max_workers=2) as pool:
            orders = [pool.submit(order) for _ in range(2)]
            self.assertCountEqual([o.result() for o in orders], [True, False])
        with closing(sqlite3.connect(self.path)) as db:
            self.assertEqual(db.execute("SELECT reserved FROM budget").fetchone(), (1_666_666,))
