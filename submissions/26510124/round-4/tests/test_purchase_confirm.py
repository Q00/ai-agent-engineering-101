import json
import tempfile
import unittest
from pathlib import Path

from purchase_confirm import pending, retry

TX = '0x' + 'a' * 64


class Answer:
    def __init__(self, status, body):
        self.status_code = status
        self.text = json.dumps(body)
        self._body = body

    def json(self):
        return self._body


def row(status='paid_unconfirmed', **extra):
    base = {'status': status, 'request_id': 'flow-q-1', 'sku': 'eggs', 'qty': 1, 'quote': 'q-1',
            'quote_response': {'quote': 'q-1', 'total': 5722, 'units': [{'unit': 'u-1', 'sku': 'eggs'}]},
            'tx_hash': TX}
    base.update(extra)
    return base


class PurchaseConfirmTest(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.TemporaryDirectory()
        self.root = Path(self.dir.name)
        (self.root / 'state/shop').mkdir(parents=True)
        self.calls = []

    def tearDown(self):
        self.dir.cleanup()

    def put(self, purchases):
        (self.root / 'state/shop/purchases.json').write_text(json.dumps(purchases))

    def saved(self):
        return json.loads((self.root / 'state/shop/purchases.json').read_text())

    def post(self, answer):
        def call(url, headers, json, timeout):
            self.calls.append((url, headers, json))
            if isinstance(answer, Exception):
                raise answer
            return answer
        return call

    def test_market_answer_with_the_quoted_unit_and_total_confirms_without_a_transfer(self):
        self.put({'old': row('confirmed', request_id='old'), 'flow-q-1': row()})
        good = Answer(200, {'total': 5722, 'units': [{'unit': 'u-1', 'sku': 'eggs'}]})
        out = retry(self.root, 'https://m/', 'tok', 1000, self.post(good))
        self.assertEqual(out['status'], 'confirmed')
        self.assertEqual(self.calls, [('https://m/api/supply', {'Authorization': 'Bearer tok'},
                                       {'quote': 'q-1', 'tx_hash': TX})])
        self.assertEqual(self.saved()['flow-q-1']['status'], 'confirmed')
        self.assertEqual(self.saved()['flow-q-1']['result']['units'][0]['unit'], 'u-1')
        self.assertIsNone(retry(self.root, 'https://m', 'tok', 1001, self.post(good)))
        log = (self.root / 'logs/purchase-confirm.jsonl').read_text()
        self.assertIn('"http_status": 200', log)
        self.assertNotIn('tok', log)

    def test_another_unit_total_or_a_refusal_leaves_the_record_unconfirmed(self):
        for answer, status in ((Answer(200, {'total': 5722, 'units': [{'unit': 'u-2', 'sku': 'eggs'}]}), 'mismatch'),
                               (Answer(200, {'total': 5000, 'units': [{'unit': 'u-1', 'sku': 'eggs'}]}), 'mismatch'),
                               (Answer(410, {'error': 'quote expired'}), 'refused'),
                               (Answer(500, {}), 'failed'),
                               (OSError('down'), 'failed')):
            self.put({'flow-q-1': row()})
            (self.root / '.local/purchase-confirm.json').unlink(missing_ok=True)
            out = retry(self.root, 'https://m', 'tok', 1000, self.post(answer))
            self.assertEqual(out['status'], status)
            self.assertEqual(self.saved()['flow-q-1']['status'], 'paid_unconfirmed')
            self.assertNotIn('result', self.saved()['flow-q-1'])

    def test_requests_are_paced_and_a_closed_window_waits_as_long_as_the_market_says(self):
        self.put({'flow-q-1': row()})
        out = retry(self.root, 'https://m', 'tok', 1000, self.post(Answer(429, {'wait': 200.2})))
        self.assertEqual(out['status'], 'rate_limited')
        self.assertEqual(retry(self.root, 'https://m', 'tok', 1100, self.post(Answer(500, {})))['status'], 'paced')
        self.assertEqual(len(self.calls), 1)
        self.assertEqual(retry(self.root, 'https://m', 'tok', 1203, self.post(Answer(500, {})))['status'], 'failed')
        self.assertEqual(len(self.calls), 2)

    def test_only_one_paid_record_with_a_transaction_is_retried(self):
        self.assertIsNone(pending({'a': row('confirmed', request_id='a')}))
        self.assertIsNone(pending({'flow-q-1': row('paying')}))
        self.assertIsNone(pending({'flow-q-1': row('uncertain_payment')}))
        self.assertIsNone(pending({'flow-q-1': row(tx_hash=None)}))
        self.assertIsNone(pending({'flow-q-1': row(), 'b': row(request_id='b')}))
        self.assertIsNone(pending({'other-key': row()}))
        for bad in ({'flow-q-1': row('paying')}, {'flow-q-1': row(tx_hash='0x12')}):
            self.put(bad)
            self.assertIsNone(retry(self.root, 'https://m', 'tok', 1000, self.post(Answer(200, {}))))
        self.assertEqual(self.calls, [])


if __name__ == '__main__':
    unittest.main()
