"""checkout_offer v10 test: v9 regression on its own verified source + the user-approved loss-sale exception.
Generated test wallet, fixture market and state in memory; no shop key, no transfer, no real file writes."""
import json
import threading
import time
from pathlib import Path
from runpy import run_path
from sys import path

U_BROWN, U_RICE, U_EGG, U_OTHER = 'u-63d02a05e023', 'u-9d491f8f79ba', 'u-66b2ba910464', 'u-0000000000aa'


def test(run, kit):
    g = run.__globals__
    v9 = g['_v9']
    assert g['locked_call'].__code__.co_filename.endswith('v10-loss-exception/logic.py')
    # 1. regression: v9 (and through it v8, v7, v6) on its own verified source, fresh module
    v9m = run_path('checkout-offer-runtime/v9-one-call/logic.py')
    run_path('checkout-offer-runtime/v9-one-call/test.py')['test'](v9m['run'], kit)

    path.insert(0, str(Path('runtime/v5.2').resolve()))
    from maroo import Wallet
    from market_kit import jwt_payload, jwt_sign
    wallet = Wallet.generate()
    now = 1_796_650_000
    units = [dict(unit=U_BROWN, sku='G2b27288a', grade='B', cost=5897, cert='c1', expires_at=now + 1_400_000),
             dict(unit=U_RICE, sku='G029aaaaa', grade='C', cost=10785, cert='c2', expires_at=now + 1_000_000),
             dict(unit=U_EGG, sku='G0eggaaaa', grade='C', cost=6412, cert='c3', expires_at=now + 800_000),
             dict(unit=U_OTHER, sku='G2b27288a', grade='B', cost=5897, cert='c4', expires_at=now + 1_400_000)]   # same sku as 현미
    PRICE = {U_BROWN: 5490, U_RICE: 10990, U_EGG: 6290, U_OTHER: 5490}
    LOSS = {U_BROWN: 671, U_RICE: 114, U_EGG: 394}    # exact v7 arithmetic: price - price//100 - 210 - cost
    row = {u['unit']: u for u in units}

    def approval(unit, **kw):
        e = dict(unit=unit, sku=row[unit]['sku'], price=PRICE[unit], max_loss=LOSS[unit], approved_at=now - 3600,
                 expires_at=now - 3600 + 48 * 3600, approved_by='user 12/07 20:3x')
        e.update(kw)
        return e

    table = lambda *es: {e['unit']: e for e in es}
    APPROVED = table(*(approval(u) for u in (U_BROWN, U_RICE, U_EGG)))

    def fresh(prices=None):
        pr = dict(PRICE, **(prices or {}))
        return dict(state=dict(units={}, dirty={}, events={}, alerts={}),
                    card={'products': [dict(unit=u['unit'], sku=u['sku'], grade=u['grade'], price=pr[u['unit']], quantity=1) for u in units]},
                    signs=[], vault=[], lock=threading.Lock())

    def make_api(w):
        class Lock:
            def __enter__(self): w['lock'].acquire()
            def __exit__(self, *a): w['lock'].release()

        def listing(unit, sku, grade, pr, allow_reserved=False):
            rows = [p for p in w['card']['products'] if p['unit'] == unit and p['sku'] == sku and p['grade'] == grade and p['price'] == pr]
            if len(rows) != 1 or rows[0]['quantity'] not in ((0, 1) if allow_reserved else (1,)):
                raise ValueError('public price or stock mismatch')
            return rows[0]

        def hold(state, unit, lst, r, t, route, buyer, profit):
            if unit in state['units']:
                raise ValueError('unit is already reserved')
            e = dict(phase='held', reference=f'ref-{unit}', until=t + 1800, price=lst['price'], route=route,
                     sku=r['sku'], grade=r['grade'], buyer=buyer, min_profit=profit)
            state['units'][unit] = e
            lst['quantity'] = 0
            return e

        def begin(state, unit, e, ref, pr, route, args, t):
            if e['phase'] != 'held' or e['reference'] != ref or e['price'] != pr:
                raise ValueError('matching temporary reservation required')
            e['phase'] = 'issuing'

        def finish(state, unit, token, address, t):
            import hashlib
            state['units'][unit].update(phase='delivery_unknown', digest='0x' + hashlib.sha256(token.encode()).hexdigest())

        return dict(reservation_lock=Lock, journal=lambda: w['state'], available_listing=listing, create_hold=hold,
                    begin_issuance=begin, finish_issuance=finish, read_json=lambda name: w['card'])

    class Kit:
        name, shop_url = 'test', 'https://example.invalid'
        def __init__(self, w): self.w = w
        def address(self, role): return wallet.address
        def sign_jwt(self, payload, role):
            self.w['signs'].append(payload['unit'])
            return jwt_sign(wallet, payload)

    tlock = threading.Lock()

    def tguard(fn):
        with tlock:
            return fn()

    def setup(w):
        v9['guarded'] = tguard
        v9['vault_rows'] = lambda: list(w['vault'])
        v9['vault_append'] = w['vault'].append
        v9['read_rows'] = lambda p, *a: []

    quote = lambda b, p: {'ts': now - 120, 'from': b, 'reply': f'B등급 1개 {p:,}크레딧입니다.'}
    said = lambda b, p, t=now - 20: {'ts': t, 'from': b, 'text': f'{p:,}크레딧 구매 확정합니다. 결제서 보내 주세요. 바로 결제하겠습니다.',
                                     'task': 'T1', 'context': 'C1'}

    def call(w, unit, buyer='b', price=None, approvals=APPROVED, t=now, sku=None):
        p = PRICE[unit] if price is None else price
        setup(w)
        args = dict(unit=unit, sku=sku or row[unit]['sku'], grade=row[unit]['grade'], price=p, buyer=buyer)
        try:
            return g['locked_call'](args, Kit(w), units, make_api(w), t, talk=[quote(buyer, p)], inbox=[said(buyer, p)],
                                    approvals=approvals)
        except ValueError as exc:
            return {'error': str(exc)}

    # 2. each approved unit at its approved price signs once; real net reported; payload price exact; cost untouched
    for u in (U_BROWN, U_RICE, U_EGG):
        w = fresh()
        out = call(w, u)
        assert 'checkout_jwt' in out, (u, out)
        assert jwt_payload(out['checkout_jwt'], wallet.address)['price'] == PRICE[u] and w['signs'] == [u]
        real = PRICE[u] - PRICE[u] // 100 - 210 - row[u]['cost']
        assert out['net_before_storage'] == real == -LOSS[u], (u, out)
        assert out['loss_exception']['unit'] == u and row[u]['cost'] in (5897, 10785, 6412)      # fixture row not mutated
        # duplicate: same unit again -> no second signature
        again = call(w, u, buyer='c')
        assert 'checkout_jwt' not in again and w['signs'] == [u], again

    # 3. must block: no approval, other price, larger loss, expired / not yet valid, other unit of same sku, wrong sku
    cases = [
        ('no approvals file entry', U_BROWN, {}, None, None),
        ('price differs (lower)', U_BROWN, APPROVED, 5390, {U_BROWN: 5390}),
        ('price differs (higher, still loss)', U_BROWN, APPROVED, 5590, {U_BROWN: 5590}),
        ('max_loss below the real loss', U_BROWN, table(approval(U_BROWN, max_loss=670)), None, None),
        ('expired', U_BROWN, table(approval(U_BROWN, approved_at=now - 49 * 3600, expires_at=now - 3600)), None, None),
        ('expiry exactly now', U_BROWN, table(approval(U_BROWN, approved_at=now - 3600, expires_at=now)), None, None),
        ('approved in the future', U_BROWN, table(approval(U_BROWN, approved_at=now + 10, expires_at=now + 3600)), None, None),
        ('other unit, same sku as an approved one', U_OTHER, APPROVED, None, None),
        ('approval sku differs from the request', U_BROWN, table(approval(U_BROWN, sku='Gxxxxxxxx')), None, None),
    ]
    for why, u, ap, price, card in cases:
        w = fresh(card)
        out = call(w, u, price=price, approvals=ap)
        assert 'checkout_jwt' not in out and w['signs'] == [] and 'profit below' in str(out.get('error')), (why, out)
        assert w['state']['units'] == {}, (why, w['state'])
        if 'net' in out:
            p = PRICE[u] if price is None else price
            assert out['net'] == p - p // 100 - 210 - row[u]['cost'], (why, out)        # real net, never the adjusted one

    # 4. card must show the approved price: approval valid but card at another price -> refused (no hold, no signature)
    w = fresh({U_BROWN: 6170})
    out = call(w, U_BROWN)
    assert 'checkout_jwt' not in out and 'public price or stock mismatch' in out['error'] and w['signs'] == [], out

    # 5. normal profit rule unchanged for everything else: profitable price signs, loss price refused
    w = fresh({U_OTHER: 6300})
    out = call(w, U_OTHER, price=6300, approvals=APPROVED)
    assert 'checkout_jwt' in out and 'loss_exception' not in out and out['net_before_storage'] == 6300 - 63 - 210 - 5897
    w = fresh()
    out = call(w, U_OTHER, approvals=APPROVED)
    assert 'profit below minimum' in out['error'] and w['signs'] == []

    # 6. malformed approvals file: every exception is off (fail closed) and the reason is reported
    bad_docs = [
        [], {'version': 1}, {'version': 2, 'approvals': []}, {'version': 1, 'approvals': [{'unit': U_BROWN}]},
        {'version': 1, 'approvals': [dict(approval(U_BROWN), max_loss='671')]},
        {'version': 1, 'approvals': [dict(approval(U_BROWN), extra=1)]},
        {'version': 1, 'approvals': [approval(U_BROWN), approval(U_BROWN)]},
        {'version': 1, 'approvals': [dict(approval(U_BROWN), unit=U_OTHER)]},                 # not a candidate
        {'version': 1, 'approvals': [approval(U_BROWN, max_loss=5000)]},                      # above the cap
        {'version': 1, 'approvals': [approval(U_BROWN, max_loss=0)]},
        {'version': 1, 'approvals': [approval(U_BROWN, expires_at=now - 3600 + 8 * 86400)]},  # too long
        {'version': 1, 'approvals': [approval(U_BROWN, approved_by=' ')]},
    ]
    def malformed(text):
        try:
            g['parse_approvals'](text)
        except ValueError:
            return True
        return False
    for doc in bad_docs:
        assert malformed(json.dumps(doc)), doc
    assert malformed('{not json') and malformed('')
    good = json.dumps({'version': 1, 'approvals': list(APPROVED.values())})
    assert g['parse_approvals'](good) == APPROVED
    assert g['load_approvals']('no-such-loss-sale-approvals.json') == {}            # absent file: no exception at all
    # end to end through the file loader (the forge guard forbids test writes, so the loader reads from memory)
    real_load = g['load_approvals']
    args = dict(unit=U_BROWN, sku=row[U_BROWN]['sku'], grade='B', price=5490, buyer='b')
    try:
        g['load_approvals'] = lambda path=None: g['parse_approvals']('[]')
        w = fresh(); setup(w)
        out = g['locked_call'](args, Kit(w), units, make_api(w), now, talk=[quote('b', 5490)], inbox=[said('b', 5490)])
        assert 'profit below minimum' in out['error'] and 'approvals ignored' in out['note'] and w['signs'] == [], out
        g['load_approvals'] = lambda path=None: g['parse_approvals'](good)
        w = fresh(); setup(w)
        out = g['locked_call'](args, Kit(w), units, make_api(w), now, talk=[quote('b', 5490)], inbox=[said('b', 5490)])
        assert 'checkout_jwt' in out and w['signs'] == [U_BROWN], out
    finally:
        g['load_approvals'] = real_load

    # 7. v9 rules still apply to exception units: no quote -> refused; late confirmation -> refused
    w = fresh(); setup(w)
    args = dict(unit=U_EGG, sku=row[U_EGG]['sku'], grade='C', price=6290, buyer='b')
    out = g['locked_call'](args, Kit(w), units, make_api(w), now, talk=[], inbox=[said('b', 6290)], approvals=APPROVED)
    assert 'no recorded quote' in out['error'] and w['signs'] == []
    out = g['locked_call'](args, Kit(w), units, make_api(w), now, talk=[quote('b', 6290)], inbox=[said('b', 6290, now - 70)], approvals=APPROVED)
    assert 'too late' in out['error'] and w['signs'] == []

    # 8. concurrency: two buyers for one approved unit -> exactly one signature
    w = fresh(); setup(w); res = []
    def one(b):
        try:
            res.append(g['locked_call'](dict(unit=U_RICE, sku=row[U_RICE]['sku'], grade='C', price=10990, buyer=b), Kit(w), units,
                                        make_api(w), now, talk=[quote(b, 10990)], inbox=[said(b, 10990)], approvals=APPROVED))
        except ValueError as exc:
            res.append({'error': str(exc)})
    ts = [threading.Thread(target=one, args=(b,)) for b in ('x', 'y')]
    [t.start() for t in ts]; [t.join() for t in ts]
    assert w['signs'] == [U_RICE] and sum('checkout_jwt' in r for r in res) == 1, res
    # 9. re-delivery gate: a conditional deferral inside an explicit resend request is not a cancel; real cancels block
    YOO = ('결제서 서명이 상점 지갑과 일치하지 않아 결제가 거절됐어요. 같은 상품·가격 조건으로 유효하게 서명된 결제서 원본을 '
           '다시 보내 주세요. 서명 확인 전에는 결제하지 않겠습니다.')
    TABLE = [(YOO, True), ('결제서 다시 보내 주세요', True), ('결제서 원본 다시 보내 주세요', True),
             ('서명 확인이 안 돼서 결제를 못 했어요. 결제서 원본 다시 보내 주세요.', True),
             ('검증되기 전에는 결제 안 해요. 결제서 재전송 부탁합니다', True),
             ('서명이 일치하지 않아요. 결제서 재발송 부탁드려요. 확인 전까지는 결제하지 않을게요', True),
             ('구매 취소할게요, 결제서 필요 없어요', False), ('안 살게요 결제서 보내지 마세요', False),
             ('결제서 서명 확인 전에는 결제하지 않겠습니다.', False),                      # no explicit resend request
             ('결제서 다시 보내 주셔도 서명 확인 전에는 결제하지 않겠고 구매 안 할게요', False),
             ('다시 보내 주세요. 확인 전까지 결제하지 않을게요. 그리고 그냥 취소할게요', False),
             ('결제서 다시 보내 주세요. 확인 전에는 결제하지 않겠습니다, 필요 없으면 취소할게요', False),
             ('결제서 원본 다시 보내 주세요. 나중에 살게요', False), ('결제서 재전송은 하지 마세요', False)]
    for text, want in TABLE:
        assert g['resend_request'](text) is want, (text, want)
    w = fresh(); out = call(w, U_RICE, buyer='yoo')
    original = out['checkout_jwt']
    ask = lambda text, task='T1', t=now + 30: {'ts': t, 'from': 'yoo', 'text': text, 'task': task, 'context': 'C9'}
    red = lambda rows: g['locked_call'](dict(mode='redeliver', unit=U_RICE, buyer='yoo'), Kit(w), units, make_api(w), now + 40,
                                        inbox=rows, approvals=APPROVED)
    out = red([ask(YOO)])
    assert out.get('checkout_jwt') == original and out['new_signature'] is False and w['signs'] == [U_RICE], out
    assert out['checkout_jwt'].encode() == w['vault'][0]['jwt'].encode()                 # byte-identical vault original
    for text in ('구매 취소할게요, 결제서 필요 없어요', '결제서 다시 보내 주셔도 서명 확인 전에는 결제하지 않겠고 구매 안 할게요'):
        assert 'checkout_jwt' not in red([ask(text)]), text
    assert 'conversation' in red([ask(YOO, task='OTHER')])['error']                       # identity still linked
    assert w['signs'] == [U_RICE]
    return {'tests': 'v9 regression; 3 approved units sign once at the approved price with real net; 9 block cases; '
                     'card/price mismatch; other units keep profit rule; 14 malformed files fail closed; v9 quote/budget kept; concurrency; 14-row resend/cancel table; 유태희 text redelivers the byte-identical original'}
