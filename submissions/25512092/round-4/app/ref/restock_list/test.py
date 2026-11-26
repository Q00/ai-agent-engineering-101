import time
def test(f, k):
    n = time.time()
    inv = [dict(unit='u1', sku='T1'), dict(unit='u0', sku='T1', expires_at=n - 9), dict(unit='u2', sku='T2'), dict(unit='u3', sku='T2'), dict(unit='u4', sku='T3')]
    i = [dict(sku='T1', target=3, est_cost=1000), dict(sku='T2', target=2), dict(sku='T3', target=1), dict(sku='T4', target=3, est_cost=400), dict(sku='T5', target=2, est_cost=1000), dict(sku='T6', target=1, est_cost=900)]
    r = f(dict(items=i, max_spend=3500, _inventory=inv, _reserved={'u3': {'until': n + 600}}, _price={'T4': 400}), k)
    assert [x['result'] for x in r['results']] == ['bought', 'bought', 'enough', 'bought', 'skipped_budget', 'skipped_budget']
    assert [x['qty'] for x in r['results'][:4]] == [2, 1, 0, 1] and r['spent'] == 3400
    assert 'total' not in r['results'][4] and 'total' not in r['results'][5]
    b = dict(_inventory=[], _reserved={})
    r = f(dict(b, items=[dict(sku='T7', target=3)], max_spend=2500), k)
    assert r['results'][0]['result'] == 'bought' and r['results'][0]['qty'] == 2 and r['spent'] == 2000
    r = f(dict(b, items=[dict(sku='T8', target=1), dict(sku='T9', target=1)], _grade={'T8': 'C', 'T9': 'C'}, _shelf={'T9': 720}), k)
    assert [x['result'] for x in r['results']] == ['skipped_grade', 'bought'] and r['spent'] == 1000
    r = f(dict(b, items=[dict(sku='T1', target=1), dict(sku='T2', target=1)], _t0=n - 130), k)
    assert [x['result'] for x in r['results']] == ['skipped_time', 'skipped_time'] and r['spent'] == 0
    assert f(dict(b, items=[dict(sku='T5', qty=2)]), k)['spent'] == 2000
