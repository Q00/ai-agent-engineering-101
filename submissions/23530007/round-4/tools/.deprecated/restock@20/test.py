import json
def test(run, kit):
    t = json.load(open('ops/params.json', encoding='utf-8')).get('depth', {}).get('targets', {})
    ks = list(t)
    assert len(ks) >= 2
    a, b = ks[0], ks[1]
    have = {a: int(t[a]) + 5, b: 0}
    r = run({'_aug': {'plan': [{'sku': a, 'qty': 12}, {'sku': 'Gzzzz0000', 'qty': 3}], 'have': have}}, kit)['aug']
    skus = [x.get('sku') for x in r]
    assert a not in skus, r
    assert b in skus and r[skus.index(b)]['qty'] == int(t[b])
    assert 'Gzzzz0000' in skus and skus.index('Gzzzz0000') > skus.index(b)
    ds = [int(t[x['sku']]) - have.get(x['sku'], 0) for x in r if x.get('sku') in t]
    assert ds == sorted(ds, reverse=True), ds