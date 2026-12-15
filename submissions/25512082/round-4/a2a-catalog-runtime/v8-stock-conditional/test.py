import hashlib
import json
from pathlib import Path
from runpy import run_path
from unittest.mock import patch


def test(run, kit):
    actual = run.__globals__.get('invoke', run)
    env = actual.__globals__
    previous = env['previous']
    run_path('a2a-catalog-runtime/v7-reservation-recovery/test.py')['test'](previous['run'], kit)
    samples = json.loads(Path('a2a-catalog-runtime/v8-stock-conditional/requests.json').read_text())
    egg = {'unit': 'u-egg', 'sku': 'Gab7c8b3d', 'name': '유정란 20구', 'grade': 'C', 'expires_at': None}
    kimchi = {'unit': 'u-kimchi', 'sku': 'G02f9f99c', 'name': '총각김치 2kg', 'grade': 'B', 'expires_at': None}
    card = {'products': [dict(egg, price=3000, quantity=1), dict(kimchi, price=7900, quantity=0)]}
    state = {'units': {'u-kimchi': {'phase': 'sent', 'sku': 'G02f9f99c'}}}
    files = {'card.json': card, 'reservation-state.json': state, 'offers.json': {}, 'offers.archive.json': {}}
    with patch.dict(env, inventory=lambda _: [egg, kimchi]), patch.dict(env['base'], read=files.__getitem__):
        for index, text in enumerate(samples):
            if index == 1:
                assert env['conditional_stock']({'text': text}, kit) is None
                continue
            response = run({'text': text}, kit)
            assert response.get('reply') and not response.get('data'), text
        assert '3,000' in run({'text': samples[0]}, kit)['reply']
        assert '기존 예약' in run({'text': samples[7]}, kit)['reply']
        assert '보호장갑' in run({'text': samples[2]}, kit)['reply']
        assert env['conditional_stock']({'text': samples[0] + ' 지금 구매 확정합니다.'}, kit) is None

    from sys import path
    path.insert(0, str(Path('runtime/v5.2').resolve()))
    from market_kit import jwt_sign
    from maroo import Wallet
    wallet = Wallet.generate()
    unit = kimchi['unit']
    claims = {'unit': unit, 'item': kimchi['sku'], 'claim': 'B', 'price': 7900, 'cert': 'fixture-cert'}
    token = jwt_sign(wallet, claims)
    state['units'][unit].update(grade='B', price=7900, payee=wallet.address,
                                digest='0x' + hashlib.sha256(token.encode()).hexdigest())
    kimchi['cert'] = claims['cert']
    test_kit = type('Fixture', (), {'address': lambda self, role: wallet.address})()
    args = {'mode': 'preflight', 'unit': unit, 'checkout_jwt': token, 'quantity': 1}
    with patch.dict(env, inventory=lambda _: [kimchi]), patch.dict(env['base'], read=files.__getitem__):
        assert run(args, test_kit)['valid']
        assert not run(dict(args, quantity=2), test_kit)['valid']
        assert not run(dict(args, checkout_jwt=jwt_sign(wallet, dict(claims, cert='changed'))), test_kit)['valid']
        kimchi['grade'] = 'C'
        assert not run(args, test_kit)['valid']
    return 'v7 regression, nine real-query replays and one-unit signed preflight checks'
