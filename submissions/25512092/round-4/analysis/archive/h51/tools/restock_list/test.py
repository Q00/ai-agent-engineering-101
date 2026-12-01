import time
def test(f, k):
    n = time.time()
    inv = [dict(unit='u1', sku='T1'), dict(unit='u0', sku='T1', expires_at=n - 9), dict(unit='u2', sku='T2'), dict(unit='u3', sku='T2'), dict(unit='u4', sku='T3')]
    i = [dict(sku='T1', target=3), dict(sku='T2', target=2), dict(sku='T3', target=1), dict(sku='T4', target=2)]
    r = f(dict(items=i, max_spend=3500, _inventory=inv, _reserved={'u3': {'until': n + 600}}), k)
    assert [x['result'] for x in r['results']] == ['bought', 'bought', 'enough', 'skipped_cap']
    assert [x['qty'] for x in r['results']] == [2, 1, 0, 2] and r['spent'] == 3000
    assert f(dict(items=[dict(sku='T5', qty=2)], _inventory=[], _reserved={}), k)['spent'] == 2000
