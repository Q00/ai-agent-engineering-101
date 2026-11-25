from copy import deepcopy
import hashlib
import json
from pathlib import Path
import tempfile
import unittest

from runtime_migrations import quarantine_test_refund, TEST_REFUND_SHA256


class MigrationTests(unittest.TestCase):
    def test_only_exact_proven_test_record_is_quarantined_and_original_is_recoverable(self):
        fake = {'status': 'refunded', 'request_id': 't', 'order_id': 'o', 'recipient': '0xb',
                'amount_credits': 1, 'credit_wei': 10**15,
                'pay': {'to': '0xb', 'wei': 10**15, 'data': '0x'}, 'tx_hash': '0x' + '0'*64}
        self.assertEqual(hashlib.sha256(json.dumps(fake, sort_keys=True, separators=(',', ':')).encode()).hexdigest(), TEST_REFUND_SHA256)
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp); path = root / 'state/shop/refunds.json'; path.parent.mkdir(parents=True)
            live = {'status': 'uncertain_payment', 'tx_hash': '0x' + '0'*64}
            original = json.dumps({'t': fake, 'real-order': live}, indent=1).encode()
            path.write_bytes(original)
            self.assertTrue(quarantine_test_refund(root))
            self.assertEqual(json.loads(path.read_text()), {'real-order': live})
            backup = list((root / '.local/quarantine').glob('*/refunds-original.json'))
            self.assertEqual(len(backup), 1)
            self.assertEqual(backup[0].read_bytes(), original)
            self.assertFalse(quarantine_test_refund(root))
            changed = deepcopy(fake); changed['amount_credits'] = 2
            path.write_text(json.dumps({'t': changed}))
            before = path.read_bytes()
            self.assertFalse(quarantine_test_refund(root))
            self.assertEqual(path.read_bytes(), before)


if __name__ == '__main__': unittest.main()
