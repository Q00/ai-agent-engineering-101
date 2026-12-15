"""Offline kimchi authority regressions. Ephemeral keys and fake RPC only."""
from contextlib import closing
from pathlib import Path
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT/'evaluation/gas-guard-opus')]
import test_slice3_integration as fixtures
from test_slice3_integration import CAP, PADDED, PRICE, TO

class KimchiAuthorityTests(unittest.TestCase):
    setUp = fixtures.IntegrationTests.setUp
    tearDown = fixtures.IntegrationTests.tearDown
    kit_for = fixtures.IntegrationTests.kit_for
    # Reuse real official kit HTTP/payment fixtures without inheriting old tests.
    def test_new_payment_has_separate_consumed_authority(self):
        old, _ = self.kit_for()
        old.pay(TO, 1, '', role='shop')
        original = self.signer.ledger.path.read_bytes()
        new, _ = self.kit_for('safe_supply_kimchi')
        new.pay(TO, CAP - PADDED * PRICE, '0xbeef', role='shop')
        self.assertEqual(self.signer.ledger.path.read_bytes(), original)
        import sqlite3
        newpath = self.root/'.kit/kimchi_one_unit_20261125.sqlite3'
        with closing(sqlite3.connect(newpath)) as con:
            self.assertEqual(con.execute('select mandate,role,tool,cap_wei from authority').fetchone(),
                             ('kimchi-one-unit-20261125-v1','shop','safe_supply_kimchi',str(CAP)))
            self.assertEqual(con.execute('select count(*) from intents').fetchone()[0], 1)
        with self.assertRaises(PermissionError):
            new.pay(TO, 1, '', role='shop')

if __name__ == '__main__':
    unittest.main()
