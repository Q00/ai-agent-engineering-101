import time
def test(f, k):
    n = time.time()
    def I(s, t=1, e=0):
        return dict(sku=s, target=t, est_cost=e)
    def R(r, *w):
        assert ' '.join(x['result'].split('_')[-1] for x in r['results']) == ' '.join(w), r
        return r['results']
    b = dict(_inventory=[], _reserved={})
    inv = [dict(unit='u' + s, sku='T' + s[0]) for s in ['1', '2', '2b', '3']] + [dict(unit='u0', sku='T1', expires_at=n - 9)]
    r = f(dict(items=[I('T1', 3, 1000), I('T2', 2), I('T3'), I('T4', 3, 400), I('T5', 2, 1000), I('T6', 1, 900)], max_spend=3500, _inventory=inv, _reserved={'u2b': {'until': n + 600}}, _price={'T4': 400}), k)
    x = R(r, 'bought', 'bought', 'enough', 'bought', 'budget', 'budget')
    assert [y['qty'] for y in x[:4]] == [2, 1, 0, 1] and r['spent'] == 3400 and not any('total' in y for y in x[4:])
    r = f(dict(b, items=[I('T7', 3)], max_spend=2500), k)
    assert R(r, 'bought')[0]['qty'] == 2 and r['spent'] == 2000
    g = {'T10': ['BCB', 'BB'], 'T11': ['CB', 'C'], 'T8': ['CC', 'B'], 'T9': 'C', 'T12': 'C'}
    r = f(dict(b, items=[I('T10', 3), I('T11', 2), I('T8', 2), I('T9'), I('T12')], _grade=g, _shelf={'T9': 168, 'T12': 720, 'T10': 96}), k)
    x = R(r, 'bought', 'grade', 'grade', 'bought', 'bought')
    assert x[0]['qty'] == 2 and x[0]['requote'] is True and 'requote' not in x[3] and g['T8'] == ['B'] and r['spent'] == 4000
    m = {'P1': [1000, 9], 'P2': [1000, 9], 'P5': [9000, 4]}
    R(f(dict(b, items=[I('P1'), I('P2'), I('P3', 1, 1000), I('P4', 1, 1000), I('P5', 1, 1000)], _med=m, _price={'P1': 500, 'P2': 400, 'P3': 1200, 'P4': 1100, 'P5': 1200}), k), 'price', 'bought', 'price', 'bought', 'price')
    g = {'T13': ['BC', 'B']}
    R(f(dict(b, items=[I('T13', 2)], _grade=g, _lag=0.3, _t0=time.time() - 123.9), k), 'time')
    assert g['T13'] == ['B']
    assert f(dict(b, items=[I('T1'), I('T2')], _t0=n - 130), k)['spent'] == 0
    assert f(dict(b, items=[dict(sku='T5', qty=2)]), k)['spent'] == 2000
