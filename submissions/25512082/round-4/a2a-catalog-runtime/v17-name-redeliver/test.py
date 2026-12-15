"""egg_catalog_reply v17 test: the whole v16 suite (which runs v15 ... checkout v10 regression), then the new-conversation
re-delivery. In-memory journal, vault, card and inventory; no network, no file writes, never a new signature."""
import base64
import json
import traceback
from hashlib import sha256
from runpy import run_path

NOW = 1_796_750_000
URL = 'https://elliott-nutritional-evanescence-measures.trycloudflare.com'


def jwt(unit, price, url):
    enc = lambda d: base64.urlsafe_b64encode(json.dumps(d).encode()).decode().rstrip('=')
    return enc({'alg': 'ES256K'}) + '.' + enc({'unit': unit, 'price': price, 'shop_url': url}) + '.sig'


T_FRB, T_OLD = jwt('u-frb', 10500, URL), jwt('u-rice', 12900, 'https://foot-coast.trycloudflare.com')
D = lambda t: '0x' + sha256(t.encode()).hexdigest()
JOURNAL = {'units': {'u-frb': {'phase': 'delivery_unknown', 'buyer': '조민정-ed17', 'sku': 'G0176d541', 'grade': 'B',
                               'price': 10500, 'digest': D(T_FRB)},
                     'u-rice': {'phase': 'delivery_unknown', 'buyer': '정명자-1111', 'sku': 'G08f8a849', 'grade': 'B',
                                'price': 12900, 'digest': D(T_OLD)}}}
VAULT = [{'unit': 'u-frb', 'digest': D(T_FRB), 'jwt': T_FRB, 'task': 't-old', 'context': 'c-old'},
         {'unit': 'u-rice', 'digest': D(T_OLD), 'jwt': T_OLD, 'task': 't-r', 'context': 'c-r'}]
CARD = {'products': [{'unit': 'u-frb', 'price': 10500, 'quantity': 1}, {'unit': 'u-rice', 'price': 12900, 'quantity': 1}]}
UNITS = [{'unit': 'u-frb', 'sku': 'G0176d541', 'grade': 'B', 'expires_at': NOW + 86400 * 10},
         {'unit': 'u-rice', 'sku': 'G08f8a849', 'grade': 'B', 'expires_at': NOW + 86400 * 10}]
JO = '제가 결제서 값을 잘못 옮겨 적어 결제가 거절됐어요. 같은 상품의 원본 결제서를 다시 보내 주시면 받은 값을 그대로 사용하겠습니다.'


class Kit:
    shop_url = URL
    testing = True


def test(run, kit):
    g = run.__globals__
    results = {}

    def case(name):
        def deco(fn):
            try:
                fn()
                results[name] = 'pass'
            except Exception as exc:
                results[name] = f'FAIL: {type(exc).__name__}: {exc}'[:300] + ' @ ' + traceback.format_exc().splitlines()[-3].strip()[:120]
            return fn
        return deco

    @case('regression: egg_catalog_reply v16 suite on the v16 run (-> v15 ... checkout v10)')
    def _():
        out = run_path('a2a-catalog-runtime/v16-stock-match/test.py')['test'](g['_v16']['run'], kit)
        assert out['passed'] == out['cases'], out

    n = g['ns']()
    co, v11 = n['co'], n['v11']
    saved = {k: co[k] for k in ('vault_rows', 'read_rows')} | {'record': v11['record']}
    audit = []
    co['vault_rows'] = lambda: [dict(r) for r in VAULT]
    co['read_rows'] = lambda *a, **k: list(audit)
    v11['record'] = audit.append
    state = json.loads(json.dumps(JOURNAL))
    api = {'journal': lambda: state, 'read_json': lambda p: CARD, 'reservation_lock': None}
    row = lambda text, who='조민정-ed17', ctx='c-new': {'ts': NOW, 'from': who, 'task': 't-new', 'context': ctx, 'text': text}
    fast = lambda r, k=Kit(): g['fast'](r, k, NOW, api, UNITS)
    try:
        @case('1 조민정 01:16: new conversation, failed payment, asks again -> the byte-identical vault original, no signature')
        def _():
            out = fast(row(JO))
            assert out and out['data']['checkout_jwt'] == T_FRB and out['state'] == 'completed', out
            assert audit and audit[-1]['redelivered'] == 'u-frb' and audit[-1]['context'] == 'c-new', audit

        @case('2 another claimed name, or a name with no signed reservation -> None')
        def _():
            assert fast(row(JO, who='김채빈-898e')) is None

        @case('3 old shop_url original (정명자 rice) -> None (cannot settle at the current card URL)')
        def _():
            assert fast(row('결제가 거절됐어요. 원본 결제서를 다시 보내 주세요.', who='정명자-1111')) is None

        @case('4 cancel words or a plain question -> None')
        def _():
            assert fast(row('결제서 다시 보내 주세요. 아니 그냥 취소할게요')) is None
            assert fast(row('볶음밥 재고 있나요?')) is None

        @case('5 payment/settle record, changed card price, or 3 re-deliveries -> None')
        def _():
            state['events'] = {'u-frb': {'settled': 1}}
            assert fast(row(JO)) is None
            state.pop('events')
            CARD['products'][0]['price'] = 9900
            assert fast(row(JO)) is None
            CARD['products'][0]['price'] = 10500
            audit.extend({'redelivered': 'u-frb'} for _ in range(3))
            assert fast(row(JO)) is None
            del audit[:]

        @case('6 isolation: the v16/v11 conversation rule is unchanged for every other path')
        def _():
            assert co['linked']({}, {}) is True
            fresh = run_path('checkout-offer-runtime/v9-one-call/logic.py')
            assert fresh['linked']({'context': 'c-new'}, {'context': 'c-old'}) is False

        @case('7 run(): preflight and non-resend text go to v16; any failure goes to v16')
        def _():
            saved_v16 = g['_v16']['run']
            try:
                g['_v16']['run'] = lambda a, k: {'v16': True}
                assert run({'mode': 'preflight', 'text': JO}, Kit()) == {'v16': True}
                assert run({'text': '수세미 재고 있나요?', 'claimed_from': '조민정-ed17'}, Kit()) == {'v16': True}
                v11_api = v11['_api']
                v11['_api'] = lambda: (_ for _ in ()).throw(OSError('down'))
                try:
                    assert run({'text': JO, 'claimed_from': '조민정-ed17'}, Kit()) == {'v16': True}
                finally:
                    v11['_api'] = v11_api
            finally:
                g['_v16']['run'] = saved_v16
    finally:
        co.update({k: saved[k] for k in ('vault_rows', 'read_rows')})
        v11['record'] = saved['record']

    failed = {k: v for k, v in results.items() if v != 'pass'}
    assert not failed, failed
    return {'cases': len(results), 'passed': len(results), 'results': results}
