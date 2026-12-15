from runpy import run_path
from unittest.mock import patch

import httpx


def test(run, kit):
    actual = run.__globals__.get('invoke', run)
    env = actual.__globals__
    prior = env['prior']
    run_path('a2a-catalog-runtime/v8-stock-conditional/test.py')['test'](prior['run'], kit)
    row = {'unit': 'u-egg', 'sku': 'Gab7c8b3d', 'name': '유정란 20구', 'grade': 'C', 'expires_at': None}
    reserved = {'unit': 'u-rice', 'sku': 'G029cc05b', 'name': '새우·낙지볶음밥 10봉', 'grade': 'B', 'expires_at': None}
    state = {'units': {reserved['unit']: {'sku': reserved['sku'], 'phase': 'delivery_unknown', 'buyer': 'private'}}}
    card = {'products': [dict(row, price=3100, quantity=1), dict(reserved, price=14750, quantity=0)]}
    files = {'reservation-state.json': state, 'offers.json': {}, 'offers.archive.json': {}, 'card.json': card}
    calls = []

    def stock(_):
        calls.append(True)
        return [row, reserved]

    with patch.dict(prior, inventory=stock), patch.dict(env['catalog'], read=files.__getitem__):
        quote = run({'text': '유정란 20구 1개 살게요.'}, kit)
        assert '3,100' in quote['reply'] and not quote.get('data') and len(calls) == 1
        same = run({'text': '유정란 20구 C등급 3,100크레딧 1개 살게요.'}, kit)
        assert '가능하신지만' in same['reply'] and len(calls) == 2
        ready = {'sku': row['sku'], 'price': 3100, 'grade': 'C', 'quantity': 1, 'ready': True}
        assert run({'text': '', 'data': {'purchase': ready}}, kit) == {'defer': True}
        assert run({'text': '유정란 20구 C등급 3,100크레딧 1개 살게요. 바로 결제 가능합니다.'}, kit) == {'defer': True}
        duplicate = run({'text': '기존 새우·낙지볶음밥 10봉 결제서 재전송 부탁드립니다.'}, kit)
        assert '기존 예약' in duplicate['reply'] and 'private' not in str(duplicate) and len(calls) == 4
        blocked = run({'text': '새우·낙지볶음밥 10봉 1개 살게요.'}, kit)
        assert '기존 예약' in blocked['reply'] and not blocked.get('data')
        missing = run({'text': '삼겹살 500g 1개 살게요.'}, kit)
        assert '실재고가 확인되지 않습니다' in missing['reply']
        assert env['purchase_request']({'text': '햄야채볶음밥 10봉 1개 살게요.'}) is None
        assert env['purchase_request']({'text': '유정란 20구와 삼겹살 500g 주문할게요.'}) is None
        assert env['purchase_request']({'text': '유정란 20구 1개 3,100크레딧 이하로 구매할게요.'}) is None
        def unavailable(_):
            raise httpx.ConnectError('offline fixture')
        with patch.dict(prior, inventory=unavailable):
            assert '조건을 확인하지 못했습니다' in run({'text': '유정란 20구 1개 살게요.'}, kit)['reply']
    return 'v8 regressions; exact-stock quote, ready handoff, reserved recovery, unavailable inventory'
