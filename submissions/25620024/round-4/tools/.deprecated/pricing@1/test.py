import time, math


def test(run, kit):
    g = run.__globals__
    now = int(time.time()); rr = {'A': .85, 'B': .73, 'C': .58}
    fresh = {'updated_at': now - 60, 'skus': {'s': {'A': {'min': 8000, 'median': 9000, 'n': 3}}}}
    assert g['dyn_ref'](fresh, 's', 'A', rr, now) == 9000.0                               # the median, not the minimum
    assert abs(g['dyn_ref'](fresh, 's', 'B', rr, now) - 9000 / .85 * .73) < 1e-6          # another grade, scaled
    assert g['dyn_ref'](fresh, 'zz', 'A', rr, now) is None
    assert g['dyn_ref']({'updated_at': now - 7200, 'skus': fresh['skus']}, 's', 'A', rr, now) is None   # a stale sheet is not used
    assert g['dyn_price'](10000, 3000, 8500, 8000.0) == (7760, False)                     # 3% under the reference
    assert g['dyn_price'](10000, 8000, 8500, 8000.0) == (8000, True)                      # never under the floor
    assert g['dyn_price'](10000, 3000, 8500, None) == (8500, False)
    assert g['dyn_price'](7000, 3000, 5000, 8000.0) == (7000, False)                      # never over list
    assert g['promo_price'](10000, 3000, 0) == 9000 and g['promo_price'](10000, 9500, 0) == 9500
    assert g['promo_price'](10000, 3000, 3) == 10000 and g['promo_price'](10000, 3000, 9) == 9000
    assert g['haggle_price'](10000, 3000, 5) == 9500 and g['haggle_price'](10000, 3000, 50) == 9500   # 5% cap
    assert g['haggle_price'](10000, 9800, 5) == 9800
    t = time.time()
    inv = [{'unit': 'u1', 'sku': 'egg', 'name': '계란 20구', 'list_price': 12000, 'cost': 6000, 'grade': 'B', 'expires_at': t + 86400 * 3, 'cert': 'c'},
           {'unit': 'u2', 'sku': 'fish', 'name': '가자미', 'list_price': 12000, 'cost': 6000, 'grade': 'C', 'expires_at': t + 5 * 3600, 'cert': 'c'},
           {'unit': 'u3', 'sku': 'old', 'name': '지난 것', 'list_price': 9000, 'cost': 4000, 'grade': 'C', 'expires_at': t - 10, 'cert': 'c'}]
    lines = g['shelf'](inv, {'u9'}, int(t))
    by = {ln['sku']: ln for ln in lines}
    assert set(by) == {'egg', 'fish'}                                                     # expired stock is not on the shelf
    assert by['egg']['units'][0]['price'] >= math.ceil((6000 * 1.10 + 210 + 103) / .99)   # floor: cost + 10% + fee + gas
    assert by['fish']['units'][0]['clear'] and by['fish']['units'][0]['price'] == 3000    # under 6 h: clearance at half of cost
    assert g['warranty']({'hours': 100}) == 24 and g['warranty']({'hours': 5}) == 5
    r = run({'listed': 10000, 'cost': 5000, 'grade': 'B'}, kit)
    assert r['ok'] and r['floor'] <= r['price'] <= 10000
