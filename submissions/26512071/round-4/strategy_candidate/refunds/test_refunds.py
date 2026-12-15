"""Offline-only fixtures. Ephemeral Ed25519 keys; never production wallet keys."""
import copy
import importlib.util
import json
import pathlib
import subprocess
import sys
import tempfile
import unittest

ROOT = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT))

from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

def fixture():
    from refund_policy import digest, canonical
    key = Ed25519PrivateKey.generate()
    def sign(kind, body):
        envelope = {'id': kind + '-fixture', 'body': body}
        envelope['sig'] = key.sign(canonical(dict(envelope, kind=kind))).hex()
        return envelope
    def verify(kind, envelope):
        try:
            key.public_key().verify(bytes.fromhex(envelope['sig']), canonical({'kind': kind, 'id': envelope['id'], 'body': envelope['body']}))
            return True
        except Exception:
            return False
    common = dict(shop='0xSHOP', payer='0xPAYER', order='ORDER', unit='UNIT', sku='SKU', currency='native-tOKRW', chain_id=123, amount_wei=100)
    contract = dict(common, authority='AUTH', warranty_until=200, remedy_limit_wei=80, remedy='verified_defect', payment_calldata_hash='0xDATA')
    receipt = dict(common, authority='AUTH', contract_hash=digest(contract), status='settled', payment_tx='0xPAY')
    payment = dict(chain_id=123, tx_hash='0xPAY', sender='0xPAYER', to='0xSHOP', value_wei=100, calldata_hash='0xDATA', success=True, final=True, settled_at=100)
    broken = dict(unit='UNIT', order='ORDER', payment_tx='0xPAY', chain_id=123, observed_at=150, kind='broken')
    bundle = dict(request_id='REQ', own_shop='0xSHOP', expected_chain_id=123, now=160, requested_wei=40, expected_calldata_hash='0xDATA', policy={'id':'test-only-not-approval', 'proposal_limit_wei':60}, contract=sign('contract', contract), receipt=sign('receipt', receipt), payment=sign('payment', payment), broken=sign('broken', broken))
    return bundle, verify, sign

class RefundTests(unittest.TestCase):
    def test_authentic_binding_positive_and_negative_controls(self):
        from refund_policy import evaluate
        bundle, verify, sign = fixture()
        good = evaluate(bundle, verify)
        self.assertEqual(good['disposition'], 'eligible_proposal')
        self.assertEqual(good['proposal']['to'], '0xPAYER')
        self.assertFalse(good['refund_authorized'])
        for section, field, value in [('contract','payer','wrong'), ('receipt','shop','wrong'), ('receipt','unit','wrong'), ('receipt','chain_id',999), ('payment','sender','wrong'), ('payment','to','wrong'), ('payment','value_wei',99), ('payment','calldata_hash','wrong'), ('payment','success',False), ('receipt','status','quote')]:
            with self.subTest(section=section, field=field):
                changed = copy.deepcopy(bundle)
                body = changed[section]['body']; body[field] = value
                changed[section] = sign(section, body)
                self.assertNotEqual(evaluate(changed, verify)['disposition'], 'eligible_proposal')
        forged = copy.deepcopy(bundle); forged['receipt']['body']['amount_wei'] = 1
        self.assertEqual(evaluate(forged, verify)['reason'], 'invalid_receipt_proof')
        alternate = copy.deepcopy(bundle); alternate['refund_to'] = 'attacker'
        self.assertEqual(evaluate(alternate, verify)['disposition'], 'reject')
        for change in ('no_defect', 'wrong_defect', 'expired', 'no_policy'):
            with self.subTest(change=change):
                changed = copy.deepcopy(bundle)
                if change == 'no_defect': changed.pop('broken')
                if change == 'wrong_defect':
                    changed['broken']['body']['unit'] = 'OTHER'
                    changed['broken'] = sign('broken', changed['broken']['body'])
                if change == 'expired': changed['now'] = 201
                if change == 'no_policy': changed.pop('policy')
                self.assertEqual(evaluate(changed, verify)['disposition'], 'needs_review')

    def test_durable_partial_replay_unknown_and_signed_intent(self):
        self.assertIsNotNone(importlib.util.find_spec('refund_ledger'), 'durable offline ledger missing')
        from refund_ledger import Ledger
        from refund_policy import evaluate
        b, verify, sign = fixture()
        with tempfile.TemporaryDirectory() as tmp:
            path = pathlib.Path(tmp) / 'candidate.sqlite'
            ledger = Ledger(path)
            result = ledger.propose(b, verify)
            self.assertEqual(result['disposition'], 'eligible_proposal')
            self.assertEqual(Ledger(path).propose(b, verify), result)
            second = copy.deepcopy(b); second['request_id'] = 'REQ2'
            self.assertEqual(ledger.propose(second, verify)['reason'], 'cumulative_limit_reserved')
            changed = copy.deepcopy(b); changed['requested_wei'] = 30
            self.assertEqual(ledger.propose(changed, verify)['reason'], 'request_id_conflict')
            intent_body = dict(result['proposal'], request_id='REQ', tx_hash='0xREFUND')
            intent = sign('refund_intent', intent_body)
            ledger.record_intent('REQ', intent, verify)
            ledger.observe('REQ', None, verify)
            self.assertEqual(Ledger(path).status('REQ'), 'UNKNOWN')
            failure = sign('refund_chain', dict(intent_body, success=False, final=True))
            ledger.observe('REQ', failure, verify)
            self.assertEqual(ledger.status('REQ'), 'UNKNOWN')
            wrong = sign('refund_chain', dict(intent_body, success=True, final=True, to='wrong'))
            with self.assertRaises(ValueError): ledger.observe('REQ', wrong, verify)
            proof = sign('refund_chain', dict(intent_body, success=True, final=True))
            ledger.observe('REQ', proof, verify)
            self.assertEqual(ledger.status('REQ'), 'CONFIRMED')
            self.assertEqual(ledger.propose(second, verify)['reason'], 'cumulative_limit_reserved')
            self.assertFalse(result['refund_authorized'])

    def test_calldata_is_bound_to_signed_sale_not_claimant(self):
        from refund_policy import evaluate
        b, verify, sign = fixture()
        b['expected_calldata_hash'] = 'attacker-data'
        b['payment']['body']['calldata_hash'] = 'attacker-data'
        b['payment'] = sign('payment', b['payment']['body'])
        self.assertNotEqual(evaluate(b, verify)['disposition'], 'eligible_proposal')

    def test_concurrent_writers_reserve_once(self):
        from concurrent.futures import ThreadPoolExecutor
        from refund_ledger import Ledger
        b, verify, sign = fixture()
        with tempfile.TemporaryDirectory() as tmp:
            path = pathlib.Path(tmp) / 'race.sqlite'
            Ledger(path)
            def claim(i):
                candidate = copy.deepcopy(b); candidate['request_id'] = str(i)
                return Ledger(path).propose(candidate, verify)['disposition']
            with ThreadPoolExecutor(max_workers=6) as pool:
                results = list(pool.map(claim, range(12)))
            self.assertEqual(results.count('eligible_proposal'), 1)

    def test_evidence_id_conflict_survives_restart(self):
        from refund_ledger import Ledger
        b, verify, sign = fixture()
        with tempfile.TemporaryDirectory() as tmp:
            path = pathlib.Path(tmp) / 'conflict.sqlite'
            Ledger(path).propose(b, verify)
            b['request_id'] = 'NEW'
            b['requested_wei'] = 10
            b['broken']['body']['observed_at'] = 151
            b['broken'] = sign('broken', b['broken']['body'])
            self.assertEqual(Ledger(path).propose(b, verify)['reason'], 'immutable_source_conflict')

    def test_offline_cli_never_accepts_input_verifier_claims(self):
        cli = ROOT / 'refund_cli.py'
        self.assertTrue(cli.exists(), 'CLI missing')
        result = subprocess.run([sys.executable, str(cli)], input=json.dumps({'verified':True}), text=True, capture_output=True, check=True)
        self.assertEqual(json.loads(result.stdout)['reason'], 'missing_authentic_verifier')

    def test_defect_predating_sale_requires_review(self):
        from refund_policy import evaluate
        b, verify, sign = fixture()
        b['broken']['body']['observed_at'] = 1
        b['broken'] = sign('broken', b['broken']['body'])
        self.assertEqual(evaluate(b, verify)['disposition'], 'needs_review')

    def test_metadata_is_not_identity_and_boolean_amount_rejected(self):
        from refund_policy import evaluate
        b, verify, sign = fixture()
        b['metadata'] = {'from':'unrelated', 'displayname':'not-payer'}
        self.assertEqual(evaluate(b, verify)['disposition'], 'eligible_proposal')
        b['requested_wei'] = True
        self.assertEqual(evaluate(b, verify)['disposition'], 'needs_review')

    def test_partial_refunds_fit_total_but_never_release_unknown(self):
        from refund_ledger import Ledger
        b, verify, sign = fixture()
        with tempfile.TemporaryDirectory() as tmp:
            ledger = Ledger(pathlib.Path(tmp) / 'partial.sqlite')
            b['requested_wei'] = 20
            for rid in ('A','B','C'):
                b['request_id'] = rid
                self.assertEqual(ledger.propose(b, verify)['disposition'], 'eligible_proposal')
            b['request_id'] = 'D'; b['requested_wei'] = 1
            self.assertEqual(ledger.propose(b, verify)['reason'], 'cumulative_limit_reserved')

    def test_intent_is_immutable_and_required_before_observation(self):
        from refund_ledger import Ledger
        b, verify, sign = fixture()
        with tempfile.TemporaryDirectory() as tmp:
            ledger = Ledger(pathlib.Path(tmp) / 'intent.sqlite')
            result = ledger.propose(b, verify)
            with self.assertRaises(ValueError): ledger.observe('REQ', None, verify)
            body = dict(result['proposal'], request_id='REQ', tx_hash='0xONE')
            intent = sign('refund_intent', body)
            ledger.record_intent('REQ', intent, verify)
            ledger.record_intent('REQ', intent, verify)
            with self.assertRaises(ValueError):
                ledger.record_intent('REQ', sign('refund_intent', dict(body, tx_hash='0xTWO')), verify)
            invalid = copy.deepcopy(intent); invalid['sig'] = '00'
            with self.assertRaises(ValueError): ledger.record_intent('REQ', invalid, verify)

    def test_source_handle_is_authenticated(self):
        from refund_policy import evaluate
        b, verify, sign = fixture()
        b['contract']['id'] = 'forged-source-handle'
        self.assertEqual(evaluate(b, verify)['reason'], 'invalid_contract_proof')

    def test_boolean_chain_and_payment_values_are_not_exact_integers(self):
        from refund_policy import evaluate, digest
        b, verify, sign = fixture()
        for field in ('value_wei', 'chain_id'):
            changed = copy.deepcopy(b)
            changed['contract']['body']['amount_wei'] = 1
            changed['receipt']['body']['amount_wei'] = 1
            changed['contract']['body']['chain_id'] = 1
            changed['receipt']['body']['chain_id'] = 1
            changed['receipt']['body']['contract_hash'] = digest(changed['contract']['body'])
            changed['payment']['body'].update(value_wei=1, chain_id=1)
            changed['payment']['body'][field] = True
            changed['broken']['body']['chain_id'] = 1
            changed['expected_chain_id'] = 1
            changed['requested_wei'] = 1
            for kind in ('contract','receipt','payment','broken'):
                changed[kind] = sign(kind, changed[kind]['body'])
            with self.subTest(field=field):
                self.assertNotEqual(evaluate(changed, verify)['disposition'], 'eligible_proposal')

    def test_missing_verifier_fails_closed(self):
        self.assertIsNotNone(importlib.util.find_spec('refund_policy'), 'offline refund policy missing')
        from refund_policy import evaluate
        result = evaluate({}, None)
        self.assertEqual(result['disposition'], 'needs_review')
        self.assertFalse(result['refund_authorized'])

if __name__ == '__main__':
    unittest.main()
