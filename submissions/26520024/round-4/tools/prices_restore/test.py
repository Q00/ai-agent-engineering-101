def test(run, kit):
    g = run.__globals__
    saved = {}
    def fake_write(book, old_raw=None):
        saved['book'] = book
        saved['n'] = saved.get('n', 0) + 1
    g['write_book'] = fake_write
    g['load_existing'] = lambda: (b'', 'corrupt: empty')
    g['load_inventory'] = lambda k: ([
        {'id': 'u-1', 'sku': 'G08f8a849', 'grade': 'A'},
        {'id': 'u-2', 'sku': 'G045659e8', 'grade': 'C'},
        {'id': 'u-3', 'sku': 'GXXXX', 'grade': 'A'},
        {'id': 'u-4', 'sku': 'G0204e10d', 'grade': 'B'},
    ], None)
    r = run({}, kit)
    assert r['ok'] and r['written'] and r['rows'] == 11 and r['units'] == 2, r
    b = saved['book']
    u = b['by_sku']['G08f8a849']['u-1']
    assert u['ask'] == 18300 and u['floor'] == 183 + 510 and u['grade'] == 'A'
    assert b['by_sku']['G045659e8']['u-2']['haggle_min'] == 3600
    assert b['by_sku_grade']['G02f9f99c']['C'] == {'ask': 7800, 'haggle_min': 6900}
    assert saved['n'] == 1
    g['load_inventory'] = lambda k: (None, 'status 500')
    r = run({}, kit)
    assert not r['ok'] and not r['written'] and not r['inventory_ok'] and r['inventory_error'] == 'status 500', r
    assert saved['n'] == 1
    g['load_existing'] = lambda: (b'{}', None)
    g['load_inventory'] = lambda k: ([{'id': 'u-1', 'sku': 'G08f8a849', 'grade': 'A'}], None)
    r = run({}, kit)
    assert r == {'ok': True, 'written': False, 'reason': 'book valid'}, r
    assert saved['n'] == 1
    assert len(r.__repr__()) < 1800
