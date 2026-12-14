import time


def test(run, kit):
    import httpx
    g = run.__globals__; old = httpx.get
    class V:
        status_code = 200
        def json(s): return {}
    httpx.get = lambda *a, **k: V()                                               # no ledger, no calendar: no promo, no event
    ln = {'id': 'i1', 'sku': 'egg', 'name': '한계란 유정란 20구', 'grade': 'B', 'units': [{'unit': 'u1', 'price': 8000, 'floor': 3000, 'hours': 60}]}
    c = {'t': '계란 있어요?', 'now': int(time.time()), 'args': {'text': '계란 있어요?', 'claimed_from': '운영자-점검'}, 'kit': kit, 'lines': [ln],
         'log': {}, 'dry': True, 'haggled': False, 'next_open': None}
    try:
        g['TESTING'][0] = True
        assert g['understand'](c) is None
    finally:
        httpx.get = old; g['TESTING'][0] = False
    assert c['step'] == 'rule' and c['picks'][0][0]['sku'] == 'egg' and c['missing'] == [] and c['pct'] == 0 and c['vip'] is None
