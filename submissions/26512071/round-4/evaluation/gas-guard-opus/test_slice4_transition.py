"""Slice 4 regression: presign -> signed may set only status, signed_hash, signed_at (synthetic presign row)."""
from pathlib import Path
import sqlite3
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT.parents[2]/'scripts/round4')]

IMMUTABLE = {'id': '2', 'mandate': "mandate || 'x'", 'address': "address || 'x'", 'chain_id': 'chain_id + 1',
             'nonce': "nonce || '1'", 'to_addr': "to_addr || 'x'", 'value': "value || '0'", 'gas': "gas || '0'",
             'fee_kind': "'eip1559'", 'max_fee': "max_fee || '0'", 'priority_fee': "priority_fee || '1'",
             'data_hex': "data_hex || 'ff'", 'total_wei': "total_wei || '0'", 'preimage': "preimage || ' '",
             'preimage_sha256': "preimage_sha256 || '0'", 'created': 'created + 1'}


class Broken:
    address = '0x' + '55' * 20

    def sign_transaction(self, t):
        raise RuntimeError('synthetic signer failure')       # leaves the consumed intent in presign


class TransitionTests(unittest.TestCase):
    def setUp(self):
        import gas_budget_guard as g
        self.g = g
        self.tmp = tempfile.TemporaryDirectory()
        led = g.Ledger(self.tmp.name)
        with self.assertRaises(RuntimeError):
            led.sign(Broken(), dict(chainId=450815, nonce=1, to='0x' + '66' * 20, value=5, data=b'\x01', gas=21000,
                                    gasPrice=2))
        self.con = sqlite3.connect(led.path, isolation_level=None)
        self.assertEqual(self.con.execute('select status from intents').fetchall(), [('presign',)])

    def tearDown(self):
        self.con.close()
        self.tmp.cleanup()

    def row(self):
        return self.con.execute('select * from intents').fetchall()

    def test_every_immutable_column_rejected_during_transition(self):
        cols = [r[1] for r in self.con.execute('pragma table_info(intents)')]
        self.assertEqual(set(cols) - {'status', 'signed_hash', 'signed_at'}, set(IMMUTABLE))
        before = self.row()
        for col, expr in IMMUTABLE.items():
            with self.subTest(col=col), self.assertRaises(sqlite3.DatabaseError):
                self.con.execute(f"update intents set status = 'signed', signed_hash = '0xab', signed_at = 1, "
                                 f"{col} = {expr}")
            self.assertEqual(self.row(), before)

    def test_legitimate_transition_still_allowed_once(self):
        self.con.execute("update intents set status = 'signed', signed_hash = '0xab', signed_at = 1")
        self.assertEqual(self.con.execute('select status, signed_hash from intents').fetchall(), [('signed', '0xab')])
        with self.assertRaises(sqlite3.DatabaseError):
            self.con.execute("update intents set signed_hash = '0xcd'")


if __name__ == '__main__':
    unittest.main()
