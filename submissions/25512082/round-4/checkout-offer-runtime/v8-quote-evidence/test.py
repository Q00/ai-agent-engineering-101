from contextlib import nullcontext
from pathlib import Path
from runpy import run_path
from sys import path
import types


def test(run, kit):
    g = run.__globals__
    v7 = g['_v7']
    # 0. the installed run must call this module's guarded locked_call (catches a wrapper that bypasses v8)
    assert 'locked_call' in run.__code__.co_names and g['locked_call'].__code__.co_filename.endswith('v8-quote-evidence/logic.py')
    # 1. v7 (and through it v6) regression on the unchanged core
    core = types.FunctionType(run.__code__, dict(v7, locked_call=v7['locked_call']))
    run_path('checkout-offer-runtime/v7-confirmed-commit/test.py')['test'](core, kit)

    path.insert(0, str(Path('runtime/v5.2').resolve()))
    from maroo import Wallet
    from market_kit import jwt_sign, jwt_payload
    wallet = Wallet.generate()
    row = dict(unit='fixture-unit', sku='fixture', grade='B', cost=650, cert='fixture-cert', expires_at=20000)
    state = dict(units={}, dirty={})
    called = []

    def listing(*args, allow_reserved):
        if state['units'] and not allow_reserved:
            raise ValueError('already reserved')
        return {'quantity': 1}

    def hold(_, unit, public, physical, now, route, buyer, profit):
        called.append('hold')
        entry = dict(reference='fixture-hold', until=now + 1800, phase='held', buyer=buyer)
        state['units'][unit] = entry
        return entry

    def begin(_, unit, entry, reference, price, route, args, now):
        assert entry['buyer'] == args['buyer']
        called.append('issue')
        entry['phase'] = 'issuing'

    def finish(_, unit, token, address, now):
        state['units'][unit]['phase'] = 'delivery_unknown'
        called.append('commit')

    class FixtureKit:
        name = 'test'
        shop_url = 'https://example.invalid'
        def address(self, role):
            return wallet.address
        def sign_jwt(self, payload, role):
            called.append('sign')
            return jwt_sign(wallet, payload)

    api = dict(reservation_lock=nullcontext, journal=lambda: state, available_listing=listing,
               create_hold=hold, begin_issuance=begin, finish_issuance=finish)
    call = g['locked_call']
    now = 10000
    args = dict(mode='commit', unit=row['unit'], sku=row['sku'], grade='B', price=1200, buyer='buyer-1',
                request='m-confirm', quantity=1, agreed=True, ready=True, budget=1200, min_profit=300)
    quote = {'ts': now - 60, 'from': 'buyer-1', 'text': '총각김치 있나요?', 'reply': 'B등급 1개 1,200크레딧입니다. 구매하시겠어요?'}

    def refused(a, rows):
        try:
            out = call(a, FixtureKit(), [row], api, now, rows=rows)
        except ValueError:
            return True
        return 'checkout_jwt' not in out

    # 2. no reservation and no signature without a recorded quote to the same buyer at the same price
    assert refused(args, [])                                                      # inquiry only, nothing quoted
    assert refused(args, [dict(quote, ts=now - 901)])                             # quote too old
    assert refused(args, [dict(quote, reply='B등급 1개 1,300크레딧입니다.')])       # another price
    assert refused(args, [dict(quote, **{'from': 'buyer-2'})])                    # another buyer
    assert refused(dict(args, request=''), [quote])                               # no confirming message id
    assert refused(dict(args, mode='hold', request=None), [quote])
    assert refused(dict(args, ready=False), [quote])                              # v7 readiness still enforced
    assert not called and not state['units']
    # 3. a quoted, confirmed buyer gets exactly one signed checkout
    out = call(args, FixtureKit(), [row], api, now, rows=[quote])
    assert jwt_payload(out['checkout_jwt'], wallet.address)['price'] == 1200
    assert called == ['hold', 'issue', 'sign', 'commit']
    # 4. a repeat request does not reserve or sign again (no duplicate issuance)
    assert refused(args, [quote])
    assert called == ['hold', 'issue', 'sign', 'commit']
    # 5. 1,200 also matches the unformatted price form
    assert g['quote_evidence']('buyer-1', 1200, now, [dict(quote, reply='가격 1200 크레딧')])
    return 'v7+v6 regression; quote-then-confirm required for hold/commit; old/other-price/other-buyer quotes refused; no duplicate signature'
