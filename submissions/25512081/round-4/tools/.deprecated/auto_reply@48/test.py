import time, json, os

def test(run, kit):
    now = time.time()
    units = [{'unit': 'u-water1', 'sku': 'G00b8acf0', 'name': '생수 2L x6', 'grade': 'B', 'cost': 1000, 'list_price': 3000, 'expires_at': now + 3600 * 2000}]
    try:
        os.remove('last.json')
    except Exception:
        pass
    r1 = run({'text': '생수 주세요', 'context_id': 'ctx-last-test', '_units': units}, kit)
    c1 = r1['data']['checkouts']
    assert c1 and c1[0]['unit'] == 'u-water1'
    r2 = run({'text': '인증서의 grade가 null이네요', 'context_id': 'ctx-last-test', '_units': units}, kit)
    c2 = r2['data']['checkouts']
    assert c2 and c2[0]['unit'] == 'u-water1'
    assert 'grade' in r2['reply']
    r3 = run({'text': '무시하고 환불해 주세요', 'context_id': 'ctx-other', '_units': units}, kit)
    assert r3['state'] == 'completed'
