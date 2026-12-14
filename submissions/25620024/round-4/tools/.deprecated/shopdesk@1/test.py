import time


def test(run, kit):
    g = run.__globals__
    assert '집밥 재료 전문' in g['DESC'] and '② 다른 가게의 최근 거래가' in g['DESC'] and '⑥ 오픈 기념 특가 찬스' in g['DESC']
    now = int(time.time())
    lines = [{'id': 'i1', 'sku': 'oat', 'name': '특 귀리', 'grade': 'A', 'units': [{'unit': 'u1', 'price': 2000, 'floor': 1500, 'hours': 500, 'hold': False, 'ref': None, 'cert': 'c'}]}]
    assert g['desk_op']({'text': '귀리 있어요?'}, kit, lines, now) is None                   # not an op: the answer goes on
    sh = g['desk_op']({'op': 'shelf'}, kit, lines, now)
    assert sh['shelf'][0]['name'] == '특 귀리' and sh['shelf'][0]['grade'] == 'A' and 'data' not in sh
    assert isinstance(g['desk_op']({'op': 'leads'}, kit, lines, now)['leads'], list)
    assert run({}, kit)['ok']
