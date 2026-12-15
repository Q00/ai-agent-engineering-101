from runpy import run_path
from unittest.mock import patch


def test(run, kit):
    actual = run.__globals__.get('invoke', run)
    base = actual.__globals__['base']
    run_path('a2a-catalog-runtime/v6-partial-lookup/test.py')['test'](base['run'], kit)
    state = {'units': {'u-test': {'sku': 'G029cc05b', 'phase': 'delivery_unknown', 'buyer': 'private'}}}
    with patch.dict(base, read=lambda _: state):
        result = run({'text': '기존 새우·낙지볶음밥 결제서 재전송 부탁드립니다.'}, kit)
    assert '기존 예약' in result['reply'] and 'private' not in str(result) and 'data' not in result
    with patch.dict(base, read=lambda _: state):
        assert run({'mode': 'preflight', 'unit': 'u-test', 'checkout_jwt': 'bad'}, kit) == {'valid': False}
    return 'v6 catalog regression, reserved checkout routing without disclosure, invalid candidate rejected'
