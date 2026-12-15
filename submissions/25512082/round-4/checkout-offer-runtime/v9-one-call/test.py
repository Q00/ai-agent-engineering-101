"""checkout_offer v9 test: v8/v7/v6 regression + recorded-confirmation commit, hold intent, issue, concurrency,
late-signature budget, conversation-linked re-delivery, v8 fallback and no duplicate signature. Uses a generated test wallet; no shop key, no transfer, no real file writes."""
import threading
import time
from pathlib import Path
from runpy import run_path
from sys import path


def test(run, kit):
    g = run.__globals__
    # 0. the installed run uses this module (catches a wrapper that bypasses v9)
    assert g['locked_call'].__code__.co_filename.endswith('v9-one-call/logic.py')
    # 1. regression: v8 (and through it v7, v6) on its own verified source
    v8 = run_path('checkout-offer-runtime/v8-quote-evidence/logic.py')
    run_path('checkout-offer-runtime/v8-quote-evidence/test.py')['test'](v8['run'], kit)

    path.insert(0, str(Path('runtime/v5.2').resolve()))
    from maroo import Wallet
    from market_kit import jwt_sign, jwt_payload
    wallet = Wallet.generate()
    now = 100_000
    price = 12_900
    units = [dict(unit=f'u-00000000000{i}', sku='G08f8a849', grade='B', cost=9923, cert=f'c{i}', expires_at=now + 900_000)
             for i in range(3)]
    U0, U1, U2 = (u['unit'] for u in units)

    def fresh():
        return dict(state=dict(units={}, dirty={}, events={}, alerts={}),
                    card={'products': [dict(unit=u['unit'], sku=u['sku'], grade='B', price=price, quantity=1) for u in units]},
                    signs=[], vault=[], audit=[], lock=threading.Lock())

    def make_api(w):
        class Lock:
            def __enter__(self):
                w['lock'].acquire()
            def __exit__(self, *a):
                w['lock'].release()

        def listing(unit, sku, grade, pr, allow_reserved=False):
            rows = [p for p in w['card']['products'] if p['unit'] == unit and p['price'] == pr]
            if len(rows) != 1 or rows[0]['quantity'] not in ((0, 1) if allow_reserved else (1,)):
                raise ValueError('public price or stock mismatch')
            return rows[0]

        def hold(state, unit, lst, row, t, route, buyer, profit):
            if unit in state['units']:
                raise ValueError('unit is already reserved')
            time.sleep(0.01)                                   # widen the race window
            e = dict(phase='held', reference=f'ref-{unit}', until=t + 1800, price=lst['price'], route=route,
                     sku=row['sku'], grade=row['grade'], buyer=buyer, min_profit=profit)
            state['units'][unit] = e
            lst['quantity'] = 0
            return e

        def begin(state, unit, e, ref, pr, route, args, t):
            if e['phase'] != 'held' or e['reference'] != ref or e['price'] != pr or args.get('buyer') != e['buyer']:
                raise ValueError('matching temporary reservation required')
            if args.get('ready') is not True or args.get('budget', 0) < pr:
                raise ValueError('immediate payment readiness and adequate budget required')
            e['phase'] = 'issuing'

        def finish(state, unit, token, address, t):
            import hashlib
            state['units'][unit].update(phase='delivery_unknown', digest='0x' + hashlib.sha256(token.encode()).hexdigest())

        return dict(reservation_lock=Lock, journal=lambda: w['state'], available_listing=listing, create_hold=hold,
                    begin_issuance=begin, finish_issuance=finish, read_json=lambda name: w['card'])

    class Kit:
        name, shop_url = 'test', 'https://example.invalid'
        def __init__(self, w):
            self.w = w
        def address(self, role):
            return wallet.address
        def sign_jwt(self, payload, role):
            self.w['signs'].append(payload['unit'])
            return jwt_sign(wallet, payload)

    tlock = threading.Lock()

    def tguard(fn):
        with tlock:
            return fn()

    def setup(w):
        g['guarded'] = tguard
        g['vault_rows'] = lambda: list(w['vault'])
        g['vault_append'] = w['vault'].append
        g['read_rows'] = lambda p, *a: list(w['audit']) if p == g['INBOX'] else []

    quote = lambda b, t=now - 120, p=price: {'ts': t, 'from': b, 'reply': f'새청무 쌀 5kg B등급 1개 {p:,}크레딧입니다.'}
    said = lambda b, text, t=now - 30, task='T1', ctx='C1': {'ts': t, 'from': b, 'text': text, 'task': task, 'context': ctx}
    CONFIRM = '구매 확정합니다. 독도사랑 새청무 쌀 5kg B등급 12,900크레딧 조건으로 결제서 보내주세요.'
    base = dict(unit=U0, sku='G08f8a849', grade='B', price=price, buyer='오정민-54c1', request='m1', quantity=1,
                agreed=True, ready=True, budget=price)

    def call(w, args, talk, inbox, t=now):
        setup(w)
        return g['locked_call'](args, Kit(w), units, make_api(w), t, talk=talk, inbox=inbox)

    # 2. one call without mode signs once when the recorded buyer message confirms after the quote
    w = fresh()
    out = call(w, {k: v for k, v in base.items() if k != 'mode'}, [quote('오정민-54c1')], [said('오정민-54c1', CONFIRM)])
    assert jwt_payload(out['checkout_jwt'], wallet.address)['price'] == price and w['signs'] == [U0]
    assert w['vault'][0]['jwt'] == out['checkout_jwt'] and w['vault'][0]['confirmation_ts'] == now - 30
    assert w['vault'][0]['task'] == 'T1' and w['vault'][0]['context'] == 'C1'
    assert w['state']['units'][U0]['phase'] == 'delivery_unknown'
    # 3. no duplicate: the same unit again, and the same confirmation for another unit
    out = _safe(lambda: call(w, dict(base, mode='commit'), [quote('오정민-54c1')], [said('오정민-54c1', CONFIRM)]))
    assert 'checkout_jwt' not in out and w['signs'] == [U0]
    assert out.get('delivery') == 'not confirmed' and '전달됐다고 말하지 말고' in out['say'], out   # never "delivered"
    out = call(w, dict(base, unit=U1), [quote('오정민-54c1')], [said('오정민-54c1', CONFIRM)])
    assert 'already produced' in out['error'] and w['signs'] == [U0]

    # 4. the model's ready/budget flags alone never sign
    for talk, inbox, why in (
            ([quote('b')], [], 'no recorded buyer message'),                                         # nothing recorded
            ([quote('b')], [said('b', CONFIRM, now - 200)], 'no recorded buyer message'),            # before the quote
            ([quote('b')], [said('b', CONFIRM, now - 400)], 'no recorded buyer message'),            # too old
            ([quote('b')], [said('c', CONFIRM)], 'no recorded buyer message'),                       # another buyer
            ([quote('b')], [said('b', '이번엔 구매 안 할게요. 결제서 보내지 마세요.')], 'does not confirm'),
            ([quote('b')], [said('b', '12,500크레딧이면 살게요. 결제서 주세요.')], 'another price'),
            ([quote('b')], [said('b', '쌀 5kg은 몇 등급인가요?')], 'does not confirm'),
            ([], [said('b', CONFIRM)], 'no recorded quote')):
        w = fresh()
        out = call(w, dict(base, buyer='b', mode='commit'), talk, inbox)
        assert 'checkout_jwt' not in out and why in str(out), (why, out)
        assert w['signs'] == [] and w['state']['units'] == {}

    # 4b. sign only while the reply can still reach the buyer (A2A wait 80 s, budget 50 s)
    for age, ok in ((10, True), (50, True), (51, False), (60, False), (75, False), (80, False), (90, False), (150, False)):
        w = fresh()
        out = call(w, dict(base, buyer='b'), [quote('b', now - 200)], [said('b', CONFIRM, now - age)])
        assert ('checkout_jwt' in out) is ok, (age, out)
        if not ok:
            assert 'too late' in out['error'] and out['say'] and w['signs'] == [] and w['state']['units'] == {}, (age, out)
    # missing required arguments: nothing reserved, exact arguments returned
    for drop in ('buyer', 'price'):
        w = fresh()
        out = call(w, {k: v for k, v in base.items() if k != drop}, [quote('b')], [said('b', CONFIRM)])
        assert 'checkout_jwt' not in out and w['signs'] == [] and w['state']['units'] == {}, (drop, out)

    # 5. an explicit hold stays a hold unless the buyer's own words confirm an immediate purchase
    w = fresh()
    out = call(w, dict(base, buyer='b', mode='hold'), [quote('b')], [said('b', '잡아 두세요, 결제는 나중에 할게요.')])
    assert out['hold_ref'] == f'ref-{U0}' and w['signs'] == []
    w = fresh()
    out = call(w, dict(base, buyer='b', mode='hold'), [quote('b')], [said('b', CONFIRM)])
    assert 'checkout_jwt' in out and w['signs'] == [U0]

    # 6. issue without hold_ref: own hold only, and still needs the recorded confirmation
    w = fresh()
    call(w, dict(base, buyer='b', mode='hold'), [quote('b')], [said('b', '잡아 두세요, 결제는 나중에 할게요.')])
    out = call(w, dict(base, buyer='other', mode='issue'), [quote('other')], [said('other', CONFIRM)])
    assert 'own temporary hold' in out['error'] and w['signs'] == []
    out = call(w, dict(base, buyer='b', mode='issue'), [quote('b')], [said('b', '잡아 두세요, 결제는 나중에 할게요.', now - 10)])
    assert 'checkout_jwt' not in out and w['signs'] == []
    out = call(w, dict(base, buyer='b', mode='issue'), [quote('b')], [said('b', CONFIRM, now - 70)])
    assert 'too late' in out['error'] and w['signs'] == []                     # issue also respects the budget
    out = call(w, dict(base, buyer='b', mode='issue'), [quote('b')], [said('b', CONFIRM, now - 5)])
    assert 'checkout_jwt' in out and w['signs'] == [U0]

    # 7. concurrent requests: two buyers for one unit, and one confirmation for two units -> one signature each case
    for jobs in (((dict(base, buyer='x'), 'x'), (dict(base, buyer='y'), 'y')),
                 ((dict(base, buyer='x'), 'x'), (dict(base, buyer='x', unit=U1), 'x'))):
        w = fresh()
        talk = [quote('x'), quote('y')]
        inbox = [said('x', CONFIRM), said('y', CONFIRM, task='T2', ctx='C2')]
        setup(w)
        results = []
        threads = [threading.Thread(target=lambda a=a: results.append(_safe(lambda: g['locked_call'](
            a, Kit(w), units, make_api(w), now, talk=talk, inbox=inbox)))) for a, _ in jobs]
        [t.start() for t in threads]
        [t.join() for t in threads]
        assert len(w['signs']) == 1 and sum('checkout_jwt' in r for r in results) == 1, results

    # 8. re-delivery: only in the confirming conversation, identical original, no new signature, invalid cases refused
    w = fresh()
    token = call(w, dict(base, buyer='b'), [quote('b')], [said('b', CONFIRM)])['checkout_jwt']
    ask = [said('b', '결제서를 못 받았어요. 다시 보내 주세요.', now + 50)]
    rd = lambda wb, args, inbox=ask, t=now + 60: (setup(wb), g['locked_call'](args, Kit(wb), units, make_api(wb), t, inbox=inbox))[1]
    R = dict(mode='redeliver', unit=U0, buyer='b')
    out = rd(w, R)
    assert out == {'checkout_jwt': token, 'reservation': 'redelivered', 'new_signature': False} and w['signs'] == [U0]
    assert w['vault'][-1]['redelivered'] == U0 and 'jwt' not in w['vault'][-1] and w['vault'][-1]['task'] == 'T1'
    assert w['vault'][-1]['status'] == 'answered, delivery not confirmed'          # never recorded as delivered
    assert w['state']['units'][U0]['phase'] == 'delivery_unknown'
    # identity: display name alone, another conversation, or no conversation id never qualifies
    assert 'identity not established' in rd(w, R, [said('b', '결제서 다시 보내 주세요', now + 50, task='T9', ctx='C9')])['error']
    assert 'identity not established' in rd(w, R, [said('b', '결제서 다시 보내 주세요', now + 50, task=None, ctx=None)])['error']
    assert rd(w, R, [said('b', '결제서 다시 보내 주세요', now + 50, task='T9', ctx='C1')]).get('checkout_jwt') == token  # same context
    w['vault'][-1:] = []                                                           # undo that audit row for the limit count below
    w['vault'][0]['task'] = w['vault'][0]['context'] = None                        # pre-deploy reservation: no link recorded
    assert 'identity not established' in rd(w, R)['error']
    w['vault'][0]['task'], w['vault'][0]['context'] = 'T1', 'C1'
    assert 'no signed reservation' in rd(w, dict(R, buyer='c'), [said('c', '결제서 다시 보내 주세요', now + 50)])['error']
    assert 'no recorded request' in rd(w, R, [])['error']
    assert 'no recorded request' in rd(w, R, [said('b', '구매 취소할게요, 결제서 필요 없어요', now + 50)])['error']
    assert 'no recorded request' in rd(w, R, [said('b', '결제서 다시 보내 주세요', now - 400)], now)['error']   # stale ask
    assert 'invoice cutoff' in rd(w, R, [said('b', '결제서 다시 보내 주세요', now + 896_900)], now + 897_000)['error']
    w['card']['products'][0]['price'] = 12_500
    assert 'price changed' in rd(w, R)['error']
    w['card']['products'][0]['price'] = price
    w['state']['events'][U0] = [{'kind': 'settle'}]
    assert 'payment, settlement' in rd(w, R)['error']
    w['state']['events'] = {}
    w['state']['alerts'] = {'payment:x:' + U0: 1}
    assert 'payment, settlement' in rd(w, R)['error']
    w['state']['alerts'] = {}
    w['vault'][0]['jwt'] = token[:-2] + 'xx'                                   # tampered copy
    assert 'does not match the reservation digest' in rd(w, R)['error']
    w['vault'][0]['jwt'] = token
    assert rd(w, R).get('checkout_jwt') == token                              # 2nd
    assert rd(w, R).get('checkout_jwt') == token                              # 3rd
    assert 'limit' in rd(w, R)['error']
    assert w['signs'] == [U0]                                                  # never signed again

    # 8b. until the handler records buyer messages, v8 behaviour is unchanged and re-delivery is unavailable
    spy = []
    real_v8 = g['_v8']['locked_call']
    g['_v8']['locked_call'] = lambda *a, **k: spy.append(a[0]) or {'v8': True}
    g['recording'] = lambda: False
    try:
        w = fresh(); setup(w)
        assert g['locked_call'](dict(base, mode='commit'), Kit(w), units, make_api(w), now) == {'v8': True} and spy
        assert 'not recorded yet' in g['locked_call'](R, Kit(w), units, make_api(w), now)['error']
        g['recording'] = lambda: True
        g['read_rows'] = lambda p, *a: []
        out = g['locked_call'](dict(base, mode='commit'), Kit(w), units, make_api(w), now, talk=[quote('오정민-54c1')])
        assert 'no recorded buyer message' in out['error'] and w['signs'] == []
    finally:
        g['_v8']['locked_call'] = real_v8

    # 9. a missing or unknown mode returns the exact commit arguments to use
    w = fresh()
    out = call(w, dict(base, mode='sell'), [], [])
    assert out['example']['mode'] == 'commit' and w['signs'] == []

    # 10. tool time for one commit (fixture market, real signing with the test wallet)
    w = fresh()
    t0 = time.perf_counter()
    call(w, dict(base, buyer='t'), [quote('t')], [said('t', CONFIRM)])
    ms = round((time.perf_counter() - t0) * 1000, 1)
    return {'tests': 'v8/v7/v6 regression; recorded-confirmation commit; ready flag alone refused; hold intent kept; '
                     'issue own hold only; concurrency one signature; late budget 50 s; linked redelivery identical, no signature, invalid cases refused; v8 fallback',
            'commit_tool_ms': ms}


def _safe(fn):
    try:
        return fn()
    except ValueError as exc:
        return {'error': str(exc)}

