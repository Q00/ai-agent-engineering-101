import time
def test(run, kit):
    g = run.__globals__
    g['_RIV'].update({'t': time.time() + 999, 'd': {'GT:C': 5790, 'GT': 6000}})
    r = run({}, kit)
    assert abs(r['match'] - 0.579) < 1e-6, r
    assert r['price'] <= 5790, r
    g['_RIV'].update({'d': {}})
    u = {'sku': 'GT', 'list_price': 10000, 'cost': 3000, 'grade': 'C', 'kind': 'food', 'expires_at': time.time() + 30 * 3600}
    q = g['pr_quote'](u, {}, 0, {}, time.time())
    assert q['price'] > 0, q
    ns = {}
    src = open('tools/shop_a2a/logic.py', encoding='utf-8').read()
    exec(src, ns)
    assert callable(ns.get('run'))
