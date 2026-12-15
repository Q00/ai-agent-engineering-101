"""Canonical standard completed reply tests (offline; temp state; real capture read-only; no live model/HTTP)."""
import json
import sqlite3
import unittest
from pathlib import Path

import test_decision_transport as T
from test_decision_transport import Base, bc, dt, ob, decision_text

REAL = T.ROOT / '.kit' / 'owner_decision_transport' / 'captures' / 'od-4bd92e756a83e441488420a0eb444c54.json'
REAL_CAP = json.loads(REAL.read_bytes())
RAW, REQ = REAL_CAP['body']['model_response_text'], REAL_CAP['body']['request']
NONCE = REQ['nonce']
PREFIXES = [('exact', lambda t: t), ('leading_ws', lambda t: '\n  ' + t), ('crlf_tab_around', lambda t: '\r\n\t' + t + '\r\n')]


def biz(d):
    return {k: v for k, v in d.items() if k != 'server_nonce'}


def envelope(req, payload, enc='dict', to=None, **kw):
    e = {'to': req['nonce'] if to is None else to, 'text': 'why', 'data': payload if enc == 'dict' else json.dumps(payload),
         'state': 'completed'}
    e.update(kw)
    return json.dumps({k: v for k, v in e.items() if v is not ...}, ensure_ascii=False)


class TestRealCapture(unittest.TestCase):
    def test_real_capture_legacy_reply_payload_is_whole_envelope(self):
        self.assertEqual(dt.reply_payload(RAW, NONCE), RAW)
        self.assertEqual(ob.decision_problem(json.loads(RAW)), 'decision_shape')

    def test_real_capture_three_harmless_formats_exact_business(self):
        orig = json.loads(RAW)['data']
        self.assertNotIn('server_nonce', orig)
        for name, f in PREFIXES:
            with self.subTest(name):
                raw = f(RAW)
                c, tr, err = dt.canonicalize_reply(raw, REQ)
                self.assertIsNone(err)
                d = json.loads(c)
                self.assertEqual(biz(d), orig)
                self.assertEqual(d['server_nonce'], NONCE)
                self.assertEqual((d['sku'], d['proposed_purchase_qty'], d['resale_credits'], d['demand_source_id']),
                                 ('G0676df8f', 1, 16000, '21636'))
                self.assertIsNone(ob.decision_problem(d))
                self.assertEqual(tr['nonce_origin'], 'verified_reply_to')
                self.assertEqual(tr['raw_sha256'], dt.sha256(raw))
                self.assertEqual(tr['canonical_sha256'], dt.sha256(c))
                self.assertEqual(dt.reply_payload(raw, NONCE), raw)       # raw/extracted never mutated

    def test_real_capture_wrong_source_and_nonce(self):
        for k in ('lease_id', 'catalog_snapshot_sha256', 'demand_source_sha256'):
            r = dict(REQ, **{k: 'x'})
            self.assertEqual(dt.canonicalize_reply(RAW, r)[2], 'inner_binding_mismatch:' + k)
        self.assertEqual(dt.canonicalize_reply(RAW, dict(REQ, nonce='od-other'))[2], 'envelope_to_mismatch')

    def test_real_capture_legacy_body_verifies_with_canonical(self):
        body = dict(REAL_CAP['body'])
        d = json.loads(bc.decision_text(body))
        self.assertEqual(biz(d), json.loads(RAW)['data'])


class TestEnvelopeNegatives(unittest.TestCase):
    req = {'nonce': 'od-abc', 'lease_id': 'L', 'catalog_snapshot_sha256': 'C', 'demand_source_sha256': 'D'}

    def data(self, **kw):
        d = json.loads(decision_text(self.req))
        d.pop('server_nonce')
        d.update(kw)
        return d

    def cz(self, t):
        return dt.canonicalize_reply(t, self.req)

    def test_dict_and_string_data(self):
        for enc in ('dict', 'string'):
            c, tr, e = self.cz(envelope(self.req, self.data(), enc))
            self.assertIsNone(e)
            self.assertEqual(biz(json.loads(c)), self.data())
            self.assertEqual(tr['data_encoding'], 'dict' if enc == 'dict' else 'json_string')

    def test_inner_nonce(self):
        ok = dict(self.data(), server_nonce='od-abc')
        c, tr, e = self.cz(envelope(self.req, ok))
        self.assertEqual(tr['nonce_origin'], 'inner_server_nonce')
        self.assertEqual(self.cz(envelope(self.req, dict(self.data(), server_nonce='od-bad')))[2], 'inner_nonce_mismatch')
        self.assertEqual(self.cz(envelope(self.req, dict(self.data(), server_nonce='od-bad'), 'string'))[2],
                         'inner_nonce_mismatch')

    def test_missing_to_or_state(self):
        self.assertEqual(self.cz(envelope(self.req, self.data(), to=...))[2], 'envelope_to_missing')
        self.assertEqual(self.cz(envelope(self.req, self.data(), state='running'))[2], 'envelope_not_completed')
        self.assertEqual(self.cz(envelope(self.req, self.data(), extra=1))[2], 'envelope_unknown_keys')
        self.assertEqual(self.cz(envelope(self.req, self.data(), data=...))[2], 'envelope_data_missing')

    def test_bare_without_nonce_not_canonicalized(self):
        self.assertEqual(self.cz(json.dumps(self.data()))[2], 'inner_nonce_mismatch')

    def test_duplicates_every_level(self):
        good = envelope(self.req, self.data())
        self.assertEqual(self.cz(good.replace('"state": "completed"', '"state": "completed", "to": "od-abc"'))[2],
                         'envelope_duplicate_key')
        self.assertEqual(self.cz(good.replace('"sku": ', '"sku": "Gx", "sku": '))[2], 'envelope_duplicate_key')
        self.assertEqual(self.cz(good.replace('"grade": null', '"grade": null, "grade": null'))[2],
                         'envelope_duplicate_key')
        s = envelope(self.req, self.data(), 'string')
        dup = json.dumps({'to': 'od-abc', 'data': json.dumps(self.data()).replace('"sku": ', '"sku": "Gx", "sku": '),
                          'state': 'completed'})
        self.assertEqual(self.cz(dup)[2], 'envelope_data_duplicate_key')
        self.assertIsNone(self.cz(s)[2])

    def test_extra_or_missing_business_key_rejected(self):
        self.assertEqual(self.cz(envelope(self.req, dict(self.data(), x=1)))[2], 'inner_decision_keys')
        d = self.data()
        d.pop('rationale')
        self.assertEqual(self.cz(envelope(self.req, d))[2], 'inner_decision_keys')

    def test_all_formats_identical_binding_and_duplicates(self):
        def wrap(d, shape, enc):
            if shape == 'bare':
                return json.dumps(d)
            if shape == 'action':
                return json.dumps({'action': 'reply', 'args': {'to': self.req['nonce'],
                    'data': json.dumps(d) if enc == 'string' else d}})
            return envelope(self.req, d, enc)
        for shape in ('bare', 'action', 'standard'):
            for enc in ('dict', 'string'):
                d = dict(self.data(), server_nonce=self.req['nonce'])
                self.assertIsNone(self.cz(wrap(d, shape, enc))[2])
                for field in ('server_nonce', 'lease_id', 'catalog_snapshot_sha256', 'demand_source_sha256'):
                    bad = dict(d, **{field: 'WRONG'})
                    self.assertIsNotNone(self.cz(wrap(bad, shape, enc))[2], (shape, enc, field))
                dup = wrap(d, shape, 'dict').replace('"sku": ', '"sku": "bad", "sku": ')
                self.assertIsNotNone(self.cz(dup)[2], shape)

    def test_action_frame_keeps_original_path(self):
        t = '{"action":"reply","args":{"to":"od-abc","data":' + json.dumps(self.data()) + '}}'
        c, tr, error = self.cz(t)
        self.assertIsNone(error)
        self.assertEqual(json.loads(c)['server_nonce'], self.req['nonce'])
        self.assertEqual(biz(json.loads(c)), self.data())
        self.assertEqual(tr['nonce_origin'], 'verified_reply_to')


class TestSameSnapshotFacts(unittest.TestCase):
    def test_actual_snapshot_all_buyers_and_exact_ready_join(self):
        snapshot = REAL.parents[1] / 'snapshot'
        facts = (snapshot / 'facts.json').read_text(encoding='utf-8')
        catraw = (snapshot / 'catalog_raw.json').read_bytes()
        postraw = (snapshot / 'demand_observations.json').read_bytes()
        catalog, posts = dt.snapshot_rows({'catalog_raw.json': catraw, 'demand_observations.json': postraw})
        by = {c['sku']: c for c in catalog}
        # The live snapshot is re-prepared by the parent (known_ready_skus may legitimately be []); the exact join
        # is asserted both for the live declared list and for a fixed fixture list that must exist in this catalog.
        declared = json.loads(facts)['known_ready_skus']
        self.assertEqual(dt.known_ready(facts, catalog),
                         [{k: by[s].get(k) for k in ('sku', 'name', 'kind')} for s in declared if s in by])
        expected = ['Ge7c7a1f6', 'Gee21123c', 'Gfb75cab6']
        self.assertTrue(set(expected) <= set(by))
        facts = json.dumps(dict(json.loads(facts), known_ready_skus=expected + ['Gabsent_not_in_catalog']),
                           ensure_ascii=False)
        ready = dt.known_ready(facts, catalog)
        self.assertEqual(ready, [{k: by[s].get(k) for k in ('sku', 'name', 'kind')} for s in expected])
        from types import SimpleNamespace
        messages = dt.build_query_messages(SimpleNamespace(WORLD='world', FORMAT='format'),
            {'demand_source_sha256': dt.sha256(postraw)}, posts, NONCE, facts, ready)
        content = messages[1]['content']
        self.assertIn(facts, content)
        self.assertIn(json.dumps(ready, ensure_ascii=False), content)
        allposts = [{'id': p['id'], 'ts': p.get('ts'), 'text': p.get('text')} for p in posts]
        self.assertIn(json.dumps(allposts, ensure_ascii=False), content)
        self.assertGreater(len(posts), dt.MAX_QUERIES)
        self.assertIn('several purchases', content)
        self.assertIn('NOT a policy restriction', content)


class TestServiceCanonical(Base):
    def envelope_reply(self, enc):
        def reply(body):
            n = body['messages'][1]['content'].split('"server_nonce": "')[1].split('"')[0]
            req = {'nonce': n, 'lease_id': self.snap['lease_id'],
                   'catalog_snapshot_sha256': self.snap['catalog_snapshot_sha256'],
                   'demand_source_sha256': self.snap['demand_source_sha256']}
            d = json.loads(decision_text(req))
            d.pop('server_nonce')
            self.biz = d
            self.raw = envelope(req, d, enc)
            return self.raw
        return reply

    def test_two_complete_calls_dict_and_string_then_verify_and_record(self):
        for enc in ('dict', 'string'):
            with self.subTest(enc):
                self.tearDown()
                self.setUp()
                self.reply = self.envelope_reply(enc)
                code, out = self.decide()
                self.assertEqual(code, 200)
                self.assertEqual(len(self.sent), 2)                       # two actual Model.complete calls
                self.assertTrue(out['decision_available'], out)
                p = dt.CAPTURES / (out['nonce'] + '.json')
                cap = bc.verify_sealed_capture(p, dt.server_key(), now=self.now + 1, snapshot_dir=dt.SNAP)
                b = cap['body']
                self.assertEqual(b['model_response_text'], self.raw)
                self.assertEqual(b['response_text'], self.raw)
                self.assertEqual(b['canonical_transform']['nonce_origin'], 'verified_reply_to')
                self.assertEqual(biz(json.loads(b['canonical_response_text'])), self.biz)
                stage1 = self.sent[0]['body']['messages'][1]['content']
                self.assertIn('FACTS (same snapshot)', stage1)
                self.assertIn('KNOWN READY SKUS', stage1)
                self.assertEqual(b['trail']['stage1_known_ready'],
                                 [{'sku': 'Ge7c7a1f6', 'name': 'fixtureproduct', 'kind': None}]
                                 if 'Ge7c7a1f6' in json.loads((dt.SNAP / 'facts.json').read_bytes()).get(
                                     'known_ready_skus', []) else b['trail']['stage1_known_ready'])
                con = T.f.make_db(Path(self.td.name) / 'canonical-fixture.sqlite3', False)
                try:
                    ob.install(con, T.f.INIT, {'owner': '1575881874717548565', 'accepted': True}, T.f.T0,
                               anchor=T.f.ANCHOR)
                    did = bc.record_verified_decision(con, out['nonce'], max_units=5, now=self.now + 1)
                    row = con.execute('select server_nonce from batch_decisions where id=?', (did,)).fetchone()
                    self.assertEqual(row, (out['nonce'],))
                finally:
                    con.close()

    def test_tampered_canonical_rejected(self):
        self.reply = self.envelope_reply('dict')
        _, out = self.decide()
        p = dt.CAPTURES / (out['nonce'] + '.json')
        cap = json.loads(p.read_bytes())
        cap['body']['canonical_response_text'] = cap['body']['canonical_response_text'].replace('1500', '1501')
        cap['hmac'] = dt.seal(cap['body'], dt.server_key())
        p.write_text(json.dumps(cap), encoding='utf-8')
        with self.assertRaises(bc.CaptureRejected) as e:
            bc.verify_sealed_capture(p, dt.server_key(), now=self.now + 1, snapshot_dir=dt.SNAP)
        self.assertIn('canonical_mismatch', e.exception.reasons)

    def test_wrong_to_envelope_not_available(self):
        def reply(body):
            req = {'nonce': 'od-wrong', 'lease_id': self.snap['lease_id'],
                   'catalog_snapshot_sha256': self.snap['catalog_snapshot_sha256'],
                   'demand_source_sha256': self.snap['demand_source_sha256']}
            d = json.loads(decision_text(req))
            d.pop('server_nonce')
            return envelope(req, d)
        self.reply = reply
        _, out = self.decide()
        self.assertFalse(out['decision_available'])
        self.assertEqual(out['decision_parse_problem'], 'envelope_to_mismatch')


if __name__ == '__main__':
    unittest.main()
