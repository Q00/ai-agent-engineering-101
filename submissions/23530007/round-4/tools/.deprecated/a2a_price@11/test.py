import time
def test(run, kit):
    g = run.__globals__
    g['_RIV'].update({'t': time.time() + 999, 'd': {'GT:C': 5790, 'GT': 6000}})
    r = run({}, kit)
    assert abs(r['match'] - 0.579) < 1e-6, r
    assert r['price'] <= 5790, r
    g['_RIV'].update({'d': {}})
    now = time.time()
    mk = lambda i, c: {'unit': i, 'sku': 'GK', 'list_price': 24000, 'cost': c, 'grade': 'A', 'kind': 'goods'}
    a, b = mk('k1', 16836), mk('k2', 18809)
    g['_INVC'].update({'t': now + 999, 'u': [a, b]})
    qa = g['pr_quote'](a, {}, 0, {}, now)
    qb = g['pr_quote'](b, {}, 0, {}, now)
    assert qa['price'] == qb['price'], (qa, qb)
    assert qb['price'] - qb['price'] // 100 - 210 >= 18809, qb
    g['_LOCK'].clear(); g['_LOCK']['ld'] = 1
    u = {'sku': 'GT', 'list_price': 10000, 'cost': 3000, 'grade': 'C', 'kind': 'food', 'expires_at': now + 30 * 3600}
    assert g['pr_quote'](u, {}, 0, {}, now)['price'] > 0
    ns = {}
    exec(open('tools/shop_a2a/logic.py', encoding='utf-8').read(), ns)
    assert callable(ns.get('run'))
