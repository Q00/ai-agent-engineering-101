"""repair3 focused regressions, executed against the CANDIDATE modules only (no root swap, no production activation).

Harness: candidate native_transport/owner_batch source is exec'd with __file__ pinned to the ROOT path so their ROOT
sibling lookups (gas_budget_guard, quote gate) resolve exactly like production; the candidate gas_receipts is then
bound in. RPC goes through the OFFICIAL maroo.rpc -> httpx.post; only the HTTP client boundary is replaced by an
httpx.MockTransport (maroo.rpc itself is never patched). Wallet = offline ephemeral eth_account key.
"""
import hashlib
import importlib.util
import json
import os
import shutil
import sys
import tempfile
import types
import unittest
from pathlib import Path
from unittest.mock import patch

import httpx

CAND = Path(__file__).resolve().parent
ROOT = CAND.parents[1]
sys.path.insert(0, str(ROOT.parents[2].parents[2] / 'scripts/round4'))
import maroo  # noqa: E402
from eth_account import Account  # noqa: E402

_REAL_POST = httpx.post


def _load_file(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


def _load_as_root(name, cand_file, grc):
    m = types.ModuleType(name)
    m.__file__ = str(ROOT / cand_file)
    sys.modules[name] = m
    real = importlib.util.spec_from_file_location

    def redirect(n, path, *a, **kw):      # ROOT/<candidate module> -> candidate bytes (root stays untouched)
        c = CAND / Path(path).name
        return real(n, c if Path(path).parent == ROOT and c.exists() else path, *a, **kw)
    with patch('importlib.util.spec_from_file_location', redirect):
        exec(compile((CAND / cand_file).read_bytes(), str(CAND / cand_file), 'exec'), m.__dict__)
    if hasattr(m, 'grc'):
        m.grc, m.HERE = grc, CAND          # owned_code_sha hashes the candidate bytes
    return m


grc = _load_file('repair3_cand_gas_receipts', CAND / 'gas_receipts.py')
ntA = _load_as_root('repair3_cand_nt_A', 'native_transport.py', grc)      # owner's identity
ntB = _load_as_root('repair3_cand_nt_B', 'native_transport.py', grc)      # decision-transport identity
ob = _load_as_root('repair3_cand_owner_batch', 'owner_batch.py', grc)
ob.nt = ntA

EST, PRICE = 94575, 9 * 10**12            # live shape: gas 113490, max_fee 9e12 (intents id1/id2)
GAS = EST * 12 // 10


class FakeRPC:
    """HTTP-boundary JSON-RPC fake (MockTransport)."""
    def __init__(self):
        self.calls, self.sent = [], []

    def handler(self, request):
        b = json.loads(request.content)
        meth, params = b['method'], b['params']
        self.calls.append((meth, params))
        res = {'eth_estimateGas': hex(EST), 'eth_gasPrice': hex(PRICE), 'eth_getTransactionCount': '0x0',
               'eth_chainId': hex(maroo.CHAIN_ID)}.get(meth)
        if meth == 'eth_sendRawTransaction':
            self.sent.append(params[0])
            res = '0x' + hashlib.sha256(params[0].encode()).hexdigest()
        elif meth == 'eth_getTransactionReceipt':
            res = {'status': '0x1', 'transactionHash': params[0], 'blockNumber': '0x1'}
        return httpx.Response(200, json={'jsonrpc': '2.0', 'id': b['id'], 'result': res})

    def post(self, url, **kw):
        with httpx.Client(transport=httpx.MockTransport(self.handler)) as c:
            return c.post(url, **kw)


class RealSpecK:
    """Harness-only K adapter mirroring production dt.run_approved K: token/pay as production; address(role=='shop')
    is the PENDING production adapter (owned by the other child) -> wallet.address. No default address."""
    def __init__(self, wallet):
        self._w, self.paid = wallet, []

    def address(self, role):
        if role != 'shop':
            raise ValueError('role')
        return self._w.address

    def pay(self, to, wei, data, role):
        if role != 'shop':
            raise ValueError('role')
        self.paid.append((to, wei))
        return maroo.pay(self._w, to, wei, bytes.fromhex(data.removeprefix('0x')))


def _kit(nt, k):
    kit = types.SimpleNamespace(k=k)
    kit.gas_preflight = types.MethodType(nt.VerifiedNativeKit.gas_preflight, kit)
    kit.pay = types.MethodType(nt.VerifiedNativeKit.pay, kit)
    return kit


def _q(i=0, total=1):
    return dict(qid=f'q{i}', total=total, native_source_sha256='a' * 64,
                pay=dict(to=Account.create().address, wei=total * ob.CREDIT_WEI, data='0x' + 'ab' * 4))


class Repair3(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix='repair3_rcpt_', dir=CAND))
        self.rpc = FakeRPC()
        p = patch('httpx.post', self.rpc.post)
        p.start()
        self.addCleanup(p.stop)

    def tearDown(self):
        for f in self.tmp.glob('*'):
            os.chmod(f, 0o666)
        shutil.rmtree(self.tmp)

    # 3) receipts -----------------------------------------------------------------------------------------------
    def test_same_clock_duplicate_receipt_is_idempotent(self):
        a = grc.write('before_sign', 'reserved_exceeded', root=self.tmp, clock=lambda: 1000, gas=GAS)
        b = grc.write('before_sign', 'reserved_exceeded', root=self.tmp, clock=lambda: 1000, gas=GAS)
        self.assertEqual(a, b)
        self.assertTrue(grc.verify(a[0]))
        self.assertEqual(len(list(self.tmp.glob('*'))), 2)

    def test_mismatched_existing_body_or_sidecar_or_partial_fails_closed(self):
        for victim in ('sidecar', 'body', 'partial'):
            with self.subTest(victim=victim):
                p, d = grc.write('before_sign', 'reserved_exceeded', root=self.tmp, clock=lambda: 7, gas=1)
                side = p.with_suffix('.json.sha256')
                for f in (p, side):
                    os.chmod(f, 0o666)
                if victim == 'sidecar':
                    side.write_text('0' * 64)
                elif victim == 'body':
                    p.write_bytes(p.read_bytes().replace(b'"gas":1', b'"gas":2'))
                else:
                    side.unlink()
                with self.assertRaises(grc.ReceiptError):
                    grc.write('before_sign', 'reserved_exceeded', root=self.tmp, clock=lambda: 7, gas=1)
                for f in self.tmp.glob('*'):
                    os.chmod(f, 0o666)
                    f.unlink()

    # 1) cross-module exception identity ------------------------------------------------------------------------
    def test_other_module_nativekit_rejection_halts_before_admission(self):
        self.assertIsNot(ntA.GasPreflightRejected, ntB.GasPreflightRejected)
        k = types.SimpleNamespace(address=lambda role: (_ for _ in ()).throw(RuntimeError('secret-ish text')))
        with self.assertRaises(ob.Halt) as cm:
            ob._gas_preflight(_kit(ntB, k), _q(), 10**18, self.tmp, lambda: 5)
        self.assertEqual(str(cm.exception), 'gas_preflight:shop_address_unavailable')
        rs = list(self.tmp.glob('preflight_before_admission-*.json'))
        self.assertEqual(len(rs), 1)
        self.assertTrue(grc.verify(rs[0]))
        self.assertNotIn(b'secret', rs[0].read_bytes())

    def test_structured_rejection_rejects_non_allowlisted_shape(self):
        for bad in (dict(ok=False, reason='free text'), dict(ok=False, reason='rpc_unavailable', gas='x'),
                    dict(ok=False, reason='rpc_unavailable', note='leak')):
            kit = types.SimpleNamespace(gas_preflight=lambda q, m, bad=bad: bad)
            with self.assertRaises(ob.Halt) as cm:
                ob._gas_preflight(kit, _q(), 10**18, self.tmp, lambda: 5)
            self.assertEqual(str(cm.exception), 'gas_preflight:result_mismatch')

    # insufficient historical gas -------------------------------------------------------------------------------
    def test_insufficient_historical_gas_blocks_admit_sign_pay(self):
        k = RealSpecK(Account.create())
        with self.assertRaises(ob.Halt) as cm:
            ob._gas_preflight(_kit(ntB, k), _q(), GAS * PRICE - 1, self.tmp, lambda: 5)
        self.assertEqual(str(cm.exception), 'gas_preflight:gas_bound_above_max_gas_wei')
        self.assertEqual(k.paid, [])
        self.assertEqual(self.rpc.sent, [])
        self.assertEqual([c[0] for c in self.rpc.calls], ['eth_estimateGas', 'eth_gasPrice'])
        body = json.loads(next(self.tmp.glob('preflight_before_admission-*.json')).read_bytes())
        self.assertEqual((body['gas'], body['max_fee'], body['fee_bound']), (GAS, PRICE, GAS * PRICE))
        src = Path(ob.__file__.replace(str(ROOT), str(CAND))).read_text()
        run = src[src.index('def run_batch'):]
        self.assertLess(run.index('_gas_preflight(kit'), run.index('_admit('))

    # 2) real K + native positive 2-unit flow ------------------------------------------------------------------
    def test_real_k_native_positive_two_units(self):
        self.assertEqual(ntA.pay_algorithm_sha(maroo), ntA.PAY_ALGO_SHA256)   # getsource of UNPATCHED maroo.rpc
        w = Account.create()
        k = RealSpecK(w)
        kit = _kit(ntB, k)
        for i in range(2):
            q = _q(i, total=3)
            pf = ob._gas_preflight(kit, q, GAS * PRICE, self.tmp, lambda: 5)
            self.assertEqual((pf['gas'], pf['fee_bound']), (GAS, GAS * PRICE))
            n = len(self.rpc.calls)
            kit.pay(q)
            est = [c[1][0] for c in self.rpc.calls[n:] if c[0] == 'eth_estimateGas']
            self.assertEqual(est, [pf['estimate_tx']])            # signer estimates the SAME tx as preflight
            self.assertEqual(pf['estimate_tx']['from'], w.address)
        self.assertEqual(len(self.rpc.sent), 2)
        self.assertEqual(list(self.tmp.glob('*')), [])


if __name__ == '__main__':
    unittest.main()
