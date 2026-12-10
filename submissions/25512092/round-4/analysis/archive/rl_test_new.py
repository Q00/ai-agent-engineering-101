import time
def test(f, k):
    n = time.time()
    def I(s, t=1, e=0):
        return dict(sku=s, target=t, est_cost=e)
    def R(r):
        return ' '.join(x['result'] for x in r['results'])
    inv = [dict(unit=u, sku=s) for u, s in [('u1', 'T1'), ('u2', 'T2'), ('u3', 'T2'), ('u4', 'T3')]] + [dict(unit='u0', sku='T1', expires_at=n - 9)]
    r = f(dict(items=[I('T1', 3, 1000), I('T2', 2), I('T3'), I('T4', 3, 400), I('T5', 2, 1000), I('T6', 1, 900)], max_spend=3500, _inventory=inv, _reserved={'u3': {'until': n + 600}}, _price={'T4': 400}), k)
    assert R(r) == 'bought bought enough bought skipped_budget skipped_budget' and r['spent'] == 3400
    assert [x['qty'] for x in r['results'][:4]] == [2, 1, 0, 1] and not any('total' in x for x in r['results'][4:])
    b = dict(_inventory=[], _reserved={})
    r = f(dict(b, items=[I('T7', 3)], max_spend=2500), k)
    assert R(r) == 'bought' and r['results'][0]['qty'] == 2 and r['spent'] == 2000
    g = {'T10': ['BCB', 'BB'], 'T11': ['CB', 'C'], 'T8': ['CC', 'B'], 'T9': 'C', 'T12': 'C'}
    r = f(dict(b, items=[I('T10', 3), I('T11', 2), I('T8', 2), I('T9'), I('T12')], _grade=g, _shelf={'T9': 168, 'T12': 720, 'T10': 96}), k)
    assert R(r) == 'bought skipped_grade skipped_grade bought bought' and r['spent'] == 4000 and g['T8'] == ['B']
    assert r['results'][0]['qty'] == 2 and r['results'][0]['requote'] is True and 'requote' not in r['results'][3]
    p = {'P1': 500, 'P2': 400, 'P3': 1200, 'P4': 1100, 'P5': 1200}
    r = f(dict(b, items=[I('P1'), I('P2'), I('P3', 1, 1000), I('P4', 1, 1000), I('P5', 1, 1000)], _med={'P1': [1000, 9], 'P2': [1000, 9], 'P5': [9000, 4]}, _price=p), k)
    assert R(r) == 'skipped_price bought skipped_price bought skipped_price'
    g = {'T13': ['BC', 'B']}
    r = f(dict(b, items=[I('T13', 2)], _grade=g, _lag=0.3, _t0=time.time() - 123.9), k)
    assert R(r) == 'skipped_time' and g['T13'] == ['B']
    r = f(dict(b, items=[I('T1'), I('T2')], _t0=n - 130), k)
    assert R(r) == 'skipped_time skipped_time' and r['spent'] == 0
    assert f(dict(b, items=[dict(sku='T5', qty=2)]), k)['spent'] == 2000
