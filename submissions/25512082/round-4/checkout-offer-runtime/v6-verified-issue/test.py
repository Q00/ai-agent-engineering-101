from pathlib import Path
from runpy import run_path
from contextlib import nullcontext
from sys import path


def test(run, kit):
    base = 'checkout-offer-runtime/v5-issue-buyer/'
    run_path(base + 'regression.py')['test'](run_path(base + 'logic.py')['run'], kit)
    path.insert(0, str(Path('runtime/v5.2').resolve()))
    from market_kit import jwt_sign, jwt_payload
    from maroo import Wallet
    key = Wallet.generate()
    unit = 'fixture-unit'
    row = {'unit': unit, 'sku': 'fixture', 'grade': 'B', 'cost': 100, 'expires_at': 20000, 'cert': 'fixture-cert'}
    args = {'mode': 'issue', 'unit': unit, 'sku': 'fixture', 'grade': 'B', 'price': 800,
            'buyer': 'fixture-buyer', 'hold_ref': 'ref', 'ready': True, 'budget': 800}
    entry = {'until': 11500, 'phase': 'held'}
    state = {'units': {unit: entry}, 'dirty': {}}
    signed = []

    def begin(*_):
        if entry['phase'] != 'held':
            raise ValueError('already reserved')
        entry['phase'] = 'issuing'

    def finish(_state, _unit, token, address, _now):
        signed.append(token)
        assert jwt_payload(token, address)['cert'] == row['cert']

    api = {'reservation_lock': nullcontext, 'journal': lambda: state,
           'available_listing': lambda *a, **k: {'quantity': 0}, 'begin_issuance': begin,
           'finish_issuance': finish}
    class MockKit:
        name = 'fixture'
        shop_url = 'https://example.invalid'
        corrupt = False
        def address(self, role):
            return key.address
        def sign_jwt(self, payload, role):
            return jwt_sign(key, dict(payload, cert='changed') if self.corrupt else payload)

    mock = MockKit()
    call = run.__globals__['locked_call']

    def rejected(attempt):
        try:
            call(attempt, mock, [row], api, 11000)
        except ValueError:
            return
        raise AssertionError('checkout was expected to be blocked')

    rejected(dict(args, quantity=2))
    assert entry['phase'] == 'held'
    mock.corrupt = True
    rejected(args)
    assert not signed and entry['phase'] == 'issuing'
    rejected(args)
    entry['phase'] = 'held'
    mock.corrupt = False
    result = call(args, mock, [row], api, 11000)
    assert result['checkout_jwt'] == signed[0] and 'payload' not in result
    assert jwt_payload(result['checkout_jwt'], key.address)['price'] == 800
    return 'v5 regression; single certified unit; altered signed payload blocked; original returned once'
