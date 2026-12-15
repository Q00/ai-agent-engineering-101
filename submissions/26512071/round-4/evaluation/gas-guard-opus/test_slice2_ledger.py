"""Slice 2: durable lifetime intent ledger, cross-process exclusivity, fail-closed failures (synthetic keys only)."""
from contextlib import closing
from pathlib import Path
import sqlite3
import subprocess
import sys
import tempfile
import time
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT.parents[2]/'scripts/round4')]
from eth_account import Account

TO = '0x' + '22' * 20
CAP = 20 * 10**18


def tx(**kw):
    t = dict(chainId=450815, nonce=3, to=TO, value=CAP - 25200 * 10**9, data=b'\xaa', gas=25200, gasPrice=10**9)
    t.update(kw)
    return t


class Recording:
    """A synthetic account: records every sign_transaction call, optionally fails, optionally inspects the DB."""
    def __init__(self, fail=None, inspect=None):
        self.real, self.calls, self.fail, self.inspect = Account.create(), [], fail, inspect
        self.address = self.real.address

    def sign_transaction(self, t):
        self.calls.append(dict(t))
        if self.inspect:
            self.inspect()
        if self.fail:
            raise self.fail
        return self.real.sign_transaction(t)


def rows(root):
    con = sqlite3.connect(Path(root)/'.kit'/'gas_budget_guard.sqlite3')
    try:
        return con.execute('select status, preimage_sha256, signed_hash from intents').fetchall()
    finally:
        con.close()


class LedgerTests(unittest.TestCase):
    def setUp(self):
        import gas_budget_guard as g
        self.g = g
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        (self.root/'.kit').mkdir()

    def tearDown(self):
        self.tmp.cleanup()

    def test_fixed_path_full_sync_and_signed_hash_persisted(self):
        g = self.g
        led = g.Ledger(self.root)
        self.assertEqual(led.path, self.root.resolve()/'.kit'/'gas_budget_guard.sqlite3')
        acct = Recording()
        signed = led.sign(acct, tx())
        self.assertEqual(len(acct.calls), 1)
        [(status, pre, sh)] = rows(self.root)
        self.assertEqual(status, 'signed')
        self.assertEqual(pre, g.normalize(tx()).preimage_sha256())
        self.assertEqual(sh, '0x' + bytes(signed.hash).hex())
        with closing(led.connect()) as con:
            self.assertEqual(con.execute('pragma synchronous').fetchone()[0], 2)
        blob = led.path.read_bytes()
        self.assertNotIn(bytes(signed.raw_transaction), blob)            # never store the raw signed transaction
        self.assertNotIn(acct.real.key, blob)

    def test_one_lifetime_intent_even_after_restart(self):
        g = self.g
        g.Ledger(self.root).sign(Recording(), tx(value=1))
        again = Recording()
        for led in (g.Ledger(self.root), g.Ledger(self.root)):
            with self.assertRaises(g.GuardRejected):
                led.sign(again, tx(value=1, nonce=4))
        self.assertEqual(again.calls, [])

    def test_preimage_durable_before_signature(self):
        g = self.g
        seen = []
        acct = Recording(inspect=lambda: seen.append(rows(self.root)))
        g.Ledger(self.root).sign(acct, tx())
        self.assertEqual(seen, [[('presign', g.normalize(tx()).preimage_sha256(), None)]])

    def test_signer_exceptions_consume_intent_and_fail_closed_on_restart(self):
        g = self.g
        for exc in (RuntimeError('hsm exploded'), TimeoutError('slow'), KeyboardInterrupt()):
            with self.subTest(exc=type(exc).__name__):
                with tempfile.TemporaryDirectory() as d:
                    led = g.Ledger(d)
                    with self.assertRaises(type(exc)):
                        led.sign(Recording(fail=exc), tx())
                    self.assertEqual([r[0] for r in rows(d)], ['presign'])
                    later = Recording()
                    with self.assertRaises(g.GuardRejected):
                        g.Ledger(d).sign(later, tx())
                    self.assertEqual(later.calls, [])

    def test_db_failure_after_signing_raises_and_returns_nothing(self):
        g = self.g
        led = g.Ledger(self.root)
        acct = Recording()
        with patch.object(g.Ledger, '_record_signed', side_effect=sqlite3.OperationalError('disk I/O error')):
            with self.assertRaises(g.GuardUnavailable):
                led.sign(acct, tx())
        self.assertEqual(len(acct.calls), 1)
        self.assertEqual([r[0] for r in rows(self.root)], ['presign'])
        with self.assertRaises(g.GuardRejected):
            g.Ledger(self.root).sign(Recording(), tx())

    def test_preintent_failure_never_signs(self):
        g = self.g
        acct = Recording()
        with patch.object(g.Ledger, '_admit', side_effect=sqlite3.OperationalError('disk full')):
            with self.assertRaises(g.GuardUnavailable):
                g.Ledger(self.root).sign(acct, tx())
        self.assertEqual(acct.calls, [])

    def test_malformed_and_overcap_consume_nothing(self):
        g = self.g
        acct = Recording()
        for bad in (tx(value=CAP), tx(gasPrice=1.0), tx(chainId=1)):
            with self.assertRaises(g.GuardRejected):
                g.Ledger(self.root).sign(acct, bad)
        self.assertEqual(acct.calls, [])
        g.Ledger(self.root).sign(acct, tx())
        self.assertEqual(len(acct.calls), 1)

    def test_expected_request_binding(self):
        g = self.g
        acct = Recording()
        for expect in ((TO, 1, b'\xaa'), ('0x' + '33' * 20, tx()['value'], b'\xaa'), (TO, tx()['value'], b'')):
            with self.assertRaises(g.GuardRejected):
                g.Ledger(self.root).sign(acct, tx(), expect=expect)
        self.assertEqual(acct.calls, [])
        g.Ledger(self.root).sign(acct, tx(), expect=(TO.upper().replace('0X', '0x'), tx()['value'], b'\xaa'))
        self.assertEqual(len(acct.calls), 1)

    def test_lock_contention_bounded_and_fail_closed(self):
        g = self.g
        led = g.Ledger(self.root, lock_timeout=0.3)
        led.connect().close()                                            # schema exists
        holder = sqlite3.connect(led.path, isolation_level=None)
        holder.execute('begin immediate')
        acct = Recording()
        t0 = time.monotonic()
        with self.assertRaises(g.GuardUnavailable):
            led.sign(acct, tx())
        self.assertLess(time.monotonic() - t0, 3)
        holder.rollback()
        holder.close()
        self.assertEqual(acct.calls, [])
        self.assertEqual(rows(self.root), [])                             # contention consumed nothing

    def test_ledger_rows_immutable(self):
        g = self.g
        led = g.Ledger(self.root)
        led.sign(Recording(), tx())
        con = sqlite3.connect(led.path)
        for sql in ('delete from intents', 'delete from authority', "update intents set status='presign'",
                    "update authority set cap_wei='1'", "insert into intents(id) values (2)"):
            with self.subTest(sql=sql), self.assertRaises(sqlite3.DatabaseError):
                con.execute(sql)
        con.close()

    def test_two_processes_at_most_one_account_call(self):
        count = self.root/'calls.txt'
        script = (
            'import sys, time; sys.path[:0] = sys.argv[1:3]\n'
            'from pathlib import Path\n'
            'import gas_budget_guard as g\n'
            'from eth_account import Account\n'
            'real = Account.create()\n'
            'class A:\n'
            '    address = real.address\n'
            '    def sign_transaction(self, t):\n'
            '        with open(sys.argv[4], "a") as f: f.write("x\\n")\n'
            '        time.sleep(0.3)\n'
            '        return real.sign_transaction(t)\n'
            'while time.time() < float(sys.argv[5]): time.sleep(0.005)\n'
            'tx = dict(chainId=450815, nonce=1, to="0x" + "22" * 20, value=1, data=b"", gas=21000, gasPrice=1)\n'
            'try:\n'
            '    g.Ledger(sys.argv[3]).sign(A(), tx); print("ok")\n'
            'except g.GuardRejected: print("rejected")\n'
            'except g.GuardUnavailable: print("unavailable")\n')
        start = str(time.time() + 1.5)
        args = [sys.executable, '-c', script, str(ROOT), str(ROOT.parents[2]/'scripts/round4'), str(self.root),
                str(count), start]
        procs = [subprocess.Popen(args, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True) for _ in range(2)]
        outs = [p.communicate(timeout=60) for p in procs]
        results = sorted(o[0].strip() for o in outs)
        self.assertEqual(results.count('ok'), 1, outs)
        self.assertEqual(count.read_text().count('x'), 1)
        self.assertEqual([r[0] for r in rows(self.root)], ['signed'])


if __name__ == '__main__':
    unittest.main()
