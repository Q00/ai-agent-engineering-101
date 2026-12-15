class R:
    def __init__(s, code, body):
        s.status_code = code; s.b = body; s.headers = {'date': 'Thu, 26 Nov 2026 00:00:00 GMT'}
    def json(s):
        return s.b

def make(routes):
    class H:
        @staticmethod
        def get(url, timeout=None):
            for k, v in routes.items():
                if k in url:
                    return v
            return R(404, {})
    return H

def test(run, kit):
    g = run.__globals__
    rb = g['restock_block']
    b = rb({'now': 1000, 'closes_at': 1500, 'open': False}, None)
    assert b['opens_at'] == 1320 and b['seconds_to_open'] == 320 and b['open'] is False, b
    assert b['seconds_to_close'] == 500 and b['source'] == 'derived'
    b2 = rb({'now': 2000, 'closes_at': 1500}, None)
    assert b2['opens_at'] == 2520 and b2['opens_at'] is not None
    b3 = rb({'now': 1400, 'closes_at': 1500}, None)
    assert b3['open'] is True and b3['seconds_to_open'] == 0
    led = {'now': 1000, 'entries': [
        {'seq': 1, 'kind': 'supply', 'ts': 100, 'data': {'shop': kit.name, 'sku': 'G00000001', 'unit': 'u1'}},
        {'seq': 2, 'kind': 'settle', 'ts': 900, 'data': {'shop': 'x', 'sku': 'G00000001', 'unit': 'u1', 'amount': 1000, 'name': '두부'}},
        {'seq': 3, 'kind': 'settle', 'ts': 950, 'data': {'shop': 'y', 'sku': 'G00000002', 'unit': 'u9', 'amount': 500}}]}
    shops = {'shops': [
        {'name': 'a', 'stock': {'G00000001': 2}}, {'name': 'b', 'stock': [{'sku': 'G00000001', 'qty': 1}]},
        {'name': 'c', 'stock': {'G00000001': 1, 'G00000002': 0}}, {'name': kit.name, 'stock': {'G00000002': 3}}]}
    sp = [{'sku': 'G00000002', 'price': 300, 'base': 100}]
    old = g['httpx']
    try:
        g['httpx'] = make({'restock': R(200, {'now': 1000, 'closes_at': 1500, 'open': False}), 'ledger': R(200, led),
                           'shops': R(200, shops), 'supply-prices': R(200, sp), 'village': R(200, {}), 'demand': R(200, {})})
        out = run({}, kit)
        assert out['ok'] is True, out
        assert out['restock']['opens_at'] == 1320
        assert out['our_sales']['count'] == 1 and out['our_sales']['revenue'] == 1000
        assert [h['sku'] for h in out['herd']] == ['G00000001']
        assert out['our_skus_in_surge'] == ['G00000002'] and 'G00000001' in out['our_skus_in_herd']
        assert out['top_sold'][0]['units'] == 1 and out['settle_count'] == 2
        g['httpx'] = make({'restock': R(200, {'now': 1000, 'closes_at': 1500}), 'ledger': R(500, {})})
        out2 = run({}, kit)
        assert out2['ok'] is False and 'ledger' in out2['errors']
    finally:
        g['httpx'] = old
