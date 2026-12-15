"""Parent verification of bounded Opus partial-frame patch; offline only."""
import copy
import json
import sqlite3
import unittest
from pathlib import Path
from unittest.mock import patch

import test_decision_transport as T
import decision_transport_launch as dt
import batch_capture as bc
import owner_batch as ob

FX = json.loads((Path(__file__).parent / 'OWNER_HOLD_TRANSPORT_captured_fixture.json').read_bytes())


class TestCapturedPartial(unittest.TestCase):
    def test_actual_bytes_and_business_unchanged(self):
        raw, req = FX['model_response_text'], FX['request']
        c, tr, err = dt.canonicalize_reply(raw, req)
        self.assertIsNone(err)
        d = json.loads(c)
        self.assertEqual((d['sku'], d['proposed_purchase_qty'], d['resale_credits'], d['demand_source_id']),
                         ('Ge7c7a1f6', 1, 26500, '21713'))
        extracted = dt.parse_frame(raw, req['nonce'])['payload']
        self.assertEqual({k: v for k, v in d.items() if k != 'server_nonce'}, json.loads(extracted))
        self.assertEqual(tr['raw_sha256'], dt.sha256(raw))
        self.assertEqual(tr['extracted_sha256'], dt.sha256(extracted))
        self.assertEqual(tr['canonical_sha256'], dt.sha256(c))
        self.assertEqual(tr['nonce_origin'], 'verified_partial_reply_to')
        self.assertIsNone(ob.decision_problem(d))
        self.assertFalse(tr['outer_closed'])

    def test_bad_inner_nonce_never_treated_as_absent(self):
        raw, req = FX['model_response_text'], FX['request']
        for value in ('od-wrong', '', None, False, 0):
            with self.subTest(value=value):
                text = raw.replace('"data": {', '"data": {"server_nonce":' + json.dumps(value) + ',', 1)
                if text == raw:
                    text = raw.replace('"data":{', '"data":{"server_nonce":' + json.dumps(value) + ',', 1)
                self.assertNotEqual(text, raw)
                self.assertEqual(dt.parse_frame(text, req['nonce'])['kind'], 'reject')
                self.assertIsNone(dt.canonicalize_reply(text, req)[0])

    def test_binding_duplicates_second_action_truncation(self):
        raw, req = FX['model_response_text'], FX['request']
        for k in ('lease_id', 'catalog_snapshot_sha256', 'demand_source_sha256'):
            self.assertIsNotNone(dt.canonicalize_reply(raw, dict(req, **{k: 'wrong'}))[2])
        for text in (raw.replace(req['nonce'], 'od-wrong'), raw + '{"action":"pay","args":{}}',
                     raw.replace('"sku":', '"sku":"bad","sku":', 1), raw.rstrip()[:-2]):
            self.assertIsNone(dt.canonicalize_reply(text, req)[0], text)


class TestPartialCaptureService(T.Base):
    def partial(self, body, nonce_value=...):
        n = body['messages'][1]['content'].split('"server_nonce": "')[1].split('"')[0]
        req = dict(nonce=n, **{k: self.snap[k] for k in ('lease_id', 'catalog_snapshot_sha256', 'demand_source_sha256')})
        d = json.loads(T.decision_text(req))
        d.pop('server_nonce')
        if nonce_value is not ...:
            d['server_nonce'] = nonce_value
        return json.dumps({'action': 'reply', 'args': {'to': n, 'data': d}})[:-1]

    def test_sealed_partial_missing_nonce_positive(self):
        self.reply = self.partial
        code, out = self.decide()
        self.assertEqual(code, 200)
        self.assertTrue(out['decision_available'], out)
        cap = bc.verify_sealed_capture(dt.CAPTURES / (out['nonce'] + '.json'), dt.server_key(),
                                       now=self.now + 1, snapshot_dir=dt.SNAP)
        body = cap['body']
        self.assertEqual(body['response_text'], dt.parse_frame(body['model_response_text'], out['nonce'])['payload'])
        self.assertNotEqual(body['response_text'], body['model_response_text'])
        self.assertEqual(body['canonical_transform']['nonce_origin'], 'verified_partial_reply_to')
        self.assertEqual(body['model_response_sha256'], dt.sha256(body['model_response_text']))
        self.assertTrue(cap['hmac'])
        import hashlib, hmac
        parts = {'raw': body['model_response_text'].encode(), 'extracted': body['response_text'].encode(),
                 'canonical': body['canonical_response_text'].encode(), 'transform': dt.canon(body['canonical_transform'])}
        for name, value in parts.items():
            self.assertEqual(body['component_provenance'][name], {
                'sha256': dt.sha256(value), 'hmac': hmac.new(dt.server_key(), value, hashlib.sha256).hexdigest()})

    def test_wrong_nonce_zero_db_and_no_dispatch(self):
        self.reply = lambda body: self.partial(body, 'od-wrong')
        with patch.object(ob, 'connect') as connect, patch.object(dt, 'run_approved') as execute:
            _, out = self.decide()
            self.assertFalse(out['decision_available'])
            con = sqlite3.connect(':memory:')
            before = con.total_changes
            with self.assertRaises(ob.Halt):
                bc.record_verified_decision(con, out['nonce'], max_units=2, now=self.now + 1)
            self.assertEqual(con.total_changes, before)
            connect.assert_not_called()
            execute.assert_not_called()
            con.close()

    def test_partial_business_tamper_breaks_hmac(self):
        self.reply = self.partial
        _, out = self.decide()
        path = dt.CAPTURES / (out['nonce'] + '.json')
        cap = json.loads(path.read_bytes())
        cap['body']['model_response_text'] = cap['body']['model_response_text'].replace('1500', '1501')
        path.write_text(json.dumps(cap), encoding='utf-8')
        with self.assertRaises(bc.CaptureRejected):
            bc.verify_sealed_capture(path, dt.server_key(), now=self.now + 1, snapshot_dir=dt.SNAP)


class TestHoldParentGate(unittest.TestCase):
    def approval(self):
        return dict(acquisition_mode='hold_pending_registration', owner_hold_amendment_sha256=bc.sha256(bc.HOLD_AMENDMENT.read_bytes()),
                    hold_owner_message_id=bc.HOLD_OWNER, hold_parent_message_id=bc.HOLD_PARENT, hold_risk_acknowledged=True)

    def test_mode_enum_and_exact_owner_hash(self):
        self.assertEqual(bc.hold_approval_problems({}), [])
        self.assertEqual(bc.hold_approval_problems(self.approval()), [])
        for mode in ('hold', '', None, {}, True):
            self.assertIn('acquisition_mode_unknown', bc.hold_approval_problems({'acquisition_mode': mode}))
        for k in ('owner_hold_amendment_sha256', 'hold_owner_message_id', 'hold_parent_message_id', 'hold_risk_acknowledged'):
            a = self.approval(); a.pop(k)
            self.assertTrue(bc.hold_approval_problems(a), k)

    def test_runtime_hold_blocker_precedes_db(self):
        import tempfile
        with tempfile.TemporaryDirectory() as tmp:
            p = Path(tmp) / 'approval.json'; p.write_text(json.dumps(self.approval()), encoding='utf-8')
            with patch.object(dt, 'EXECUTE_APPROVAL', p), patch.object(dt, 'server_key', return_value=b'x'*32), \
                 patch.object(bc, 'verify_sealed_capture', return_value={}), \
                 patch.object(dt, 'HOLD_MAINTENANCE_MODULE', '__hold_fixture_absent__'), \
                 patch.object(bc, 'execute_approval_problems', return_value=[]), patch.object(ob, 'connect') as connect:
                with self.assertRaisesRegex(ob.Halt, 'hold_runtime_signing_and_publication_exclusion_not_installed'):
                    dt.run_approved('od-test', {}, lambda: 123)
                connect.assert_not_called()

    def test_real_interface_kwargs_no_unconditional_readiness(self):
        import tempfile
        with tempfile.TemporaryDirectory() as tmp:
            snap = Path(tmp)
            raw = b'{"catalog":[{"sku":"Gfixture","kind":"goods"}]}'
            (snap / 'catalog_raw.json').write_bytes(raw)
            cap = {'body': {'request': {'catalog_snapshot_sha256': dt.sha256(raw)}}}
            with patch.object(dt, 'SNAP', snap):
                kwargs = dt.approved_acquisition_kwargs(self.approval(), cap, 7)
            self.assertEqual(kwargs['acquisition_mode'], 'hold_pending_registration')
            self.assertNotIn('readiness', kwargs)
            self.assertEqual(kwargs['hold_approval']['decision_id'], 7)
            self.assertEqual(kwargs['hold_approval']['source_sha256'], ob.source_sha256_now())
            self.assertEqual(kwargs['catalog_snapshot'], raw)              # raw bytes, no JSON/canonical rewrap
            self.assertIs(type(kwargs['catalog_snapshot']), bytes)
            with self.assertRaisesRegex(ob.Halt, 'hold_catalog_snapshot_changed'):
                dt.approved_acquisition_kwargs(self.approval(), cap, 7, raw=raw + b' ')
            with self.assertRaisesRegex(ob.Halt, 'hold_catalog_raw_not_bytes'):
                dt.approved_acquisition_kwargs(self.approval(), cap, 7, raw=raw.decode())

    def test_absent_maintenance_emits_hook_interface(self):
        with patch.object(dt, 'HOLD_MAINTENANCE_MODULE', '__hold_fixture_absent__'), self.assertRaises(ob.Halt) as cm:
            dt.hold_maintenance()
        msg = str(cm.exception)
        self.assertTrue(msg.startswith('hold_runtime_signing_and_publication_exclusion_not_installed:'))
        self.assertEqual(json.loads(msg.split(':', 1)[1]), dt.HOLD_MAINTENANCE_HOOK)

    def test_foreign_module_never_accepted(self):
        import sys, types
        fake = types.ModuleType('hold_maintenance')
        fake.__file__ = str(Path(__file__).parent.parent / 'hold_maintenance.py')
        fake.HOLD_MAINTENANCE_INTERFACE = dt.HOLD_MAINTENANCE_INTERFACE
        fake.install_ready = lambda root: {'ready': True}
        fake.verify_hold_install = lambda con, root: {'verified': True}
        with patch.dict(sys.modules, {'hold_maintenance': fake}):
            with self.assertRaisesRegex(ob.Halt, 'interface_incomplete'):
                dt.hold_maintenance()


class TestRawCatalogBridge(unittest.TestCase):
    RAW = '{"catalog":[{"sku":"Gfixture","kind":"goods","name":"한글"}]}'.encode('utf-8')

    def adm(self, snap, digest=None, sku='Gfixture'):
        return ob.protocol_admission(snap, sku, digest or dt.sha256(self.RAW))

    def test_raw_bytes_and_str_hash_exact_utf8(self):
        self.assertEqual(self.adm(self.RAW)['catalog_format'], 'raw_utf8_bytes')
        self.assertEqual(self.adm(self.RAW.decode('utf-8'))['catalog_format'], 'raw_utf8_bytes')
        self.assertEqual(ob.catalog_sha256(self.RAW), dt.sha256(self.RAW))
        self.assertNotEqual(ob.catalog_sha256(json.loads(self.RAW)), dt.sha256(self.RAW))   # legacy != raw

    def test_legacy_dict_fixture_labeled(self):
        d = json.loads(self.RAW)
        self.assertEqual(ob.protocol_admission(d, 'Gfixture', ob.catalog_sha256(d))['catalog_format'],
                         'legacy_fixture_canonical_dict')

    def test_raw_negatives(self):
        with self.assertRaisesRegex(ob.Halt, 'sha256_mismatch'):
            self.adm(self.RAW + b'\n')
        with self.assertRaisesRegex(ob.Halt, 'sha256_mismatch'):
            self.adm(json.loads(self.RAW))           # canonical dict never satisfies a raw digest
        bad = [b'{"catalog":[],"catalog":[{"sku":"Gfixture","kind":"goods"}]}',
               b'{"catalog":[{"sku":"Gfixture","kind":"goods","p":NaN}]}',
               b'{"catalog":[{"sku":"Gfixture","kind":"goods","p":Infinity}]}',
               b'{"catalog":[{"sku":"Gfixture","kind":"goods","p":1e999}]}',
               b'{"catalog":[{"sku":"Gfixture"', b'\xff\xfe', b'[]', b'{"catalog":{}}']
        for b in bad:
            with self.subTest(b=b), self.assertRaises(ob.Halt):
                self.adm(b, dt.sha256(b))
        for sku in ('gfixture', 'GFIXTURE', 'Gfixture '):
            with self.subTest(sku=sku), self.assertRaisesRegex(ob.Halt, 'sku_occurrences:0'):
                self.adm(self.RAW, sku=sku)
        two = b'{"catalog":[{"sku":"Gfixture","kind":"goods"},{"sku":"Gfixture","kind":"goods"}]}'
        with self.assertRaisesRegex(ob.Halt, 'sku_occurrences:2'):
            self.adm(two, dt.sha256(two))


if __name__ == '__main__':
    unittest.main()
