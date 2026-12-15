"""Exercise the replay CLI with independently signed v1 evidence."""

import hashlib
import hmac
import json
import secrets
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from uuid import uuid4


SCRIPT = Path(__file__).resolve().parents[1] / 'scripts' / 'replay.py'


def encode(value, *, sort=True):
    return json.dumps(value, sort_keys=sort, separators=(',', ':'), ensure_ascii=False).encode()


def sign(key, message):
    return hmac.digest(key.encode(), message, 'sha256').hex()


def evidence(keys, route='auto'):
    parties = {'buyer': 'buyer-1', 'seller': 'shop-1'}
    agreement = {
        **parties, 'agreementId': 'a1', 'agreedAt': '2025-01-01T00:00:00Z',
        'contractId': 't1', 'amount': 100, 'currency': 'credits',
    }
    body = {
        'schema': 'meshkit.transaction-contract/v1', 'contract_id': 't1', 'parties': parties,
        'agreement': {'id': 'a1', 'agreed_at': agreement['agreedAt']},
        'offer': {'total': 100, 'currency': 'credits'},
    }
    digest = hashlib.sha256(encode(body)).hexdigest()
    tags = {
        role: sign(keys['contract_keys'][actor], f'week13.synthetic-contract/v1:{role}:{digest}'.encode())
        for role, actor in parties.items()
    }
    wrapper = {'body': body, 'hash': digest, 'auth_tags': tags}
    mandate = {'auto_limit': 100, 'trusted': ['shop-1'] if route == 'auto' else [], 'blocked': []}
    approval = None if route == 'auto' else {
        'decision': 'yes', 'contractId': 't1', 'contractHash': digest, 'amount': '100',
        'mandateHash': hashlib.sha256(encode(mandate, sort=False)).hexdigest(),
        'decidedAt': '2025-01-01T00:00:01.000Z',
    }

    def event(kind, **fields):
        payload = {
            'schema': 'meshkit.transaction-event/v1', 'event': kind, 'amount': 100, 'fee': 3,
            'contract_id': 't1', 'contract_hash': digest, **fields,
        }
        payload['platform_auth_tag'] = sign(keys['event_hmac_key'], encode(payload))
        return {'eventId': str(uuid4()), 'eventType': kind, 'payload': payload}

    settled = event('settled', settled_at=1735689602)
    refunded = event('refunded', refunded_at=1735689603, reverses_event_id=settled['eventId'])
    before = {'user': '0', 'seller': '0', 'platform': '0'}
    after = {'user': '-100', 'seller': '97', 'platform': '3'}
    rows = [{'phase': 'settlement', 'account': k, 'delta': v} for k, v in after.items()]
    reverse = [{'phase': 'refund', 'account': k, 'delta': str(-int(v))} for k, v in after.items()]
    transaction = {
        'txnId': 't1', 'contractId': 't1', 'contractHash': digest, 'wrapper': wrapper,
        'amount': '100', 'fee': '3', 'status': 'settled', 'entries': rows, 'events': [settled],
    }
    settlement = {
        'runId': 't1', 'status': 'settled', 'route': route, 'agreement': agreement,
        'wrapper': wrapper, 'mandate': mandate, 'approval': approval,
        'before': before, 'afterSettlement': after, 'transaction': transaction,
        'payment': {'mode': 'simulation', 'status': 'paid', 'txnId': 't1'},
    }
    refund = {
        **settlement, 'status': 'refunded', 'afterRefund': before, 'restored': True,
        'transaction': {**transaction, 'status': 'refunded', 'entries': rows + reverse,
                        'events': [settled, refunded]},
    }
    return {'schema': 'week13.payment-replay/v1', 'settlement': settlement, 'refund': refund}


class ReplayTest(unittest.TestCase):
    def setUp(self):
        self.keys = {
            'schema': 'week13.synthetic-replay-keys/v1',
            'contract_keys': {actor: secrets.token_hex(32) for actor in ('buyer-1', 'shop-1')},
            'event_hmac_key': secrets.token_hex(32),
        }

    def replay(self, bundle):
        # Sign after each change so a bad inner tag reaches its own validation step.
        tag = sign(self.keys['event_hmac_key'], b'week13.payment-replay/v1\n' + encode(bundle))
        with tempfile.TemporaryDirectory() as directory:
            data = Path(directory) / 'bundle.json'
            keys = Path(directory) / 'keys.json'
            data.write_bytes(encode({**bundle, 'bundle_auth_tag': tag}))
            keys.write_bytes(encode(self.keys))
            return subprocess.run([sys.executable, '-B', SCRIPT, data, '--keys', keys],
                                  text=True, capture_output=True, timeout=10)

    def test_settlement_and_refund(self):
        for route in ('auto', 'confirm'):
            with self.subTest(route=route):
                result = self.replay(evidence(self.keys, route))
                self.assertEqual(result.returncode, 0, result.stderr)
                self.assertEqual(json.loads(result.stdout), {
                    'status': 'verified', 'txnId': 't1', 'route': route,
                    'settlementRows': 3, 'refundRows': 3, 'balancesRestored': True,
                })

    def assert_rejected(self, bundle, path):
        result = self.replay(bundle)
        self.assertEqual(result.returncode, 1)
        self.assertTrue(result.stderr.startswith(f'Replay failed: {path}:'), result.stderr)
        self.assertEqual(result.stdout, '')

    def test_bad_party_signature(self):
        for role in ('buyer', 'seller'):
            with self.subTest(role=role):
                bundle = evidence(self.keys)
                bundle['settlement']['wrapper']['auth_tags'][role] = '0' * 64
                self.assert_rejected(bundle, f'settlement.wrapper.auth_tags.{role}')

    def test_currency_mismatch(self):
        bundle = evidence(self.keys)
        bundle['settlement']['agreement']['currency'] = 'USD'
        self.assert_rejected(bundle, 'settlement.agreement')

    def test_bad_refund_signature(self):
        bundle = evidence(self.keys)
        bundle['refund']['transaction']['events'][1]['payload']['platform_auth_tag'] = '0' * 64
        self.assert_rejected(bundle, 'refund.transaction.events[1].payload.platform_auth_tag')
