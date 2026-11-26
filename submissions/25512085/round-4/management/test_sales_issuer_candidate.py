import json
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import Mock, patch

import sales_issuer_candidate as issuer


class SalesIssuerTests(unittest.TestCase):
    def setUp(self):
        original = Path.cwd()
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.addCleanup(os.chdir, original)
        os.chdir(temp.name)
        self.book = Path('reserved_units.json')
        self.book.write_text('{}', encoding='utf-8')
        Path('policy.json').write_text('{"target_margin_pct": 10}', encoding='utf-8')
        self.args = {'task_id': 'A2A task 123', 'text': '계란 구매할게요',
                     'claimed_from': 'buyer-a', 'data': {'task': 'spoofed'}}
        self.kit = Mock(name='mock-kit', shop_url='https://shop.invalid',
                        **{'sign_jwt.return_value': 'MOCK.NEW.JWT'})
        self.kit.name = 'mock shop'
        self.inventory = self.enterContext(patch.object(issuer, 'inventory', return_value=[
            {'sku': 'Gab7c8b3d', 'unit': 'u1', 'grade': 'A', 'cost': 1000},
            {'sku': 'Gab7c8b3d', 'unit': 'u2', 'grade': 'A', 'cost': 1000},
        ]))

    def assert_no_checkout(self, result):
        self.assertEqual(set(result), {'reply', 'state'})
        self.assertEqual(result['state'], 'input_required')

    def test_payload_same_order_and_other_task(self):
        with patch.object(issuer.time, 'time', return_value=1234):
            first = issuer.issue_checkout(self.args, self.kit)
        self.assertEqual(first['data'], {'checkout_jwt': 'MOCK.NEW.JWT'})
        payload, role = self.kit.sign_jwt.call_args.args
        self.assertTrue(payload.pop('id'))
        self.assertEqual(role, 'shop')
        self.assertEqual(payload, {
            'shop': 'mock shop', 'shop_url': 'https://shop.invalid', 'task': 'A2A task 123',
            'currency': 'credits', 'iat': 1234, 'until': 1354, 'item': 'Gab7c8b3d',
            'price': 1359, 'unit': 'u1', 'claim': 'A',
        })
        self.assertNotIn('MOCK.NEW.JWT', self.book.read_text(encoding='utf-8'))
        for change in ({}, {'claimed_from': 'changed'}, {'task_id': 'other task'}):
            self.assert_no_checkout(issuer.issue_checkout(dict(self.args, **change), self.kit))
        self.assertEqual(self.kit.sign_jwt.call_count, 1)
        self.assertEqual(self.inventory.call_count, 1)

    def test_missing_task_or_payment_followup_never_signs(self):
        no_task = dict(self.args)
        del no_task['task_id']
        variants = (no_task, *(dict(self.args, task_id=v) for v in (None, '', '  ', 2)),
                    dict(self.args, text='계란 결제 실패, 환불 문의'),
                    dict(self.args, data={'checkout_jwt': 'MOCK.CACHED.JWT'}),
                    dict(self.args, history=[{'data': {'receipt': 'MOCK.RECEIPT'}}]),
                    dict(self.args, history=[{'them': '계란 환불 문의'}]))
        for args in variants:
            with self.subTest(args=args):
                self.assert_no_checkout(issuer.issue_checkout(args, self.kit))
        self.kit.sign_jwt.assert_not_called()
        self.inventory.assert_not_called()

    def test_expired_legacy_cache_never_returned_or_replaced(self):
        records = ({
            'sku': 'Gab7c8b3d', 'unit': 'u1', 'status': 'pending', 'until': 1,
            'customer': 'buyer-a', 'task_id': 'legacy task', 'price': 1000,
            'data': {'checkout_jwt': 'MOCK.LEGACY.JWT'},
        }, {
            'request_key': 'buyer-b|legacy task v39|Gab7c8b3d',
            'sku': 'Gab7c8b3d', 'status': 'pending', 'until': 2,
            'buyer': 'buyer-b', 'task_id': 'legacy task v39',
            'data': {'checkout_jwt': 'MOCK.LEGACY.V39'},
        })
        for record in records:
            with self.subTest(record=record):
                self.book.write_text(json.dumps({'u1': record}), encoding='utf-8')
                before = self.book.read_bytes()
                for args in (self.args, dict(self.args, task_id=record['task_id']),
                             dict(self.args, claimed_from='different claim')):
                    self.assert_no_checkout(issuer.issue_checkout(args, self.kit))
                self.assertEqual(self.book.read_bytes(), before)
        self.kit.sign_jwt.assert_not_called()
        self.inventory.assert_not_called()

    def test_signer_failure_does_not_allow_retry(self):
        self.kit.sign_jwt.side_effect = RuntimeError('mock signer error')
        self.assert_no_checkout(issuer.issue_checkout(self.args, self.kit))
        self.assert_no_checkout(issuer.issue_checkout(self.args, self.kit))
        self.assertEqual(self.kit.sign_jwt.call_count, 1)
        self.assertEqual(self.inventory.call_count, 1)

    def test_candidate_entry_stays_paused(self):
        for args in (self.args, {}, dict(self.args, text='계란 환불해 주세요')):
            result = issuer.run(args, self.kit)
            self.assert_no_checkout(result)
            self.assertIn('추가 결제하지 마세요', result['reply'])
        self.kit.sign_jwt.assert_not_called()
        self.inventory.assert_not_called()
        self.assertFalse(Path('reserved_units.lock').exists())


if __name__ == '__main__':
    unittest.main()
