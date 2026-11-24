"""Slice 1: exact transaction validation and the integer total cap (synthetic data only)."""
from pathlib import Path
import sys
import unittest

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT.parents[2]/'scripts/round4')]
import maroo

TO = '0x' + '11' * 20
CAP = 20 * 10**18


def legacy(**kw):
    tx = dict(chainId=450815, nonce=7, to=TO, value=10**18, data=b'\x01\x02', gas=25200, gasPrice=10**9)
    tx.update(kw)
    return tx


def eip1559(**kw):
    tx = dict(chainId=450815, nonce=7, to=TO, value=10**18, data=b'', gas=25200,
              maxFeePerGas=2 * 10**9, maxPriorityFeePerGas=10**9)
    tx.update(kw)
    return tx


class ValidationTests(unittest.TestCase):
    def setUp(self):
        import gas_budget_guard as g
        self.g = g

    def test_constants_match_official_denomination(self):
        g = self.g
        self.assertEqual(g.CAP_WEI, CAP)
        self.assertIs(type(g.CAP_WEI), int)
        self.assertEqual(maroo.CREDIT_WEI, 10**15)          # 1,000 credits = 1 tOKRW
        self.assertEqual(g.CAP_WEI // maroo.CREDIT_WEI, 20_000)
        self.assertEqual(g.CHAIN_ID, maroo.CHAIN_ID)
        self.assertEqual((g.ROLE, g.TOOL, g.MANDATE_ID), ('shop', 'safe_supply_one', 'sales-one-unit-20261124-v1'))

    def test_cap_boundary_below_at_above_legacy(self):
        g = self.g
        gas, price = 25200, 10**9
        at = CAP - gas * price
        self.assertEqual(g.normalize(legacy(value=at - 1)).total_wei, CAP - 1)
        self.assertEqual(g.normalize(legacy(value=at)).total_wei, CAP)
        with self.assertRaises(g.GuardRejected):
            g.normalize(legacy(value=at + 1))

    def test_cap_boundary_eip1559_uses_max_fee(self):
        g = self.g
        at = CAP - 25200 * 2 * 10**9
        self.assertEqual(g.normalize(eip1559(value=at)).total_wei, CAP)
        with self.assertRaises(g.GuardRejected):
            g.normalize(eip1559(value=at + 1))

    def test_gas_padding_counts_padded_limit(self):
        g = self.g
        est = 21000
        padded = est * 12 // 10                              # maroo.pay pads the estimate by 20 %
        t = g.normalize(legacy(value=0, gas=padded, gasPrice=3))
        self.assertEqual(t.total_wei, padded * 3)

    def test_malformed_rejected(self):
        g = self.g
        bad = [legacy(value=-1), legacy(value=True), legacy(value=1.0), legacy(value='1'),
               legacy(gas=0), legacy(gas=True), legacy(gasPrice=-1), legacy(gasPrice=1.5), legacy(nonce=-1),
               legacy(nonce=False), legacy(chainId=1), legacy(to='0x1234'), legacy(to=None), legacy(data='zz'),
               legacy(data=1), legacy(gasPrice=1, maxFeePerGas=2), legacy(type=0), legacy(accessList=[]),
               legacy(**{'from': TO}), eip1559(maxPriorityFeePerGas=3 * 10**9), eip1559(maxFeePerGas=None),
               {k: v for k, v in legacy().items() if k != 'gasPrice'}, {k: v for k, v in legacy().items() if k != 'nonce'},
               {k: v for k, v in eip1559().items() if k != 'maxPriorityFeePerGas'}, 'not-a-dict']
        for tx in bad:
            with self.subTest(tx=tx), self.assertRaises(g.GuardRejected):
                g.normalize(tx)

    def test_frozen_copy_defeats_mutation(self):
        g = self.g
        src = legacy(data=bytearray(b'\x01'))
        t = g.normalize(src)
        src['value'] = CAP * 5
        src['data'][0] = 9
        self.assertEqual(t.value, 10**18)
        self.assertEqual(t.data, b'\x01')
        a, b = t.to_sign(), t.to_sign()
        a['value'] = CAP * 5
        self.assertEqual(b['value'], 10**18)
        with self.assertRaises(Exception):
            t.value = 1

    def test_preimage_canonical_and_hex_data_equivalent(self):
        g = self.g
        a = g.normalize(legacy(data=b'\xab'))
        b = g.normalize(legacy(data='0xAB'))
        self.assertEqual(a.preimage(), b.preimage())
        self.assertEqual(len(a.preimage_sha256()), 64)
        self.assertNotIn('.', a.preimage().replace('0x', ''))   # integers only, never floats


if __name__ == '__main__':
    unittest.main()
