import json
import time
def test(f, k):
    n = time.time()
    inv = [dict(unit='u1', sku='T1'), dict(unit='u0', sku='T1', expires_at=n - 9), dict(unit='u2', sku='T2'), dict(unit='u3', sku='T2'), dict(unit='u4', sku='T3')]
    i = [dict(sku='T1', target=3, est_cost=1000), dict(sku='T2', target=2), dict(sku='T3', target=1), dict(sku='T4', target=3, est_cost=400), dict(sku='T5', target=2, est_cost=1000), dict(sku='T6', target=1, est_cost=900)]
    r = f(dict(items=i, max_spend=3500, _inventory=inv, _reserved={'u3': {'until': n + 600}}, _price={'T4': 400}, _est={}), k)
    assert [x['result'] for x in r['results']] == ['bought', 'bought', 'enough', 'bought', 'skipped_budget', 'skipped_budget']
    assert [x['qty'] for x in r['results'][:4]] == [2, 1, 0, 1] and r['spent'] == 3400
    assert 'total' not in r['results'][4] and 'total' not in r['results'][5]
    b = dict(_inventory=[], _reserved={}, _est={})
    r = f(dict(b, items=[dict(sku='T7', target=3)], max_spend=2500), k)
    assert r['results'][0]['result'] == 'bought' and r['results'][0]['qty'] == 2 and r['spent'] == 2000
    g = {'T10': ['BCB', 'BB'], 'T11': ['CB', 'C'], 'T8': ['CC', 'B'], 'T9': 'C', 'T12': 'C'}
    i = [dict(sku='T10', target=3), dict(sku='T11', target=2), dict(sku='T8', target=2), dict(sku='T9', target=1), dict(sku='T12', target=1)]
    r = f(dict(b, items=i, _grade=g, _shelf={'T9': 168, 'T12': 720, 'T10': 96}), k)
    assert [x['result'] for x in r['results']] == ['bought', 'skipped_grade', 'skipped_grade', 'bought', 'bought']
    assert r['results'][0]['qty'] == 2 and g['T8'] == ['B'] and r['spent'] == 4000
    assert r['results'][0]['requote'] is True and 'requote' not in r['results'][3]
    i = [dict(sku='P1', target=1), dict(sku='P2', target=1), dict(sku='P3', target=1, est_cost=1000), dict(sku='P4', target=1, est_cost=1000), dict(sku='P5', target=1, est_cost=1000)]
    m = {'P1': [1000, 9], 'P2': [1000, 9], 'P5': [9000, 4]}
    r = f(dict(b, items=i, _med=m, _price={'P1': 500, 'P2': 400, 'P3': 1200, 'P4': 1100, 'P5': 1200}), k)
    assert [x['result'] for x in r['results']] == ['skipped_price', 'bought', 'skipped_price', 'bought', 'skipped_price']
    g = {'T13': ['BC', 'B']}
    r = f(dict(b, items=[dict(sku='T13', target=2)], _grade=g, _lag=0.3, _t0=time.time() - 123.9), k)
    assert r['results'][0]['result'] == 'skipped_time' and g['T13'] == ['B']
    r = f(dict(b, items=[dict(sku='T1', target=1), dict(sku='T2', target=1)], _t0=n - 130), k)
    assert [x['result'] for x in r['results']] == ['skipped_time', 'skipped_time'] and r['spent'] == 0
    assert f(dict(b, items=[dict(sku='T5', qty=2)]), k)['spent'] == 2000
    t = time.time()
    i = [dict(sku='E1', target=1, est_cost=1000), dict(sku='E2', target=1, est_cost=1000), dict(sku='E3', target=1, est_cost=1000)]
    r = f(dict(b, items=i, _est={'E1': [1300, t], 'E2': [1300, t - 90000]}, _price={'E3': 900}), k)
    assert [x['result'] for x in r['results']] == ['skipped_price', 'bought', 'bought']
    assert r['results'][0]['why'] == 'est' and 'total' not in r['results'][0]
    e = json.load(open('test_restock_est.json'))
    assert e['E3'][0] == 900 and e['E2'][0] == 1000
    r = f(dict(_inventory=[], _reserved={}, items=[dict(sku='E3', target=5, est_cost=2000)], max_spend=2000, _price={'E3': 900}), k)
    assert r['results'][0]['qty'] == 2 and r['spent'] == 1800
