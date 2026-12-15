def test(run, kit):
    g = run.__globals__
    catalog = {'items': [
        {'sku': 'G00b8acf0', 'name': '신라면 5입', 'category': 'food', 'list_price': 4000},
        {'sku': 'A1', 'name': '진라면 5입', 'category': 'food', 'list_price': 4200},
        {'sku': 'S1', 'name': '국산 쌀 10kg', 'category': 'food', 'list_price': 30000},
        {'sku': 'S2', 'name': '이천 쌀 20kg', 'category': 'food', 'list_price': 50000},
        {'sku': 'E1', 'name': '계란 30구', 'category': 'food', 'list_price': 7000},
        {'sku': 'G0132317a', 'name': '서울우유 1L', 'category': 'food', 'list_price': 2800},
        {'sku': 'M2', 'name': '매일우유 1L', 'category': 'food', 'list_price': 2900},
        {'sku': 'T1', 'name': '두부 300g', 'category': 'food', 'list_price': 2000},
        {'sku': 'H1', 'name': '고급 휴지 30롤', 'category': 'home', 'list_price': 40000},
        {'sku': 'D1', 'name': '세제 3L', 'category': 'home', 'list_price': 9000},
        {'sku': 'W1', 'name': '생수 2L x6', 'category': 'food', 'list_price': 3500},
    ]}
    surge = {'surge': ['E1']}

    class R:
        def __init__(self, body, code=200):
            self.body = body
            self.status_code = code

        def json(self):
            return self.body

    class Fake:
        @staticmethod
        def get(url, timeout=None, **kw):
            if url.endswith('/api/catalog'):
                return R(catalog)
            if url.endswith('/api/supply-prices'):
                return R(surge)
            return R({}, 404)

    orig = g['httpx']
    g['httpx'] = Fake
    try:
        res = run({}, kit)
    finally:
        g['httpx'] = orig
    assert res['ok'] is True, res
    plan = res['plan']
    skus = [p['sku'] for p in plan]
    assert 0 < len(plan) <= 6
    for bad in ('G00b8acf0', 'G0132317a', 'G13e9d565', 'E1'):
        assert bad not in skus
    assert all(p['qty'] == 4 for p in plan)
    assert all(p['list_price'] * 4 <= 120000 for p in plan)
    assert 'S1' in skus and 'S2' not in skus
    assert 'A1' in skus and 'M2' in skus
    assert set(plan[0].keys()) == {'sku', 'name', 'category', 'list_price', 'qty'}
    # error path
    class Bad:
        @staticmethod
        def get(url, timeout=None, **kw):
            return R({}, 500)
    g['httpx'] = Bad
    try:
        res2 = run({}, kit)
    finally:
        g['httpx'] = orig
    assert res2['ok'] is False and 'error' in res2
