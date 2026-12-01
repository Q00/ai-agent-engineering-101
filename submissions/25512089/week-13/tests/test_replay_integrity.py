"""Regression checks for agreement and negotiation replay, without changing actual logs."""
import json
import tempfile
import unittest
from pathlib import Path
from mock_payment import Trade, negotiate, load_mandate
from verify_trade import replay

class ReplayIntegrityTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.path = Path(tmp.name) / 'trade.jsonl'
        trade = Trade(negotiate(), load_mandate(), self.path)
        trade.pay()
        trade.refund()
        self.trade_id = trade.id
        self.rows = [json.loads(line) for line in self.path.read_text(encoding='utf-8').splitlines()]

    def write_rows(self):
        self.path.write_text('\n'.join(json.dumps(row) for row in self.rows)+'\n', encoding='utf-8')

    def test_valid_agreement(self):
        self.assertEqual(replay(self.path)[self.trade_id], 'refunded')

    def test_altered_agreement_amount(self):
        self.rows[0]['agreement'] = self.rows[0]['agreement'].replace('10000', '999999')
        self.write_rows()
        with self.assertRaisesRegex(ValueError, 'agreement text'):
            replay(self.path)

    def test_altered_agreement_item(self):
        self.rows[0]['agreement'] = self.rows[0]['agreement'].replace('snack', 'rice')
        self.write_rows()
        with self.assertRaisesRegex(ValueError, 'agreement text'):
            replay(self.path)

    def test_altered_agreement_seller(self):
        self.rows[0]['agreement'] = self.rows[0]['agreement'].replace('chanarun', 'other-shop')
        self.write_rows()
        with self.assertRaisesRegex(ValueError, 'agreement text'):
            replay(self.path)

    def test_altered_counteroffer(self):
        self.rows[0]['messages'][1]['total'] = 1
        self.write_rows()
        with self.assertRaisesRegex(ValueError, 'negotiation message sequence'):
            replay(self.path)

    def test_missing_offer(self):
        self.rows[0]['messages'].pop(0)
        self.write_rows()
        with self.assertRaisesRegex(ValueError, 'negotiation message sequence'):
            replay(self.path)
