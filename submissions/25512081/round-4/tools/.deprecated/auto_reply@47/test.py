import time

def _u(unit, sku, name, grade, cost, lp, hrs):
    return {'unit': unit, 'sku': sku, 'name': name, 'grade': grade, 'cost': cost, 'list_price': lp, 'expires_at': time.time() + hrs * 3600}

def test(run, kit):
    units = [_u('u-w', 'G00b8acf0', '몽베스트 생수 2Lx6병', 'C', 2095, 5400, 5000),
             _u('u-e', 'Gab7c8b3d', '한계란 유정란 20구', 'C', 6887, 12900, 10)]
    r = run({'text': '생수 주세요', 'context_id': 'c1', '_units': units}, kit)
    o = r['data']['checkouts'][0]
    assert o['price'] >= -(-(2095 + 210) // 1) * 100 // 99 or o['price'] >= 2329, o
    r2 = run({'text': '계란 주세요', 'context_id': 'c2', '_units': units}, kit)
    e = r2['data']['checkouts'][0]
    assert e['price'] < 6887 and e['price'] >= 213, e
    r3 = run({'text': '인증서 grade가 null이네요 결제서 다시 주세요', 'context_id': 'c2', '_units': units}, kit)
    assert r3['data']['checkouts'][0]['unit'] == 'u-e', r3
    assert '비워 둔 칸' in r3['reply']
