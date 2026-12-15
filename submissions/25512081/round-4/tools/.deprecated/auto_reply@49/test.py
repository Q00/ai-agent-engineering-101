import time

def test(run, kit):
    now = time.time()
    units = [{'unit': 'u-test-water', 'sku': 'Gwater0001', 'name': '생수 2L 6입', 'grade': 'B', 'cost': 1000,
              'list_price': 2500, 'expires_at': now + 1000 * 3600, 'listed_at': now - 200 * 3600}]
    r1 = run({'text': '생수 주세요', 'context_id': 'ctx-one', 'claimed_from': 'buyer-x', '_units': units}, kit)
    c1 = r1['data']['checkouts']
    assert c1 and c1[0]['unit'] == 'u-test-water'
    r2 = run({'text': '인증서 grade가 null인데 다시 결제서 주세요', 'context_id': 'ctx-two', 'claimed_from': 'buyer-x', '_units': units}, kit)
    c2 = r2['data']['checkouts']
    assert c2 and c2[0]['unit'] == 'u-test-water'
    assert c2[0]['checkout_jwt']
    assert '전체의 0%' not in r2['reply']
    assert '%' in r2['reply']
    r3 = run({'text': '생수 grade null 다시', 'context_id': 'ctx-three', 'claimed_from': 'buyer-y', '_units': units}, kit)
    assert r3['data']['checkouts']
    return True
