import time


def test(run, kit):
    g = run.__globals__
    line = g['line_text']('한계란 유정란 20구', 'B', 60, 8429)
    for must in ('한계란 유정란 20구', '시장 인증 B등급', '남은 기한 60시간', '8,429크레딧', '결제서'):   # the things a customer needs to buy
        assert must in line, must
    assert run({'name': '귀리', 'grade': 'A', 'hours': 500, 'price': 8840}, kit)['line'].startswith('귀리')
    now = int(time.time())
    u = lambda i, price: {'unit': f'test-{i}-{now}', 'price': price, 'floor': 3000, 'hours': 60, 'hold': False, 'ref': None, 'cert': 'c'}
    ln1 = {'id': 'i1', 'sku': 'egg', 'name': '한계란 유정란 20구', 'grade': 'B', 'units': [u(1, 8000)]}
    ln2 = {'id': 'i2', 'sku': 'kim', 'name': '총각김치 2kg', 'grade': 'A', 'units': [u(2, 10000)]}
    c = {'picks': [(ln1, ln1['units'][0]), (ln2, ln2['units'][0])], 'lines': [ln1, ln2], 'kit': kit, 'args': {'claimed_from': '운영자-점검'},
         'now': now, 'dry': True, 'promo': False, 'settled': 3, 'nth': 4, 'pct': 5, 'rpct': 0, 'epct': 3, 'ename': '장날'}
    g['quote'](c)                                                                          # dry: nothing is reserved, booked or signed
    o = c['options']
    assert o[0]['checkout_jwt'] == 'DRY-RUN' and o[1]['checkout_jwt'] is None              # one checkout an answer
    assert o[0]['price'] == int(int(8000 * .95) * .97) and type(o[0]['price']) is int      # haggle 5%, then market day 3%
    assert 'cert' not in o[0] and o[0]['warranty_hours'] == 24
    assert '결제서 드립니다' in c['body'][0] and '5분간 잡아 두었습니다' in c['body'][1] and c['any_event']
