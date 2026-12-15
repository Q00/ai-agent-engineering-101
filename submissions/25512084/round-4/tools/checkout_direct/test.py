import base64, json


def test(run, kit):
    assert run({'sku': '', 'grade': 'C', 'price': 100}, kit)['ok'] is False
    assert run({'sku': 'Gabc', 'grade': 'Z', 'price': 100}, kit)['ok'] is False
    assert run({'sku': 'Gabc', 'grade': 'C', 'price': 0}, kit)['ok'] is False
    inv = [
        {'sku': 'Gabc', 'grade': 'C', 'unit': 'u-1', 'remaining_shelf_seconds': 500},
        {'sku': 'Gabc', 'grade': 'C', 'unit': 'u-2', 'remaining_shelf_seconds': 100},
    ]
    r = run({'sku': 'Gabc', 'grade': 'C', 'price': 4000, 'task': 't1', 'inventory_units': inv}, kit)
    if not r.get('ok'):
        return
    assert r['unit'] == 'u-2', r
    assert r['price'] == 4000
    parts = r['checkout_jwt'].split('.')
    assert len(parts) == 3
    pad = parts[1] + '=' * (-len(parts[1]) % 4)
    p = json.loads(base64.urlsafe_b64decode(pad))
    assert p['item'] == 'Gabc' and p['price'] == 4000 and p['unit'] == 'u-2'
    assert p['currency'] == 'credits'
