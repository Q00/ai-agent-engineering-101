"""egg_catalog_reply v11 test: v10 regression, every message recorded, instant re-delivery only of a valid original,
everything else unchanged through v10. No wallet, no signature by this tool, no real file writes."""
import hashlib
import time
from pathlib import Path
from runpy import run_path
from sys import path


def test(run, kit):
    g = run.__globals__
    assert g['redelivery'].__code__.co_filename.endswith('v11-inbox-redeliver/logic.py')
    # 1. v10 (and through it v9..) regression on its own verified source
    v10 = run_path('a2a-catalog-runtime/v10-purchase-language/logic.py')
    run_path('a2a-catalog-runtime/v10-purchase-language/test.py')['test'](v10['run'], kit)

    path.insert(0, str(Path('runtime/v5.2').resolve()))
    from maroo import Wallet
    from market_kit import jwt_sign
    wallet = Wallet.generate()
    now = int(time.time())
    unit, price = 'u-e2e24d8edf65', 12_900
    token = jwt_sign(wallet, {'id': 'x', 'shop': 'quick_shelf', 'item': 'G08f8a849', 'price': price, 'unit': unit,
                              'claim': 'B', 'iat': now - 600})
    digest = '0x' + hashlib.sha256(token.encode()).hexdigest()
    co = g['co']()                     # loads checkout v9 from its verified source (raises if absent or altered)
    assert co['redeliver'].__code__.co_filename.endswith('v9-one-call/logic.py')
    co = co['redeliver'].__globals__   # the namespace checkout v9's functions actually use

    def world(phase='delivery_unknown', card_price=price, events=None, second=False, expires=now + 900_000, inventory_error=False):
        units = {unit: dict(phase=phase, buyer='오정민-54c1', sku='G08f8a849', grade='B', price=price, digest=digest)}
        if second:
            units['u-000000000002'] = dict(units[unit], digest='0xother')
        state = dict(units=units, dirty={}, events=events or {}, alerts={})
        card = {'products': [dict(unit=unit, sku='G08f8a849', grade='B', price=card_price, quantity=0)]}
        api = dict(journal=lambda: state, read_json=lambda name: card, reservation_lock=None)
        inv = [dict(unit=unit, sku='G08f8a849', grade='B', cost=9923, expires_at=expires)]
        if inventory_error:
            inv = None
        return api, inv

    recorded, deferred = [], []
    g['record'] = recorded.append
    vault = [{'unit': unit, 'buyer': '오정민-54c1', 'price': price, 'digest': digest, 'jwt': token, 'task': 't1', 'context': 'c1'}]
    co['vault_rows'] = lambda: list(vault)
    co['read_rows'] = lambda p, *a: list(recorded) if p == co['INBOX'] else []
    g['_v10'] = dict(run=lambda args, kit: deferred.append(args.get('text')) or {'defer': True})

    def ask(text, who='오정민-54c1', task='t1', ctx='c1', **kw):
        api, inv = world(**kw)
        def inventory(kit):
            if inv is None:
                raise OSError('market timeout')
            return inv
        g['_api'], g['inventory'] = (lambda: api), inventory
        return run({'text': text, 'claimed_from': who, 'task_id': task, 'context_id': ctx}, None)

    # 2. every message is recorded first, with time, claimed buyer, task and text
    t0 = time.perf_counter()
    out = ask('결제서를 못 받았어요. 다시 보내 주세요.')
    ms = round((time.perf_counter() - t0) * 1000, 1)
    assert recorded[0]['from'] == '오정민-54c1' and recorded[0]['task'] == 't1' and recorded[0]['context'] == 'c1' and '못 받았어요' in recorded[0]['text']
    # 3. the same buyer gets the identical original checkout at once; the re-delivery is audited without the checkout
    assert out['data'] == {'checkout_jwt': token} and out['state'] == 'completed' and '처음 발급된 같은 결제서' in out['reply']
    assert recorded[-1]['redelivered'] == unit and token not in str(recorded[-1])
    # 4. a repeated confirmation of the same purchase also gets the original
    assert ask('구매 확정합니다. 12,900크레딧 조건으로 결제서 보내주세요.')['data']['checkout_jwt'] == token
    # 5. everything else goes to v10 unchanged
    cases = [('결제서 다시 보내 주세요', dict(who='박광수-60c6')),                 # another buyer
             ('새청무 쌀 있나요?', {}),                                           # not a checkout request
             ('결제서 다시 보내 주세요', dict(card_price=12_500)),                 # public price changed
             ('결제서 다시 보내 주세요', dict(events={unit: [{'kind': 'settle'}]})),  # paid or settled
             ('결제서 다시 보내 주세요', dict(second=True)),                       # two signed reservations: ambiguous
             ('결제서 다시 보내 주세요', dict(phase='held')),                      # not signed
             ('결제서 다시 보내 주세요', dict(expires=now + 1800)),                 # invoice cutoff passed
             ('구매 취소할게요. 결제서 필요 없어요.', {}),                          # declined
             ('결제서 다시 보내 주세요', dict(task='t9', ctx='c9')),               # same name, another conversation
             ('결제서 다시 보내 주세요', dict(task=None, ctx=None)),               # no conversation id
             ('결제서 다시 보내 주세요', dict(inventory_error=True))]               # market lookup fails
    for text, kw in cases:
        before = len(deferred)
        assert ask(text, **kw) == {'defer': True} and len(deferred) == before + 1, (text, kw)
    # 5b. same context id (new task in the same conversation) qualifies
    n = sum(1 for r in recorded if r.get('redelivered'))
    # (clock at x.9996 s: the recorded ts must not round into the future of the check — 04:3x regression)
    import types
    real_time = g['time']
    g['time'] = types.SimpleNamespace(time=lambda: int(real_time.time()) + 0.9996)
    try:
        assert ask('결제서 다시 보내 주세요', task='t2')['data']['checkout_jwt'] == token
    finally:
        g['time'] = real_time
    # 5c. an altered or missing checkout v9 source never blocks the normal answer
    g['_co'].clear()
    real = g['_CO_DIGEST']
    g['_CO_DIGEST'] = '0' * 64
    before = len(deferred)
    assert ask('결제서 다시 보내 주세요') == {'defer': True} and len(deferred) == before + 1
    g['_CO_DIGEST'] = real
    co = g['co']()['redeliver'].__globals__
    co['vault_rows'] = lambda: list(vault)
    # 5d. a failing inbox write still answers
    g['record'] = lambda row: (_ for _ in ()).throw(OSError('disk full'))
    co['read_rows'] = lambda p, *a: []
    assert ask('결제서 다시 보내 주세요').get('data', {}).get('checkout_jwt') in (token, None)
    g['record'] = recorded.append
    # 6. the re-delivery limit holds (3 already recorded above + 1 more attempt -> v10)
    co['read_rows'] = lambda p, *a: [{'redelivered': unit}] * 3 if p == co['INBOX'] else []
    assert ask('결제서 다시 보내 주세요') == {'defer': True}
    return {'tests': 'v10 regression; inbox record with task/context; linked original re-delivery; 11 invalid cases deferred; digest-mismatch fail-safe; limit',
            'redelivery_ms': ms}
