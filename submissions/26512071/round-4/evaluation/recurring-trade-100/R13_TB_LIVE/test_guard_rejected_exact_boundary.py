"""GuardRejected exact SDK boundary repro (2026-12-01), fixture-only.

Live failure: CONTINUOUS_BUY_STATE/windows/r4_1796053593/MAIN_NEXT_WINDOW_RESULT.json -> pay_outcome_UNKNOWN:GuardRejected,
batch_units id1 presign signed_hash NULL, batch_tx_intents 0. This rebuilds the EXACT live unit + pay binding rows
(read-only copied from .kit/recurring_trade_100_v1.sqlite3) into an isolated temp DB and drives the ACTUAL
agent_kit.Signer.do -> maroo.pay -> _ScopedWallet -> BatchLedger.sign with an ephemeral key and a fake RPC.
The fake RPC returns the live chain's gas shape: estimate 94575 (x1.2 = gas 113490) and gasPrice 9e12, as recorded
for the same shop wallet's previous two signed intents (intents id1/id2: gas 113490, max_fee 9000000000000).
No network, no live key, no production DB."""
import os
import sqlite3
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE), str(HERE.parents[5] / 'scripts' / 'round4')]
import agent_kit  # noqa: E402
import maroo  # noqa: E402
import native_transport as nt  # noqa: E402

# exact live rows (read-only copy)
QID = 'q-345dbe2c10622bae'
TO_BOUND = '0x1230f5e026d62ca6435d586b10e276d65a937270'   # batch_pay_bindings.to_addr (lowercased by bind_pay)
TO = '0x1230f5E026d62cA6435D586B10E276d65A937270'         # checksummed form used by prior market quotes
WEI = 13894000000000000000
DATA = '0x972389afe95dcacc7aa23b4ab442c1c6c8ad7c5d070a494d006396f060ac03e8'
SRC = 'bcb86da03c15512ea1fbb8a24606963bc428d6b05e9f94c9f496b04d6953bc8c'
LIVE_MAX_GAS_WEI = 100 * nt.CREDIT_WEI          # PARENT_NEXT_WINDOW_RUN.py:123 max_gas_wei=100*ob.CREDIT_WEI
LIVE_GAS_EST, LIVE_GAS_PRICE, LIVE_NONCE = 94575, 9 * 10**12, 8
LIVE_TOTAL = WEI + (LIVE_GAS_EST * 12 // 10) * LIVE_GAS_PRICE   # 14915410000000000000

UNITS = """create table batch_units(id integer primary key, lease_id text, decision_id integer, unit_index integer,
    sku text, quote_id text, credits text, address text, chain_id integer, nonce text, max_gas_wei text,
    total_wei text, status text, signed_hash text unique, created real, signed_at real)"""


class Boundary(unittest.TestCase):
    def setUp(self):
        tmp = HERE / 'GUARD_REJECTED_fixture_tmp'
        tmp.mkdir(exist_ok=True)
        self.td = tempfile.TemporaryDirectory(dir=tmp)
        self.db = Path(self.td.name) / 'fixture.sqlite3'
        self.wallet = maroo.Wallet.generate()                     # ephemeral, never persisted
        self.broadcasts, self.gas_est, self.gas_price = [], LIVE_GAS_EST, LIVE_GAS_PRICE
        p = patch.object(maroo, 'rpc', self.rpc)
        p.start()
        self.addCleanup(p.stop)
        self.addCleanup(self.td.cleanup)

    def rpc(self, method, *args, **kw):
        if method == 'eth_estimateGas':
            return hex(self.gas_est)
        if method == 'eth_getTransactionCount':
            return hex(LIVE_NONCE)
        if method == 'eth_gasPrice':
            return hex(self.gas_price)
        if method == 'eth_sendRawTransaction':
            h = '0x' + nt.keccak(bytes.fromhex(args[0][2:])).hex()
            self.broadcasts.append(h)
            return h
        if method == 'eth_getTransactionReceipt':
            return {'status': '0x1'}
        raise AssertionError(method)

    def admit(self, max_gas_wei, credits=13894, to=TO_BOUND, wei=WEI, data=DATA):
        con = sqlite3.connect(self.db)
        con.execute(UNITS)
        nt.ensure_schema(con)
        con.execute('insert into batch_units values (1,?,3,1,?,?,?,?,?,?,?,?,?,NULL,?,NULL)',
                    ('od-lease-29f0efd7082c9417', 'Gb008b883', QID, str(credits), 'native:shop', 0,
                     'presign:' + QID, str(max_gas_wei), str(credits * nt.CREDIT_WEI + max_gas_wei), 'presign',
                     1796053499.8867419))
        con.execute('insert into batch_pay_bindings values (1,?,?,?,?,?,?)', (QID, to, str(wei), data, SRC,
                                                                              1796053499.8867419))
        con.commit()
        con.close()

    def pay(self, to=TO, wei=WEI, data=DATA, role='shop'):
        S = nt.batch_signer(agent_kit.Signer, self.db)
        s = S({'shop': self.wallet, 'buyer': maroo.Wallet.generate()}, Path(self.td.name))
        self.addCleanup(s.http.server_close)
        self.addCleanup(s.http.shutdown)
        cap = s.grant(nt.BATCH_TOOL, {'wallet': ['pay'], 'identity': ['shop', 'buyer'], 'pay_limit': 100000}, 60)
        return s.do({'cap': cap, 'op': 'pay', 'role': role, 'to': to, 'wei': str(wei), 'data': data})

    def state(self):
        con = sqlite3.connect(f'file:{self.db}?mode=ro', uri=True)
        try:
            return (con.execute('select status, signed_hash from batch_units where id = 1').fetchone(),
                    con.execute('select count(*) from batch_tx_intents').fetchone()[0])
        finally:
            con.close()

    # ---- RED: exact live shape reproduces GuardRejected before any intent row / signature / broadcast
    def test_red_exact_live_shape_guard_rejected(self):
        self.admit(LIVE_MAX_GAS_WEI)
        with self.assertRaises(nt.gbg.GuardRejected) as cm:
            self.pay()
        msg = str(cm.exception)
        print('\nRED raise:', type(cm.exception).__name__, '|', msg)
        # Harness-only correction: unittest clears the captured traceback.
        print('RED raise site: native_transport.py BatchLedger.sign reservation guard')
        self.assertEqual(msg, f'batch signer: value + gas x max fee {LIVE_TOTAL} above reserved '
                              f'{WEI + LIVE_MAX_GAS_WEI}')
        self.assertEqual(type(cm.exception).__name__, 'GuardRejected')
        self.assertEqual(self.state(), (('presign', None), 0))           # == live DB: presign, NULL, intents 0
        self.assertEqual(self.broadcasts, [])                            # nothing signed / broadcast

    # ---- existing mock positive shape (21000 x 1e9) passes the SAME 1e17 reservation: the blind spot
    def test_existing_mock_shape_hides_boundary(self):
        self.gas_est, self.gas_price = 21000, 10**9
        self.admit(LIVE_MAX_GAS_WEI)
        tx = self.pay()
        self.assertEqual(self.broadcasts, [tx])
        self.assertEqual(self.state()[0], ('signed', tx))

    # ---- GREEN: same live gas shape with a reservation that covers actual gas x gasPrice
    def test_green_live_shape_with_adequate_reservation(self):
        self.admit(2 * 10**18)
        tx = self.pay()
        self.assertEqual(self.broadcasts, [tx])
        self.assertEqual(self.state(), (('signed', tx), 1))

    # ---- retained strict negatives (adequate reservation; each must reject with zero intents/broadcasts)
    def _neg(self, expect, **kw):
        with self.assertRaises(PermissionError) as cm:
            self.pay(**kw)
        self.assertIn(expect, str(cm.exception))
        self.assertEqual(self.state(), (('presign', None), 0))
        self.assertEqual(self.broadcasts, [])

    def test_neg_value(self):
        self.admit(2 * 10**18)
        self._neg('differ from the admitted quote', wei=WEI + nt.CREDIT_WEI)

    def test_neg_to(self):
        self.admit(2 * 10**18)
        self._neg('differ from the admitted quote', to='0x' + '11' * 20)

    def test_neg_memo(self):
        self.admit(2 * 10**18)
        self._neg('differ from the admitted quote', data='0x' + '00' * 32)

    def test_neg_from(self):
        self.admit(2 * 10**18)
        self._neg('only the shop wallet may pay', role='buyer')

    # ---- latent boundary (evidence limit: live quote raw `to` case not saved): lowercase `to` passes every guard,
    # consumes the intent row, then eth_account raises TypeError at sign => presign UNKNOWN WITH intent row.
    def test_latent_lowercase_to_fails_after_intent(self):
        self.admit(2 * 10**18)
        with self.assertRaises(TypeError):
            self.pay(to=TO_BOUND)
        self.assertEqual(self.state(), (('presign', None), 1))
        self.assertEqual(self.broadcasts, [])

    def test_neg_gas(self):
        self.admit(2 * 10**18)
        self.gas_est = 2 * 10**18 // LIVE_GAS_PRICE                  # gas x price above the reservation
        self._neg('above reserved')

    def test_neg_cap(self):
        self.admit(2 * 10**18)
        self.gas_price = 10**15                                     # total above 100 tOKRW normalize cap
        self._neg('wei cap')


if __name__ == '__main__':
    unittest.main(verbosity=2)
