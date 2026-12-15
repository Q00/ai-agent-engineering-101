import json

def test(run, kit):
    def go(**a):
        return json.loads(run(a, kit))
    def tuning():
        return json.loads(go(op='read')['tuning'])
    for bad in (0.5, 0.89, 1.06, 1.2, 'x', None, 'nan'):
        assert go(op='tune', price_factor=bad)['ok'] is False
    for bad in (0.5, 0.79, 1.06, 1.2, 'x', None, 'nan', True):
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
    for s in ('G00327e80', 'G000f6cda', 'G0011e80', 'G0011e806x', 'g0011e806', 'GZZ11e806', '', None, 5):
        assert go(op='tune_sku', sku=s, factor=0.95)['ok'] is False
    assert tuning() == t2
    assert go(op='tune_sku', sku='G0011e806', factor=0.8)['ok'] is True
    assert go(op='tune_sku', sku='G159be1f8', factor=0.85)['ok'] is True
    t3 = tuning()
    assert t3['sku_factor']['G0011e806'] == 0.8 and t3['sku_factor']['G159be1f8'] == 0.85 and t3['sku_factor']['Gab7c8b3d'] == 0.92 and t3['price_factor'] == 1.0
    assert go(op='add', entry={'problem': 'test'})['ok'] is True
    r = go(op='read')
    assert 'problem' in r['last'][-1]
    assert go(op='add', entry={'x': 'a' * 2500})['ok'] is False
    assert go(op='add', entry='x')['ok'] is False
    assert go(op='zzz')['ok'] is False
    return True
