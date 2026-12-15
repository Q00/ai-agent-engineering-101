from contextlib import closing
from pathlib import Path
import sqlite3
import subprocess
import sys
import tempfile
import unittest

from local_market import Terms, issue_checkout, setup_market, verified_quote


class MarketCase(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.db = sqlite3.connect(self.root / "market.db")
        self.addCleanup(self.db.close)
        setup_market(self.db)

    def identify(self, order_id, route):
        with self.db:
            self.db.execute("INSERT INTO identity VALUES (?, ?)", (order_id, route))

    def prepare(self, order_id="order-1", route="agent", unit="unit-1"):
        self.identify(order_id, route)
        price = verified_quote(self.db, {"order_id": order_id}, unit)
        terms = Terms(unit, "apple", 1, price)
        self.assertEqual(issue_checkout(self.db, order_id, terms, terms, now=1), order_id)

    def launch(self, fault="none", expected=0, order_id="order-1"):
        worker = Path(__file__).with_name("recovery_worker.py").resolve()
        result = subprocess.run([sys.executable, "-B", worker, fault, order_id],
                                cwd=self.root, capture_output=True, text=True, timeout=10)
        self.assertEqual(result.returncode, expected, result.stderr)

    def rows(self, database, query):
        with closing(sqlite3.connect(self.root / database)) as db:
            return db.execute(query).fetchall()
