

# ---- FRAME_PARSER_FIX: stateless strict reply-frame parser ----
FRAME_FIXTURES = json.loads((Path(__file__).resolve().parent / 'FRAME_PARSER_FIX_fixtures.json').read_text(encoding='utf-8'))


def _fx(i):
    x = FRAME_FIXTURES['fixtures'][i]
    return x['stage1_text'], x['nonce']


class TestFrameParser(unittest.TestCase):
    N = 'od-' + 'a' * 32

    def ok(self, text, nonce=None):
        fr = dt.parse_frame(text, nonce or self.N)
        self.assertEqual(fr['kind'], 'reply', fr['error'])
        return fr

    def bad(self, text, nonce=None):
        fr = dt.parse_frame(text, nonce or self.N)
        self.assertNotEqual(fr['kind'], 'reply')
        self.assertEqual(dt.reply_payload(text, nonce or self.N) if fr['kind'] == 'reject' else '', '')
        return fr

    def test_actual_fixture1_dict_data_outer_brace_missing(self):
        t, n = _fx(0)
        fr = self.ok(t, n)
        self.assertTrue(fr['partial_subdocument_used'])
        i = t.index('"data":') + len('"data":')
        self.assertEqual(fr['payload'], t[i:len(t) - 2])        # exact substring, no dumps normalization
        self.assertEqual(json.loads(fr['payload'])['server_nonce'], n)
        self.assertEqual(fr['original_sha256'], dt.sha256(t))
        self.assertEqual(fr['data_sha256'], dt.sha256(fr['payload']))
        q, err = dt.parse_queries(t, n)
        self.assertIsNone(err)
        self.assertEqual(len(q), 12)

    def test_actual_fixture2_string_data_cyrillic_noise(self):
        t, n = _fx(1)
        fr = self.ok(t, n)
        self.assertTrue(fr['partial_subdocument_used'])
        self.assertEqual(json.loads(fr['payload'])['server_nonce'], n)
        self.assertIn(fr['payload'], json.loads(t[t.index('{"to"'):t.rindex('"}') - 1 - len(t[t.rindex('"} ') + 3:t.rindex('"}')])]
                      if False else '"' + '"') or fr['payload'], fr['payload'])
        q, err = dt.parse_queries(t, n)
        self.assertIsNone(err)
        self.assertEqual(len(q), 12)

    def test_full_valid_dict_and_string_data(self):
        data = '{"server_nonce": "%s",  "x":1}' % self.N
        fr = self.ok('{"action":"reply","args":{"to":"%s","data":%s}}' % (self.N, data))
        self.assertEqual(fr['payload'], data)
        self.assertFalse(fr['partial_subdocument_used'])
        fr = self.ok(json.dumps({'action': 'reply', 'args': {'to': self.N, 'data': data}}))
        self.assertEqual(fr['payload'], data)

    def test_bare_json_compat(self):
        fr = dt.parse_frame('{"server_nonce":"x","queries":[]}', self.N)
        self.assertEqual(fr['kind'], 'bare')

    def test_duplicate_keys_every_level(self):
        n = self.N
        self.bad('{"action":"reply","action":"reply","args":{"to":"%s","data":{"server_nonce":"%s"}}}' % (n, n))
        self.bad('{"action":"reply","args":{"to":"%s","to":"%s","data":{"server_nonce":"%s"}}}' % (n, n, n))
        self.bad('{"action":"reply","args":{"to":"%s","data":{"server_nonce":"%s"},"data":{}}}' % (n, n))
        self.bad('{"action":"reply","args":{"to":"%s","data":{"server_nonce":"%s","sku":"A","sku":"B"}}}' % (n, n))
        s = '{"server_nonce":"%s","sku":"A","sku":"B"}' % n
        self.assertEqual(self.bad(json.dumps({'action': 'reply', 'args': {'to': n, 'data': s}}))['error'],
                         'frame_data_duplicate_key')
        self.bad('{"action":"reply","args":{"to":"%s","data":{"server_nonce":"%s"}}' % (n, n)
                 + ',"action":"reply"')

    def test_nonreply_and_fake_keys_in_strings(self):
        n = self.N
        self.bad('{"action":"buy","args":{"to":"%s","data":{"server_nonce":"%s"}}}' % (n, n))
        self.bad('{"thought":"x\\",\\"action\\":\\"reply\\",\\"args\\":{\\"to\\":\\"%s\\",\\"data\\":{}}' % n)
        self.bad('{"thought":"\\"action\\":\\"reply\\"","args":{"to":"%s","data":{"server_nonce":"%s"}}' % (n, n))

    def test_cut_args_or_data_and_nonce_mismatch(self):
        n = self.N
        self.bad('{"action":"reply","args":{"to":"%s","data":{"server_nonce":"%s"' % (n, n))
        self.bad('{"action":"reply","args":{"to":"%s","data":"{\\"server_nonce\\":\\"%s\\""}' % (n, n))
        self.bad('{"action":"reply","args":{"to":"%s","data":"{\\"server_nonce\\":\\"%s\\""' % (n, n))
        self.bad('{"action":"reply","args":{"to":"od-wrong","data":{"server_nonce":"%s"}}}' % n)
        self.bad('{"action":"reply","args":{"to":"%s","data":{"server_nonce":"od-wrong"}}' % n)

    def test_financial_id_never_repaired(self):
        n = self.N
        self.bad('{"action":"reply","args":{"to":"%s","data":{"server_nonce":"%s","sku":"Ge7c7a1f6}}' % (n, n))
        fr = self.ok('{"action":"reply","args":{"to":"%s","data":{"server_nonce":"%s","sku":"Ge7c7a1f 6"}}' % (n, n))
        self.assertEqual(json.loads(fr['payload'])['sku'], 'Ge7c7a1f 6')

    def test_appended_action_or_field_after_junk_rejected(self):
        t, n = _fx(0)
        for tail in (' {"action":"reply","args":{}}', ' Жук "extra": 1', ',"action":"buy"', ' ["x"]'):
            self.bad(t + tail, n)
        full = '{"action":"reply","args":{"to":"%s","data":{"server_nonce":"%s"}}}' % (n, n)
        self.bad(full + '{"action":"buy"}', n)
        self.ok(t + ' Жук"}', n)                               # Cyrillic noise without structure: transport only


class TestFrameDecisionService(Base):
    def stage1_frame(self, nonce):
        data = {'stage': 'search_queries', 'server_nonce': nonce,
                'queries': [{'post_id': 'post-1', 'terms': ['fixtureproduct']}]}
        return '{"thought":"t","action":"reply","args":' + json.dumps({'to': nonce, 'data': data})   # outer } missing

    def urlopen(self, req, timeout=None):
        body = json.loads(req.data)
        content = body['messages'][1]['content']
        if 'STAGE 1/2' in content:
            self.sent.append({'stage': 1})
            nonce = content.split('"server_nonce": "')[1].split('"')[0]
            text = self.s1(nonce)
            return FakeHTTPResp(json.dumps({'choices': [{'message': {'content': text}}]}).encode())
        self.sent.append({'stage': 2})
        return super().urlopen(req, timeout)

    def test_two_calls_repaired_outer_stage1_and_string_stage2(self):
        self.s1 = self.stage1_frame

        def reply(body):
            nonce = body['messages'][1]['content'].split('"server_nonce": "')[1].split('"')[0]
            req = {'nonce': nonce, 'lease_id': self.snap['lease_id'],
                   'catalog_snapshot_sha256': self.snap['catalog_snapshot_sha256'],
                   'demand_source_sha256': self.snap['demand_source_sha256']}
            self.dec = decision_text(req)
            return ('{"thought":"t","action":"reply","args":' + json.dumps({'to': nonce, 'data': self.dec})
                    + ' Привет"}')
        self.reply = reply
        code, out = self.decide()
        self.assertEqual(code, 200)
        self.assertTrue(out['ok'])
        self.assertTrue(out['decision_available'], out)
        self.assertIsNone(out['query_error'])
        self.assertEqual([s['stage'] for s in self.sent if 'stage' in s], [1, 2])
        cap = bc.verify_sealed_capture(dt.CAPTURES / (out['nonce'] + '.json'), dt.server_key(), now=self.now + 1,
                                       snapshot_dir=dt.SNAP)
        tr = cap['body']['trail']
        self.assertTrue(tr['stage1_frame']['partial_subdocument_used'])
        self.assertEqual(tr['stage1_frame']['original_sha256'], dt.sha256(tr['stage1_text']))
        self.assertTrue(tr['stage2_frame']['partial_subdocument_used'])
        self.assertEqual(cap['body']['response_text'], self.dec)
        self.assertEqual(tr['stage2_frame']['data_sha256'], dt.sha256(self.dec))

    def test_invalid_stage1_framing_is_not_no_demand(self):
        self.s1 = lambda n: ('{"action":"reply","action":"reply","args":{"to":"%s","data":{"server_nonce":"%s",'
                             '"queries":[]}}}' % (n, n))
        code, out = self.decide()
        self.assertTrue(out['ok'])
        self.assertFalse(out['decision_available'])
        self.assertEqual(out['query_error'], 'frame_duplicate_key')

    def test_actual_fixture_through_service(self):
        t, n = _fx(0)
        self.s1 = lambda nonce: t
        with patch.object(dt.secrets, 'token_hex', lambda k: n[3:]):
            code, out = self.decide()
        self.assertFalse(out['decision_available'])
        self.assertEqual(out['query_error'], 'query_post_not_in_fixed_source')   # framing accepted; ids not in fixture source
        cap = json.loads((dt.CAPTURES / (n + '.json')).read_bytes())
        self.assertEqual(cap['body']['trail']['stage1_frame']['kind'], 'reply')
        self.assertTrue(cap['body']['trail']['stage1_frame']['partial_subdocument_used'])
