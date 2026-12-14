import time, math


def test(run, kit):
    g = run.__globals__; t = time.time()
    u = lambda i, sku, g_, exp: {'unit': i, 'sku': sku, 'name': sku, 'list_price': 12000, 'cost': 6000, 'grade': g_, 'expires_at': exp, 'cert': 'c'}
    lines = g['shelf']([u('u1', 'egg', 'B', t + 86400 * 3), u('u2', 'fish', 'C', t + 5 * 3600), u('u3', 'old', 'C', t - 10), u('u4', 'egg', 'B', t + 86400)], {'u4'}, int(t))
    by = {ln['sku']: ln for ln in lines}
    assert set(by) == {'egg', 'fish'} and len(by['egg']['units']) == 1         # expired and reserved units are not on the shelf
    assert by['egg']['units'][0]['price'] >= math.ceil((6000 * 1.10 + 210 + 103) / .99)
    assert by['fish']['units'][0]['clear'] and by['fish']['units'][0]['price'] == 3000   # under 6 h: half of cost
    c = g['shelf']([u('u9', 'tea', 'C', t + 86400 * 5)], set(), int(t))[0]['units'][0]
    assert not c['clear'] and 4200 <= c['price'] <= int(12000 * 0.58 * 0.9) and c['floor'] == 4200   # C: under the market, over 70% of cost
    assert g['for_clerk'](lines)[0]['count'] == 1 and g['warranty']({'hours': 5}) == 5 and g['warranty']({'hours': 99}) == 24
