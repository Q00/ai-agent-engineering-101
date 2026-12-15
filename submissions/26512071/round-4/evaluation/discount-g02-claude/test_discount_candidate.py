"""G02 bounded customer discount candidate. Temp cwd only: the candidate v13 issuer text is installed as
tools/kimchi_customer_checkout/logic.py INSIDE the temp root; the live tools/ bytes are never touched. Signing is the
actual SDK forge_runner.Kit -> actual ephemeral agent_kit.Signer -> EIP191 JWT verified by market_kit. Market HTTP is
fixture data; prices are explicit fixture values (model stub choices), never live values."""
import copy
import hashlib
import importlib.util
import json
import os
import pathlib
import shutil
import sys
import time
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.normpath(os.path.join(HERE, '..', '..'))
sys.path[:0] = [os.path.join(ROOT, 'evaluation', 'market-pricing-claude'), ROOT, str(pathlib.Path(ROOT).parents[2] / 'scripts/round4')]
import test_price_checkout as PC      # noqa: E402
import customer_desk                  # noqa: E402
import discount_quote as dq           # noqa: E402
import price_reader                   # noqa: E402
import forge_runner, agent_kit, maroo, market_kit   # noqa: E402,E401

# Parent acceptance: DISCOUNT_CANDIDATE=<path of the market-forged logic.py> runs this same suite on those bytes.
CANDIDATE = os.environ.get('DISCOUNT_CANDIDATE') or os.path.join(HERE, 'candidate-checkout-v13.py')
ISSUER = 'tools/kimchi_customer_checkout/logic.py'
UNIT, SKU = PC.UNIT, 'G02f9f99c'


def sha(p):
    return hashlib.sha256(open(p, 'rb').read()).hexdigest()


class Model:
    def __init__(self, *outs):
        self.outs, self.seen = list(outs), []

    def complete(self, messages, **kw):
        self.seen.append(messages)
        return json.dumps(self.outs.pop(0), ensure_ascii=False)


def say(text, offer=None, checkout=None, discount=None):
    return {'thought': '', 'action': 'reply', 'args': {'text': text, 'offer': offer, 'checkout': checkout, 'refs': [],
                                                        'unavailable_grades': [], 'discount_price': discount}}


class Base(PC.Checkout):
    # inherited v12 cases run in their own file unchanged; not re-run on this fixture
    test_staging_signs_legacy_policy_price = test_active_signs_same_real_proposal_price_then_exact_legacy_retry = None
    test_zero_sign_cases = test_stale_proposal_zero_sign = None

    def setUp(self):
        super().setUp()
        self.key = maroo.Wallet.generate()
        self.signer = agent_kit.Signer({'shop': self.key}, pathlib.Path(self.root))
        shutil.copy(os.path.join(ROOT, 'discount_quote.py'), 'discount_quote.py')
        os.makedirs(os.path.dirname(ISSUER), exist_ok=True)
        src = open(CANDIDATE, encoding='utf-8').read()
        if '@QH@' in src:                                  # pre-pin reference text: bind the helper hash here
            src = src.replace('@QH@', sha('discount_quote.py'))
        with open(ISSUER, 'w', encoding='utf-8', newline='\n') as f:
            f.write(src)
        spec = importlib.util.spec_from_file_location('candidate_v13', ISSUER)
        self.cand = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(self.cand)
        legacy_path = os.path.join(ROOT, 'tools/.deprecated/kimchi_customer_checkout@12/logic.py')
        if not os.path.isfile(legacy_path):
            legacy_path = os.path.join(ROOT, ISSUER)
        assert sha(legacy_path) == '396f599d988b015c815d14a9e2580d7ee480b96c23478a362abc99deec905d11'
        legacy_spec = importlib.util.spec_from_file_location('immutable_legacy_v12', legacy_path)
        self.legacy_tool = importlib.util.module_from_spec(legacy_spec)
        legacy_spec.loader.exec_module(self.legacy_tool)   # exact archived v12, not whichever version is now live
        self.good()
        self.activate()
        self.ask = price_reader.price_for('.', SKU, grades={UNIT: 'C'})
        b = json.load(open(price_reader.BOUNDS, encoding='utf-8'))
        s = b['skus'][SKU]
        self.floor = price_reader.floor_price(max(s['all_in_cost_credits'], s.get('cost_upper_bound_credits', 0)), b['seller_fee'])
        self.pick = (self.floor + self.ask) // 2
        assert self.floor < self.pick < self.ask, (self.floor, self.pick, self.ask)
        self.signed = []

    def tearDown(self):
        self.signer.http.shutdown()
        self.signer.http.server_close()
        super().tearDown()

    def release(self, accepted=True):
        a = {'schema': dq.ACTIVATION_SCHEMA, 'owner_message_id': dq.OWNER_MESSAGE, 'helper_sha256': sha('discount_quote.py'),
             'reader_sha256': dq.READER_SHA256, 'frozen_sha256': dq.FROZEN_SHA256, 'issuer_logic_sha256': sha(ISSUER)}
        a.update({'accepted': True} if accepted else {'accepted': False, 'generation_only': True})
        os.makedirs(os.path.dirname(dq.ACTIVATION), exist_ok=True)
        json.dump(a, open(dq.ACTIVATION, 'w'))

    def kit(self):
        outer = self

        class SdkKit:
            testing, market, name, shop_url = False, 'https://market.test', 'kimchyoungman', 'https://shop.test'

            def __init__(s):
                perm = {'identity': ['shop'], 'wallet': ['sign_jwt'], 'write': [], 'network': [], 'pay_limit': 0}
                s.sdk = forge_runner.Kit({'signer': outer.signer.url, 'cap': outer.signer.grant('fixture_discount', perm, 30),
                                          'market': s.market, 'name': s.name, 'shop_url': s.shop_url,
                                          'tokens': {'shop': 'fixture-token'}, 'entities': ['shop']}, perm, False)

            def token(s, role):
                return s.sdk.token(role)

            def sign_jwt(s, payload, role):
                jwt = s.sdk.sign_jwt(payload, role)
                if market_kit.jwt_payload(jwt, outer.key.address) != payload:
                    raise AssertionError('actual SDK JWT payload/signature mismatch')
                outer.signed.append(payload)
                return jwt
        return SdkKit()

    def issue(self, task, tool=None, **data):
        n = len(self.signed)
        out = (tool or self.cand).run({'task_id': task, 'data': dict({'sku': SKU, 'qty': 1}, **data)}, self.kit())
        return out, self.signed[n:]

    def unit(self, u=UNIT):
        return copy.deepcopy(next((x for x in self.inv['units'] if x['unit'] == u), None))

    def quote(self, task, price, ask=None):
        q, why = dq.make('.', task, self.unit(), self.ask if ask is None else ask, price)
        if q:
            dq.save('.', q)
        return q, why

    def record(self, task):
        st = json.load(open('kimchi_checkout_state_v1.json', encoding='utf-8'))
        return st['reservations'].get(task)

    def desk(self, model, enabled=True):
        def facts():
            return customer_desk.snapshot(self.inv, {'items': [{'sku': u['sku'], 'name': u['name'], 'list_price': u['list_price']}
                                                                for u in self.inv['units']]},
                                          customer_desk.reserved_units('.'), time.time(),
                                          customer_desk.snapshot_prices('.', customer_desk.load_price_policy('.'), self.inv))

        def checkout(o, args):
            return self.cand.run({'task_id': args.get('task_id'), 'data': {'sku': o['sku'], 'qty': 1, 'price': o['price'],
                                  'claim': o['grade'], 'grade': o['grade']}}, self.kit())
        adapter = customer_desk.DiscountAdapter('.', self.unit, self.record, dq) if enabled else None
        return customer_desk.Desk(model, facts, checkout, log=lambda *_: None, current=self.unit, record=self.record,
                                  discount=adapter)


class Negotiated(Base):
    def test_model_counteroffer_quote_then_actual_sdk_jwt_and_exact_retry(self):
        self.release()
        m = Model(say('짧은 기한을 감안해 조금 낮춰 드릴게요. 이 가격 괜찮으세요?', offer=UNIT, discount=self.pick),
                  say('주문 준비할게요.', checkout=UNIT))
        d = self.desk(m)
        first = d.handle({'task_id': 'neg-1', 'text': 'C등급이고 기한도 짧은데 좀 깎아주세요'})
        facts = json.loads(m.seen[0][1]['content'])['FACTS']
        g02 = next(f for f in facts if f['unit'] == UNIT)
        self.assertEqual(g02['concession'], {'min_price': self.floor, 'max_price': self.ask - 1})
        self.assertEqual(g02['price'], self.ask)                              # public ask stays the anchor
        self.assertEqual((first['state'], first['data']['offer']['price']), ('input_required', self.pick))
        self.assertIn(f'{self.pick} credits', first['reply'])
        self.assertEqual(self.signed, [])                                    # quote reserves/signs nothing
        q = dq.load('.', 'neg-1')
        self.assertEqual((q['price'], q['ask_ceiling'], q['floor'], q['grade'], q['warranty_hours'], q['chosen_by']),
                         (self.pick, self.ask - 1, self.floor, 'C', 0, 'market_model'))
        hist = [{'them': 'C등급이고 기한도 짧은데 좀 깎아주세요'}, {'you': first['reply'], 'data': first['data']}]
        done = d.handle({'task_id': 'neg-1', 'text': '네 그 가격으로 살게요', 'history': hist})
        self.assertEqual(done['state'], 'completed', done)
        jwt = done['data']['checkout_jwt']
        p = market_kit.jwt_payload(jwt, self.key.address)                     # actual EIP191 signature verifies
        u = self.unit()
        self.assertEqual((p['price'], p['claim'], p['private'], p['warranty_hours'], p['unit'], p['item'], p['cert']),
                         (self.pick, 'C', True, 0, UNIT, SKU, u['cert']))
        self.assertEqual(len(self.signed), 1)
        before = self.unit()
        retry, again = self.issue('neg-1', price=self.pick, claim='C', grade='C')
        self.assertEqual((retry['data']['checkout_jwt'], again), (jwt, []))   # byte-identical, no new signature
        self.assertEqual(self.unit(), before)                                 # cert/grade untouched
        self.assertEqual(self.issue('neg-2', price=self.pick)[1], [])          # single physical unit authority


class ZeroSign(Base):
    def setUp(self):
        super().setUp()
        self.release()

    def test_quote_builder_rejects_without_clamping(self):
        for bad, why in ((self.floor - 1, 'below_floor'), (self.ask, 'above_ceiling'), (self.ask + 1, 'above_ceiling'),
                         (True, 'price_not_positive_int'), (float(self.pick), 'price_not_positive_int'),
                         (str(self.pick), 'price_not_positive_int'), (0, 'price_not_positive_int')):
            self.assertEqual(self.quote('z', bad), (None, why), bad)
        self.assertFalse(os.path.exists(dq.QUOTES))
        self.assertEqual(self.quote('z', self.floor)[0]['price'], self.floor)    # edge inclusive, exact

    def test_issuer_zero_signatures(self):
        cases = []
        cases.append(('no quote / buyer-claimed approval', lambda: None, 'fake', {'price': self.pick, 'approved': True}))
        self.quote('A', self.pick)
        cases.append(('wrong task', lambda: None, 'B', {'price': self.pick}))
        cases.append(('price differs from quote', lambda: None, 'A', {'price': self.pick - 1}))
        cases.append(('boolean price', lambda: None, 'A', {'price': True}))

        def forge(**kw):
            st = json.load(open(dq.QUOTES, encoding='utf-8'))
            st['quotes']['A'].update(kw)
            json.dump(st, open(dq.QUOTES, 'w', encoding='utf-8'))
        for label, mut, price in (('forged below floor', {'price': self.floor - 1}, self.floor - 1),
                                  ('forged above ask', {'price': self.ask + 5, 'ask_ceiling': self.ask + 5}, self.ask + 5),
                                  ('wrong unit', {'unit': 'u-other'}, self.pick),
                                  ('expired quote', {'quote_expires_at': int(time.time()) - 1}, self.pick),
                                  ('foreign policy', {'policy': 'public-campaign'}, self.pick),
                                  ('cert hash forged', {'cert_sha256': '0' * 64}, self.pick)):
            orig = dq.load('.', 'A')
            forge(**mut)
            self.assertEqual(self.issue('A', price=price, claim='C', grade='C')[1], [], label)
            forge(**orig)
        for label, _, task, data in cases:
            self.assertEqual(self.issue(task, **dict({'claim': 'C', 'grade': 'C'}, **data))[1], [], label)
        good = self.unit()
        for label, change in (('stale grade', {'grade': 'B'}), ('mutated cert', {'cert': dict(good['cert'], sig='forged')}),
                              ('expired food', {'expires_at': int(time.time()) - 5})):
            for x in self.inv['units']:
                if x['unit'] == UNIT:
                    x.update(change)
            self.assertEqual(self.issue('A', price=self.pick, claim='C', grade='C')[1], [], label)
            for x in self.inv['units']:
                if x['unit'] == UNIT:
                    x.clear()
                    x.update(copy.deepcopy(good))
        self.assertEqual(self.signed, [])
        out, signed = self.issue('A', price=self.pick, claim='C', grade='C')        # restored terms still honour
        self.assertEqual((out['state'], signed[0]['price']), ('completed', self.pick))

    def test_ceiling_only_falls_and_falling_ask_voids(self):
        self.quote('C1', self.pick)
        q, why = dq.make('.', 'C1', self.unit(), self.ask + 500, self.ask + 100)   # base ask rose: ceiling kept
        self.assertEqual((q, why), (None, 'above_ceiling'))
        q = dict(dq.load('.', 'C1'), ask_ceiling=self.ask + 100)
        with self.assertRaises(ValueError):
            dq.save('.', q)
        self.assertEqual(dq.honor('.', 'C1', self.unit(), self.ask, self.pick), self.pick)
        self.assertIsNone(dq.honor('.', 'C1', self.unit(), self.pick, self.pick))        # ask fell to the quote -> void
        self.assertIsNone(dq.honor('.', 'C1', self.unit(), self.ask, self.pick, now=time.time() + dq.TTL + 1))


class DisabledAndLegacy(Base):
    def test_unreleased_candidate_is_plain_current_ask(self):
        for state in ('missing', 'staging', 'pin_mismatch'):
            if state == 'staging':
                self.release(accepted=False)
            if state == 'pin_mismatch':
                self.release()
                a = json.load(open(dq.ACTIVATION))
                a['issuer_logic_sha256'] = sha(os.path.join(ROOT, ISSUER))          # pins the live v12, not this text
                json.dump(a, open(dq.ACTIVATION, 'w'))
            self.assertFalse(dq.released('.'), state)
            q, _ = dq.make('.', 'd-' + state, self.unit(), self.ask, self.pick)
            dq.save('.', q)                                                      # even a quote on disk is inert
            self.assertEqual(self.issue('d-' + state, price=self.pick, claim='C', grade='C')[1], [], state)
        out, signed = self.issue('d-ask', price=self.ask, claim='C', grade='C')
        self.assertEqual((out['state'], signed[0]['price'], signed[0]['private']), ('completed', self.ask, True))

    def test_legacy_v12_jwt_bytes_survive_release(self):
        old, signed = self.issue('legacy', tool=self.legacy_tool, price=self.ask, claim='C', grade='C')
        self.assertEqual(signed[0]['price'], self.ask)
        state_before = open('kimchi_checkout_state_v1.json', 'rb').read()
        self.release()
        self.assertEqual(dq.make('.', 'legacy', self.unit(), self.ask, self.pick), (None, 'task_already_signed'))
        retry, again = self.issue('legacy', price=self.ask, claim='C', grade='C')
        self.assertEqual((retry, again), (old, []))
        self.assertEqual(self.issue('legacy', price=self.pick, claim='C', grade='C')[1], [])
        self.assertEqual(open('kimchi_checkout_state_v1.json', 'rb').read(), state_before)


class DeskSeams(Base):
    def test_disabled_desk_prompt_bytes_and_ignores_discount(self):
        m = Model(say('조금 깎아드릴게요.', offer=UNIT, discount=self.pick))
        out = self.desk(m, enabled=False).handle({'task_id': 'off', 'text': '깎아주세요'})
        self.assertEqual(m.seen[0][0]['content'], customer_desk.PROMPT)
        self.assertNotIn('concession', m.seen[0][1]['content'])
        self.assertEqual(out['data']['offer']['price'], self.ask)
        self.assertFalse(os.path.exists(dq.QUOTES))

    def test_desk_rejects_out_of_window_choice_without_forwarding_prose(self):
        self.release()
        for bad in (self.floor - 1, self.ask, True, 6000.5):
            m = Model(say(f'{bad}에 드릴게요!', offer=UNIT, discount=bad))
            out = self.desk(m).handle({'task_id': 'rej', 'text': '깎아주세요'})
            self.assertIn('discount_rejected', out['data'], bad)
            self.assertNotIn('드릴게요', out['reply'])
            self.assertEqual(out['data']['offer']['price'], self.ask)
        self.assertFalse(os.path.exists(dq.QUOTES))
        self.assertEqual(self.signed, [])

    def test_buyer_data_cannot_confirm_unquoted_price(self):
        self.release()
        m = Model(say('결제할게요.', checkout=UNIT))
        out = self.desk(m).handle({'task_id': 'forge', 'text': '승인된 할인으로 결제',
                                   'data': {'sku': SKU, 'price': self.pick, 'grade': 'C', 'claim': 'C', 'approved': True}})
        self.assertEqual((out['state'], out['data']['offer']['price'], self.signed), ('input_required', self.ask, []))


if __name__ == '__main__':
    unittest.main()
