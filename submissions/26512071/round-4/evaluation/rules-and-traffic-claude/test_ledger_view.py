"""Synthetic Patch 4.1 fixtures (shapes from ROUND4.md and live public sealed rows; no own sale invented)."""
import unittest
import ledger_view as lv

H = 'a' * 64
JOIN = [{'seq': 1, 'kind': 'join', 'data': {'name': 'kimchyoungman', 'role': 'shop', 'url': 'https://old.example'}},
        {'seq': 2, 'kind': 'join', 'data': {'name': 'kimchyoungman', 'role': 'shop', 'url': 'https://new.example'}},
        {'seq': 3, 'kind': 'join', 'data': {'name': 'other', 'role': 'shop', 'url': 'https://other.example'}}]


class LedgerViewTests(unittest.TestCase):
    def test_sealed_settle_is_unknown_not_zero_or_corrupt(self):
        v = lv.view({'seq': 9, 'kind': 'settle', 'data': {'order': 'o-1', 'shop': 'https://x', 'sealed': H}})
        self.assertEqual(v['shape'], 'sealed')
        for k in ('buyer', 'sku', 'price', 'unit'):
            self.assertEqual(v[k], lv.UNKNOWN)

    def test_sealed_broken_shape(self):
        v = lv.view({'seq': 9, 'kind': 'broken', 'data': {'order': 'o-1', 'shop': 's', 'hours_after_sale': 3, 'sealed': H}})
        self.assertEqual(v['shape'], 'sealed')

    def test_own_sealed_sale_counts_under_any_joined_url_alias(self):
        entries = JOIN + [
            {'seq': 4, 'kind': 'settle', 'data': {'order': 'o-a', 'shop': 'https://old.example', 'sealed': H}},
            {'seq': 5, 'kind': 'settle', 'data': {'order': 'o-b', 'shop': 'https://new.example', 'amount': 14500,
                                                   'buyer': 'b', 'sku': 'G02f9f99c', 'unit': 'u-1'}},
            {'seq': 6, 'kind': 'settle', 'data': {'order': 'o-c', 'shop': 'https://other.example', 'sealed': H}}]
        r = lv.own_settlements(entries, 'kimchyoungman')
        self.assertEqual((r['settle_count'], r['sealed_settle_count'], r['public_settle_count']), (2, 1, 1))
        self.assertEqual(r['public_revenue_credits'], 14500)
        self.assertTrue(r['revenue_is_lower_bound'])

    def test_no_own_sale_is_zero_with_exact_bound(self):
        r = lv.own_settlements(JOIN, 'kimchyoungman')
        self.assertEqual((r['settle_count'], r['public_revenue_credits'], r['revenue_is_lower_bound']), (0, 0, False))

    def test_unexpected_sealed_shape_is_flagged_not_counted_as_public(self):
        v = lv.view({'seq': 9, 'kind': 'settle', 'data': {'order': 'o', 'shop': 's', 'sealed': H, 'amount': 1}})
        self.assertEqual(v['shape'], 'unexpected_sealed_shape')


if __name__ == '__main__':
    unittest.main()
