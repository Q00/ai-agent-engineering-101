"""Contract checks use simulated acceptance, not a real mini-app negotiation."""
import json
from pathlib import Path
import unittest

from contract import make_body, seal, verify


class ContractTests(unittest.TestCase):
    def setUp(self):
        scenario = json.loads((Path(__file__).parent / 'scenario.json').read_text(encoding='utf-8'))
        self.body = make_body(scenario, 'test-lamp-contract')

    def test_acceptance_required(self):
        with self.assertRaisesRegex(ValueError, 'acceptance'):
            seal(self.body)

    def test_round_trip_and_no_mutable_alias(self):
        wrapper = seal(self.body, accepted=True)
        self.assertEqual(verify(wrapper)['offer']['total'], 10000)
        self.body['offer']['item'] = 'changed outside the contract'
        self.assertEqual(verify(wrapper)['offer']['item'], 'lamp')

    def test_changed_price_is_rejected(self):
        wrapper = seal(self.body, accepted=True)
        wrapper['body']['offer'].update(unit_price=9000, total=9000)
        with self.assertRaisesRegex(ValueError, 'hash mismatch'):
            verify(wrapper)

    def test_missing_authentication_is_rejected(self):
        wrapper = seal(self.body, accepted=True)
        del wrapper['auth_tags']['buyer']
        with self.assertRaisesRegex(ValueError, 'authentication'):
            verify(wrapper)


if __name__ == '__main__':
    unittest.main(verbosity=2)
