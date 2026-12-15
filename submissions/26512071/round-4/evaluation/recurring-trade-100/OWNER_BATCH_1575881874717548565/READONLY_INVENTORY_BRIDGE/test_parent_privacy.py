"""Independent Hermes safety counterexamples; offline only."""
import json
import sys
import unittest
from pathlib import Path
from unittest.mock import patch
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import decision_transport_launch as dt
sys.path.insert(0, str(dt.KIT))
import agent_kit as kit
import httpx

class Privacy(unittest.TestCase):
    def test_signature_is_not_secret_channel_and_kind_preserved(self):
        for secret in ('eyJhbGciOiJIUzI1NiJ9.payload.signature', 'Bearer private-value', '-----BEGIN PRIVATE KEY-----'):
            inv = {'units': [{'unit': 'u1', 'cert': {'cert': {'unit': 'u1', 'kind': 'food'}, 'sig': secret}}]}
            out = dt.public_inventory(inv)
            self.assertNotIn(secret, json.dumps(out))
            self.assertEqual(out['units'][0]['cert']['cert']['kind'], 'food')

    def test_all_sign_and_session_capabilities_zero(self):
        def fake(req):
            self.assertEqual((req.method, req.url.path), ('GET', '/api/inventory'))
            return httpx.Response(200, json={'units': []})
        with patch.object(kit.mk.httpx, 'HTTPTransport', return_value=httpx.MockTransport(fake)), \
             patch.object(kit.mk.Market, 'join', side_effect=AssertionError('join forbidden')) as join, \
             patch.object(kit.mk, 'jwt_sign', side_effect=AssertionError('jwt forbidden')) as jwt, \
             patch.object(kit.Signer, 'do', side_effect=AssertionError('signer forbidden')) as signer:
            code, out = dt.DecisionService(kit, None, {'market': 'https://market.example', 'tokens': {'shop': 'synthetic'}}).inventory()
            self.assertEqual(code, 200)
            self.assertEqual((join.call_count, jwt.call_count, signer.call_count), (0, 0, 0))

if __name__ == '__main__':
    unittest.main()
