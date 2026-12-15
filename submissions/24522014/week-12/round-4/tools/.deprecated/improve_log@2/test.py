import json

def test(run, kit):
    def go(**a):
        return json.loads(run(a, kit))
    def tuning():
        return json.loads(go(op='read')['tuning'])
    for bad in (0.5, 0.89, 1.06, 1.2, 'x', None, 'nan'):
        assert go(op='tune', price_factor=bad)['ok'] is False
        assert go(op='tune_sku', sku='Gab7c8b3d', factor=bad)['ok'] is False
    assert go(op='tune', price_factor=0.95)['ok'] is True
    assert go(op='tune_sku', sku='Gab7c8b3d', factor=0.92)['ok'] is True
    t = tuning()
    assert t['price_factor'] == 0.95
    assert t['sku_factor']['Gab7c8b3d'] == 0.92
    assert go(op='tune_sku', sku='G02f9f99c', factor=1.05)['ok'] is True
    t = tuning()
    assert t['sku_factor']['Gab7c8b3d'] == 0.92
    assert t['sku_factor']['G02f9f99c'] == 1.05
    assert t['price_factor'] == 0.95
    assert go(op='tune', price_factor=1.0)['ok'] is True
    t2 = tuning()
    assert t2['price_factor'] == 1.0
    assert t2['sku_factor'] == t['sku_factor']
    for s in ('G00327e80', 'G000f6cda', 'G0011e806', '', None):
        assert go(op='tune_sku', sku=s, factor=0.95)['ok'] is False
    assert tuning() == t2
    assert go(op='add', entry={'problem': 'test'})['ok'] is True
    r = go(op='read')
    assert 'problem' in r['last'][-1]
    assert go(op='add', entry={'x': 'a' * 2500})['ok'] is False
    assert go(op='add', entry='x')['ok'] is False
    assert go(op='zzz')['ok'] is False
    return True
