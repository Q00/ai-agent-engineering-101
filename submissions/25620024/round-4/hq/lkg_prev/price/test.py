import time


def test(run, kit):
    g = run.__globals__; now = int(time.time()); rr = {'A': .85, 'B': .73, 'C': .58}
    fresh = {'updated_at': now - 60, 'skus': {'s': {'A': {'min': 8000, 'median': 9000, 'n': 3}}}}
    assert g['dyn_ref'](fresh, 's', 'A', rr, now) == 9000.0                    # the median, not the minimum
    assert g['dyn_ref']({'updated_at': now - 7200, 'skus': fresh['skus']}, 's', 'A', rr, now) is None   # a stale sheet
    assert g['dyn_price'](10000, 3000, 8500, 8000.0) == (7760, False)          # 3% under the reference
    assert g['dyn_price'](10000, 8000, 8500, 8000.0) == (8000, True)           # never under the floor
    assert g['dyn_price'](7000, 3000, 5000, 8000.0) == (7000, False)           # never over list
    assert g['promo_price'](10000, 3000, 0) == 9000 and g['promo_price'](10000, 3000, 3) == 10000
    assert g['haggle_price'](10000, 3000, 50) == 9500 and g['haggle_price'](10000, 9800, 5) == 9800
    r = run({'listed': 10000, 'cost': 5000, 'grade': 'B'}, kit)
    assert r['ok'] and r['floor'] <= r['price'] <= 10000
