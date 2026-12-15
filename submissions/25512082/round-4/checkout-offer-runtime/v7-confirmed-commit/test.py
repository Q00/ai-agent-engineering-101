from contextlib import nullcontext
from pathlib import Path
from runpy import run_path
from sys import path


def test(run, kit):
    v6 = 'checkout-offer-runtime/v6-verified-issue/'
    run_path(v6 + 'test.py')['test'](run, kit)
    path.insert(0, str(Path('runtime/v5.2').resolve()))
    from maroo import Wallet
    from market_kit import jwt_sign, jwt_payload
    wallet = Wallet.generate()
    row = dict(unit='fixture-unit', sku='fixture', grade='B', cost=650, cert='fixture-cert', expires_at=20000)
    state = dict(units={}, dirty={})
    called = []

    def listing(*args, allow_reserved):
        assert not allow_reserved
        if state['units']:
            raise ValueError('already reserved')
        return {'quantity': 1}

    def hold(_, unit, public, physical, now, route, buyer, profit):
        called.append('hold')
        entry = dict(reference='fixture-hold', until=now+1800, phase='held', buyer=buyer)
        state['units'][unit] = entry
        return entry

    def begin(_, unit, entry, reference, price, route, args, now):
        assert entry is state['units'][unit] and reference == entry['reference']
        assert entry['buyer'] == args['buyer'] and args['budget'] >= price
        called.append('issue')
        entry['phase'] = 'issuing'

    def finish(_, unit, token, address, now):
        assert jwt_payload(token, address)['cert'] == row['cert']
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
    call = run.__globals__['locked_call']
    quote = dict(mode='commit', unit=row['unit'], sku=row['sku'], grade='B', price=1200,
                 buyer='fixture-buyer', quantity=1, agreed=True, ready=True, budget=1200, min_profit=300)

    def reject(args):
        try:
            call(args, FixtureKit(), [row], api, 10000)
        except ValueError:
            return
        raise AssertionError('checkout should have been rejected')

    for bad in (dict(quote, ready=False), dict(quote, agreed=False), dict(quote, budget=1199),
                dict(quote, quantity=2), dict(quote, hold_ref='old'), dict(quote, route='expiry')):
        reject(bad)
    assert not called and not state['units']
    token = call(quote, FixtureKit(), [row], api, 10000)['checkout_jwt']
    assert jwt_payload(token, wallet.address)['price'] == 1200
    reject(quote)
    assert called == ['hold', 'issue', 'sign', 'commit']
    return 'v6 regression; one-lock checkout; no reservation before readiness; repeat does not sign'
