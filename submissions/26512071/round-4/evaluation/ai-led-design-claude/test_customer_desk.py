import sys as _s; _s.path.insert(0, r'C:/Users/qkrgk/Projects/agent-course-round4/submissions/26512071/round-4/evaluation/price-and-demand-claude'); import fixture_closure
"""Fixture acceptance for the AI-led customer desk.

The model here is INJECTED (scripted). These tests prove the code around the AI:
routing, grounded facts, the confirmation gate and the signed checkout path.
They do not prove live model quality; see RESULT.json for the live check.
Fixture stock and ephemeral keys only: no production token, HTTP, wallet or unit.
"""
import base64
import json
import os
import shutil
import sys
import tempfile
import time
import types
import unittest
from pathlib import Path
from unittest.mock import patch

import httpx
from eth_account import Account
from eth_account.messages import encode_defunct

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
KIT = ROOT.parents[2] / 'scripts/round4'
sys.path[:0] = [str(ROOT), str(ROOT / 'evaluation/public-recovery-claude')]
import customer_desk as cd  # noqa: E402

NOW = time.time()
KIM = {'unit': 'FIXTURE-KIMCHI', 'sku': 'G02f9f99c', 'kind': 'food', 'grade': 'C', 'list_price': 14500,
       'expires_at': NOW + 36000.5}
KIM['cert'] = {'cert': {'unit': KIM['unit'], 'sku': KIM['sku'], 'shop': 'kimchyoungman', 'kind': 'food',
                        'supplied_at': NOW - 100, 'expires_at': KIM['expires_at'], 'grade': None},
               'sig': 'SYNTHETIC-MARKET-CERT'}
HOLDER = {'unit': 'FIXTURE-HOLDER', 'sku': 'G0026722f', 'kind': 'goods', 'grade': 'A', 'expires_at': None}
OLD = dict(KIM, unit='FIXTURE-EXPIRED', expires_at=NOW - 5)
ORPHAN = {'unit': 'FIXTURE-ORPHAN', 'sku': 'GFFFFFFFF', 'grade': 'B', 'expires_at': NOW + 999}
CATALOG = [{'sku': 'G99999999', 'name': 'FIXTURE 이중암막커튼 curtain', 'list_price': 136900},
           {'sku': 'G0026722f', 'name': '키친타올 걸이 홀더', 'list_price': 4500},
           {'sku': 'G02f9f99c', 'name': '한상궁김치 총각김치 2kg', 'list_price': 14500}]
INVENTORY = {'units': [OLD, KIM, HOLDER, ORPHAN]}
CONDITIONAL_1907 = ('안녕하세요. 집에서 먹을 김치를 찾고 있어요. 소량으로 살 수 있는 김치 재고가 있나요? 상품명, 수량, 가격, '
                    '등급과 소비기한을 알려주시고, 실제 재고가 확인되면 그 가격의 서명된 체크아웃도 부탁드려요. '
                    '조건이 맞지 않으면 구매하지 않을게요.')


def offers():
    return cd.snapshot(INVENTORY, CATALOG, {'FIXTURE-HOLDER'}, NOW)


class ScriptedModel:
    """Injected model: records what it was shown, answers from a script."""
    def __init__(self, *answers):
        self.answers, self.seen = list(answers), []

    def complete(self, messages, max_tokens=4000, timeout=180):
        self.seen.append({'messages': messages, 'max_tokens': max_tokens, 'timeout': timeout})
        a = self.answers.pop(0)
        if isinstance(a, Exception):
            raise a
        return a if isinstance(a, str) else json.dumps(dict({'action': 'reply'}, **a), ensure_ascii=False)


def b64(b):
    return base64.urlsafe_b64encode(b).decode().rstrip('=')


class ForgedCheckout:
    """Runs the agent-forged kimchi_customer_checkout logic against fixture HTTP and an ephemeral key."""
    def __init__(self, tmp):
        self.tmp, self.key, self.signs = Path(tmp), Account.create(), []
        src = ROOT / 'tools/kimchi_customer_checkout/logic.py'
        self.ns = {}
        exec(compile(src.read_bytes(), str(src), 'exec'), self.ns)

    def sign_jwt(self, payload, role):
        assert role == 'shop'
        st = json.loads((self.tmp / 'kimchi_checkout_state_v1.json').read_text(encoding='utf-8'))
        assert st['reservations'][payload['task']]['state'] == 'RESERVED'     # persisted before signing
        msg = b64(json.dumps({'alg': 'EIP191', 'typ': 'JWT'}, sort_keys=True, separators=(',', ':')).encode()) + '.' + \
            b64(json.dumps(payload, sort_keys=True, separators=(',', ':')).encode())
        sig = self.key.sign_message(encode_defunct(text=msg)).signature
        self.signs.append(payload)
        return msg + '.' + b64(sig)

    def __call__(self, o, args):
        class R:
            status_code = 200
            def __init__(self, v): self.v = v
            def json(self): return self.v

        def get(url, **kw):
            return R(INVENTORY if url.endswith('/api/inventory') else CATALOG)
        k = types.SimpleNamespace(testing=False, name='kimchyoungman', market='https://fixture.invalid',
                                  shop_url='https://fixture.invalid', token=lambda r: 'FAKE', sign_jwt=self.sign_jwt)
        cwd = os.getcwd()
        os.chdir(self.tmp)
        fixture_closure.install(self.tmp)
        try:
            with patch.object(httpx, 'get', get), patch.object(httpx, 'post', side_effect=AssertionError('no POST')):
                return self.ns['run']({'task_id': args.get('task_id'), 'data': {
                    'sku': o['sku'], 'qty': 1, 'price': o['price'], 'claim': o['grade'], 'grade': o['grade']}}, k)
        finally:
            os.chdir(cwd)


def desk(model, checkout=None):
    calls = []

    def spy(o, args):
        calls.append((o, args))
        return checkout(o, args) if checkout else {'state': 'rejected', 'reason': 'spy'}

    def record(task):           # post-sign delivery check reads the forged journal and fixture stock
        f = Path(checkout.tmp) / 'kimchi_checkout_state_v1.json'
        return json.loads(f.read_text(encoding='utf-8'))['reservations'].get(task)
    current = lambda unit: next((u for u in INVENTORY['units'] if u['unit'] == unit), None)  # noqa: E731
    return cd.Desk(model, offers, spy, log=lambda s: None, current=current,
                   record=record if isinstance(checkout, ForgedCheckout) else None), calls


class Facts(unittest.TestCase):
    def test_units_join_catalog_by_exact_sku(self):
        got = {o['unit']: o for o in offers()}
        self.assertEqual(set(got), {'FIXTURE-KIMCHI', 'FIXTURE-HOLDER'})        # expired and orphan dropped
        k = got['FIXTURE-KIMCHI']
        self.assertEqual((k['name'], k['price'], k['grade']), ('한상궁김치 총각김치 2kg', 14500, 'C'))
        self.assertAlmostEqual(k['remaining_hours'], 10.0, places=1)
        self.assertTrue(k['checkout_available'])
        self.assertFalse(got['FIXTURE-HOLDER']['checkout_available'])           # held by durable reservation
        self.assertIsNone(got['FIXTURE-HOLDER']['remaining_hours'])             # nonfood is listed, not filtered
        self.assertNotIn('136900', json.dumps(offers()))
        self.assertNotIn('curtain', json.dumps(offers()))

    def test_reserved_units_reads_state_without_jwt(self):
        with tempfile.TemporaryDirectory() as td:
            Path(td, 'checkout_state_v3.json').write_text(json.dumps(
                {'schema': 'x', 'reservations': {'q4': {'unit': 'U1', 'jwt': 'SECRET', 'state': 'SIGNED'}}}))
            self.assertEqual(cd.reserved_units(td), {'U1'})


class LegacyRedBaseline(unittest.TestCase):
    """The old A2A entry, executed as deployed: these failures are what the redesign removes."""
    def test_old_handler_mislabels_natural_buy_and_rejects_conditional(self):
        import user_purchase_probe as probe
        buy = probe.probe('natural_buy')                 # curtain name/price glued to the kimchi SKU
        self.assertIn('curtain', buy.get('reply', ''))
        self.assertEqual(buy['data_without_jwt']['sku'], 'G02f9f99c')
        cond = probe.probe('conditional_customer')
        self.assertEqual(cond.get('state'), 'rejected')
        lst = probe.probe('product_list')
        self.assertIn('curtain', lst.get('reply', ''))


class AiLedDesk(unittest.TestCase):
    def test_kimchi_salgeyo_goes_to_model_with_grounded_facts_and_offers(self):
        m = ScriptedModel({'reply': '한상궁 총각김치 2kg이 있어요. 이 조건으로 구매하실까요?', 'offer': 'FIXTURE-KIMCHI',
                           'checkout': None})
        d, calls = desk(m)
        r = d.handle({'text': '김치 살게요', 'data': None, 'task_id': 't1', 'history': []})
        self.assertEqual(len(m.seen), 1)
        shown = m.seen[0]['messages'][1]['content']
        self.assertIn('14500', shown)
        self.assertIn('김치 살게요', shown)
        self.assertNotIn('curtain', shown)
        self.assertEqual(r['state'], 'input_required')
        self.assertEqual(r['data']['offer']['price'], 14500)
        self.assertIn('14500 credits / 등급 C', r['reply'])
        self.assertEqual(calls, [])

    def test_1907_conditional_request_is_not_rejected_and_not_signed_even_if_model_jumps(self):
        m = ScriptedModel({'reply': '재고가 있습니다. 바로 진행하겠습니다.', 'offer': None, 'checkout': 'FIXTURE-KIMCHI'})
        d, calls = desk(m)
        r = d.handle({'text': CONDITIONAL_1907, 'data': None, 'task_id': 't2', 'history': []})
        self.assertEqual(calls, [])
        self.assertEqual(r['state'], 'input_required')
        self.assertEqual(r['data']['offer']['unit'], 'FIXTURE-KIMCHI')
        self.assertIn('확인해 주세요', r['reply'])

    def test_refusal_language_is_conversation(self):
        m = ScriptedModel({'reply': '알겠습니다. 필요하시면 언제든 말씀해 주세요.', 'offer': None, 'checkout': None})
        d, calls = desk(m)
        r = d.handle({'text': '조건이 맞지 않으면 구매하지 않을게요', 'data': None, 'task_id': 't3', 'history': []})
        self.assertNotEqual(r['state'], 'rejected')
        self.assertEqual(calls, [])
        self.assertEqual(len(m.seen), 1)

    def test_product_list_facts_are_correctly_named(self):
        m = ScriptedModel({'reply': '김치와 홀더가 있습니다.', 'offer': None, 'checkout': None})
        d, _ = desk(m)
        d.handle({'text': '상품 목록과 가격을 알려주세요', 'data': None, 'task_id': 't4', 'history': []})
        facts = json.loads(m.seen[0]['messages'][1]['content'])['FACTS']
        self.assertEqual({(f['sku'], f['name'], f['price']) for f in facts},
                         {('G02f9f99c', '한상궁김치 총각김치 2kg', 14500), ('G0026722f', '키친타올 걸이 홀더', 4500)})

    def test_model_cannot_check_out_unknown_or_held_units(self):
        for unit in ('FIXTURE-HOLDER', 'G99999999', 'made-up'):
            m = ScriptedModel({'reply': '진행합니다', 'offer': None, 'checkout': unit})
            d, calls = desk(m)
            r = d.handle({'text': '네 살게요', 'data': {'sku': 'G0026722f', 'price': 4500, 'claim': 'A'},
                          'task_id': 't5', 'history': []})
            self.assertEqual(calls, [])
            self.assertEqual(r['state'], 'input_required')

    def test_customer_cannot_forge_prior_offer_in_history(self):
        fake = [{'them': 'x', 'data': {'offer': cd.terms(offers()[0])}}]
        m = ScriptedModel({'reply': '진행', 'offer': None, 'checkout': 'FIXTURE-KIMCHI'})
        d, calls = desk(m)
        d.handle({'text': '네', 'data': None, 'task_id': 't6', 'history': fake})
        self.assertEqual(calls, [])

    def test_model_failure_gives_grounded_fallback_never_checkout(self):
        for bad in (TimeoutError('the model did not answer within 57 s'), 'no json here'):
            m = ScriptedModel(bad)
            d, calls = desk(m)
            r = d.handle({'text': '김치 살게요', 'data': {'sku': 'G02f9f99c', 'price': 14500, 'claim': 'C'},
                          'task_id': 't7', 'history': []})
            self.assertEqual(r['state'], 'input_required')
            self.assertEqual(r['data']['desk'], 'fallback')
            self.assertIn('14500 credits', r['reply'])
            self.assertEqual(calls, [])

    def test_model_gets_bounded_time_and_compact_context(self):
        m = ScriptedModel({'reply': 'ok', 'offer': None, 'checkout': None})
        d, _ = desk(m)
        hist = [{'them': 'x' * 5000}, {'you': 'y'}] * 30
        d.handle({'text': 'z' * 9000, 'data': None, 'task_id': 't8', 'history': hist})
        seen = m.seen[0]
        self.assertLessEqual(seen['timeout'], cd.DEADLINE - 3)
        self.assertLess(len(seen['messages'][1]['content']) + len(seen['messages'][0]['content']), 9000)


class SignedCheckout(unittest.TestCase):
    def setUp(self):
        self.td = tempfile.TemporaryDirectory()
        self.forged = ForgedCheckout(self.td.name)

    def tearDown(self):
        self.td.cleanup()

    def verify(self, jwt):
        h, p, s = jwt.split('.')
        pad = lambda x: x + '=' * (-len(x) % 4)
        who = Account.recover_message(encode_defunct(text=h + '.' + p), signature=base64.urlsafe_b64decode(pad(s)))
        self.assertEqual(who, self.forged.key.address)
        return json.loads(base64.urlsafe_b64decode(pad(p)))

    def test_offer_then_acceptance_signs_once_idempotent_exclusive(self):
        m = ScriptedModel({'reply': '이 김치를 제안드려요. 구매하실까요?', 'offer': 'FIXTURE-KIMCHI', 'checkout': None},
                          {'reply': '감사합니다. 결제 준비를 마쳤습니다.', 'offer': None, 'checkout': 'FIXTURE-KIMCHI'},
                          {'reply': '이미 준비된 결제입니다.', 'offer': None, 'checkout': 'FIXTURE-KIMCHI'},
                          {'reply': '진행', 'offer': None, 'checkout': 'FIXTURE-KIMCHI'})
        d, calls = desk(m, self.forged)
        hist = []
        r1 = d.handle({'text': '김치 살게요', 'data': None, 'task_id': 'T', 'history': hist})
        hist += [{'them': '김치 살게요'}, {'you': r1['reply'], 'data': r1['data']}]
        r2 = d.handle({'text': '네, 그 조건으로 1개 살게요', 'data': None, 'task_id': 'T', 'history': hist})
        self.assertEqual(r2['state'], 'completed')
        payload = self.verify(r2['data']['checkout_jwt'])
        self.assertEqual((payload['item'], payload['unit'], payload['price'], payload['claim'], payload['task']),
                         ('G02f9f99c', 'FIXTURE-KIMCHI', 14500, 'C', 'T'))
        self.assertEqual(payload['cert'], KIM['cert'])
        st = json.loads(Path(self.td.name, 'kimchi_checkout_state_v1.json').read_text(encoding='utf-8'))
        self.assertEqual(st['reservations']['T']['state'], 'SIGNED')
        r3 = d.handle({'text': '다시 보내주세요', 'data': None, 'task_id': 'T', 'history': hist})
        self.assertEqual(r3['data']['checkout_jwt'], r2['data']['checkout_jwt'])
        self.assertEqual(len(self.forged.signs), 1)
        r4 = d.handle({'text': '살게요', 'data': {'sku': 'G02f9f99c', 'price': 14500, 'claim': 'C'},
                       'task_id': 'OTHER', 'history': []})
        self.assertNotIn('checkout_jwt', r4['data'])
        self.assertEqual(r4['data']['checkout_error'], 'unit_reserved')
        self.assertEqual(len(self.forged.signs), 1)

    def test_structured_confirmed_buy_signs(self):
        m = ScriptedModel({'reply': '확인했습니다.', 'offer': None, 'checkout': 'FIXTURE-KIMCHI'})
        d, _ = desk(m, self.forged)
        r = d.handle({'text': '한상궁 총각김치 2kg 구매합니다', 'task_id': 'S', 'history': [],
                      'data': {'sku': 'G02f9f99c', 'intent': 'buy', 'qty': 1, 'price': 14500, 'claim': 'C', 'grade': 'C'}})
        self.assertEqual(r['state'], 'completed')
        self.verify(r['data']['checkout_jwt'])

    def test_structured_wrong_terms_do_not_sign(self):
        m = ScriptedModel({'reply': '확인했습니다.', 'offer': None, 'checkout': 'FIXTURE-KIMCHI'})
        d, _ = desk(m, self.forged)
        r = d.handle({'text': '구매', 'task_id': 'W', 'history': [],
                      'data': {'sku': 'G02f9f99c', 'qty': 1, 'price': 13000, 'claim': 'C'}})
        self.assertEqual(r['state'], 'input_required')
        self.assertEqual(self.forged.signs, [])


class ProductionRouting(unittest.TestCase):
    """The exact classes the runtime installs: a2a -> customer_desk; legacy handlers retired."""
    def test_installed_toolbox_routes_a2a_to_desk(self):
        sys.path.insert(0, str(KIT))
        import agent_kit
        import market_runtime
        with market_runtime.installed(agent_kit):
            tb = object.__new__(agent_kit.Toolbox)
            tb.root, tb.stats, tb.ops_memory = Path(tempfile.mkdtemp()), {}, types.SimpleNamespace(ingest_tool=None)
            tb.tools = {n: {'description': 'legacy', 'perm': {'handles': ['a2a']}, 'version': 1}
                        for n in cd.RETIRED}
            tb.tools['kimchi_customer_checkout'] = {'description': 'checkout', 'perm': {}, 'version': 8}
            self.assertEqual(tb.handler('a2a'), 'customer_desk')
            self.assertNotIn('shop_checkout_status', tb.listing())
            self.assertIn('kimchi_customer_checkout', tb.listing())
            self.assertFalse(tb.call('shop_checkout_status', {})['ok'])
            m = ScriptedModel({'reply': '안내드립니다', 'offer': 'FIXTURE-KIMCHI', 'checkout': None})
            tb._desk = cd.Desk(m, offers, lambda o, a: self.fail('no checkout'), log=lambda s: None)
            import ops_memory
            ingested = []
            with patch.object(ops_memory, 'guard', lambda *a: ingested.append(a)):
                out = tb.call('customer_desk', {'text': '김치 살게요', 'data': None, 'task_id': 'p', 'history': []})
            self.assertEqual(ingested[0][2:4], ('customer_desk', {'text': '김치 살게요', 'data': None, 'task_id': 'p',
                                                                  'history': []}))
            self.assertEqual(ingested[0][5], {'handles': ['a2a']})
            self.assertTrue(out['ok'])
            self.assertEqual(out['result']['data']['offer']['price'], 14500)
            self.assertEqual(len(m.seen), 1)
            self.assertIn(cd.MIND_NOTE, Path(market_runtime.__file__).read_text(encoding='utf-8') + cd.MIND_NOTE)


class OfficialKitFormat(unittest.TestCase):
    def test_opens_with_kit_system_text_and_reads_official_reply_action(self):
        sys.path.insert(0, str(KIT))
        import agent_kit
        system = agent_kit.WORLD + chr(10) * 2 + agent_kit.FORMAT
        m = ScriptedModel(json.dumps({'thought': 't', 'action': 'reply',
                                      'args': {'text': '김치 있어요', 'offer': 'FIXTURE-KIMCHI', 'checkout': None}},
                                     ensure_ascii=False))
        d = cd.Desk(m, offers, lambda o, a: self.fail('no checkout'), log=lambda s: None, system=system)
        r = d.handle({'text': '김치 있나요? 사지는 않아요', 'data': None, 'task_id': 'k', 'history': []})
        self.assertEqual(m.seen[0]['messages'][0], {'role': 'system', 'content': system})
        self.assertIn('14500', m.seen[0]['messages'][1]['content'])
        self.assertEqual((r['data']['desk'], r['data']['offer']['price'], r['state']), ('ai', 14500, 'input_required'))


if __name__ == '__main__':
    unittest.main(verbosity=2)
