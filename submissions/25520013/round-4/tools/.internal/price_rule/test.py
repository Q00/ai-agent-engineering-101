import json


def test(run, kit):
    n = 1800000000; old = {'cert': {'cert': {'supplied_at': n - 13 * 3600}}}; ag = lambda h: {'cost': 1000, 'grade': 'C', 'cert': {'cert': {'supplied_at': n - h * 3600}}}; o7, o4 = ag(168), ag(84)
    s = {'units': [{'unit': 'a', 'sku': 'S', 'cost': 1000, 'grade': 'C'}, {'unit': 'd', 'sku': 'T', 'cost': 1000, 'grade': 'C'}, {'unit': 'b', 'sku': 'S', 'cost': 1000, 'grade': 'C', 'expires_at': n + 20 * 3600}, {'unit': 'c', 'sku': 'S', 'cost': 1000, 'grade': 'C', 'expires_at': n + 5 * 3600}, {'unit': 'e', 'sku': 'S', 'cost': 1000, 'grade': 'A'},
                   dict(old, unit='f', sku='T', cost=1000, grade='C'), {'unit': 'g', 'sku': 'U', 'cost': 1000, 'grade': 'C', 'expires_at': n + 40 * 3600}, dict(old, unit='h', sku='V', cost=1000, grade='C'), {'unit': 'i', 'sku': 'U', 'cost': 1000, 'grade': 'C'}, dict(old, unit='j', sku='U', cost=1000, grade='B'), {'unit': 'm', 'sku': 'X', 'cost': 1000, 'grade': 'C'}, {'unit': 'k', 'sku': 'W', 'cost': 1000, 'grade': 'B', 'cert': {'cert': {'supplied_at': n - 30 * 3600}}}, dict(o7, unit='p', sku='W', kind='goods'), dict(o7, unit='q', sku='S', kind='food', expires_at=n + 99 * 3600), dict(o4, unit='r', sku='W', kind='goods')]}
    c = [{'sku': k, 'list_price': 3000} for k in 'STUVX']; t = {'prices': {'S': {'C': {'p25': 1800, 'n': 4}}, 'T': {'C': {'p25': 1000, 'n': 2}}, 'U': {'B': {'p25': 2000, 'n': 3}}, 'V': {'A': {'p25': 1200, 'n': 2}}, 'X': {'C': {'p25': 3000, 'n': 3}, 'B': {'p25': 2000, 'n': 3}}}}
    x = run({'dry': True, 'fixture': {'stock': s, 'catalog': c, 'trend': t, 'now': n}}, kit)
    assert x['a']['price'] == 1800 and x['d']['price'] == 1230 and x['b']['rule'] == 'expiry24' and x['c']['rule'] == 'expiry8' and x['e']['rule'] == 'formula'
    assert (x['f']['price'], x['f']['rule']) == (1230, 'clearC') and (x['g']['price'], x['g']['rule']) == (1700, 'clearC') and (x['h']['price'], x['h']['rule']) == (1230, 'clearC')
    assert (x['i']['price'], x['i']['rule']) == (1800, 'formula') and (x['j']['price'], x['j']['rule']) == (2000, 'market25')
    assert (x['k']['price'], x['k']['rule']) == (1230, 'clearG')
    assert (x['m']['price'], x['m']['rule']) == (1900, 'capC')
    assert (x['k']['rule'], x['p']['price'], x['p']['rule'], x['r']['price'], x['r']['rule']) == ('clearG', 400, 'clearG2', 820, 'clearG2') and x['q']['rule'] == 'clearC', x
    assert x['b']['price'] == 1330 and x['c']['price'] == 700
    rice = 'G08f8a849'
    rice_quotes = {'A': {'n': 3, 'p25': 17174, 'median': 17706},
                   'B': {'n': 25, 'p25': 13135.5, 'median': 13202},
                   'C': {'n': 4, 'p25': 12958, 'median': 12958}}
    units = [{'unit': g, 'sku': rice, 'cost': 10000, 'grade': g, 'expires_at': n + 100 * 3600} for g in 'ABC']
    units += [dict(units[2], unit='clear', received_at=n - 13 * 3600),
              dict(units[0], unit='expiry', expires_at=n + 5 * 3600),
              dict(units[1], unit='floor', cost=15000)]
    fixture = dict(stock=units, catalog={rice: {'list_price': 20900, 'kind': 'food'}},
                   trend={'prices': {rice: rice_quotes}}, now=n)
    x = run(dict(dry=True, fixture=fixture), kit)
    assert [x[g]['price'] for g in 'ABC'] == [17530, 14520, 12960], x
    assert [x[g]['price'] for g in ('clear', 'expiry', 'floor')] == [12480, 7000, 15750], x

    thresholds = json.load(open('data/policy.json'))['thresholds']
    thresholds.update(goods_clear_long_days=7, goods_clear_long_min_fraction=.10)
    ages = {'boundary': 168, 'after': 169, 'older': 192, 'floor': 228, 'food': 228}
    aged = [
        dict(ag(h), unit=name, cost=10000, sku='W', received_at=n,
             kind='food' if name == 'food' else 'goods')
        for name, h in ages.items()
    ]
    fixture = dict(stock=aged, catalog={}, trend={}, now=n, thresholds=thresholds)
    x = run(dict(dry=True, fixture=fixture), kit)
    assert [x[k]['price'] for k in ages] == [4000, 3950, 2800, 1000, 10600], x
    assert all(x[k]['rule'] == 'clearG2' for k in ages if k != 'food'), x
    thresholds.update(goods_clear_long_days=8, goods_clear_long_min_fraction=.30)
    x = run(dict(dry=True, fixture=fixture), kit)
    assert [x[k]['price'] for k in ('after', 'older', 'floor')] == [4000, 4000, 3000], x


_original_test = test
def test(run, kit):
    return _original_test(run.native, kit)

_baseline_test = test
def test(run, kit):
    _baseline_test(run, kit)
    unit = {"unit": "u", "sku": "X", "grade": "A", "kind": "food", "cost": 1000,
            "expires_at": 300000, "received_at": 100000}
    request = {"sku": "X", "grade": "A", "credits": 5}
    fixture = {"now": 100000, "stock": {"units": [unit]}, "catalog": {}, "trend": {}}
    assert run.native({"dry": True, "requested": request, "fixture": fixture}, kit)["min"] == 1330
    unit["expires_at"] = 101000
    for credits in (5, 700, 1100, 1600):
        assert run.native({"dry": True, "requested": dict(request, credits=credits), "fixture": fixture}, kit)["min"] == credits


_price_test = test
def test(run, kit):
    _price_test(run, kit)
    sku = 'G08f8a849'
    known = {'sku': sku, 'price': 7000, 'cost': 1000, 'rule': 'existing'}
    units = [{'unit': name, 'sku': sku, 'kind': 'food', 'cost': 1000, 'grade': grade}
             for name, grade in (('priced', 'A'), ('unpriced', 'B'))]
    fixture = {'stock': {'units': units}, 'catalog': {}, 'trend': {},
               'prices': {'priced': known}}
    result = run.native({'dry': True, 'missing_only': True, 'fixture': fixture}, kit)
    assert result == {'file': 'data/prices.json', 'units': 0, 'remaining': 1}
    assert fixture['prices'] == {'priced': known}


_fallback_base = test
def test(run, kit):
    _fallback_base(run, kit)
    old = dict(unit="old", sku="X", grade="B", kind="food", cost=1000, received_at=90000)
    fresh = dict(old, unit="fresh", received_at=99990)
    cached = dict(unit="cached", sku="X", grade="B", kind="food", cost=1000, received_at=90000)
    fixture = {"stock": [old, fresh, cached], "now": 100000, "catalog": {}, "trend": {},
               "prices": {"cached": {"price": 2220, "rule": "model"}}}
    result = run.native({"dry": True, "missing_only": True, "fallback_after": 300, "fixture": fixture}, kit)
    assert result["units"] == 0 and result["remaining"] == 2
    assert fixture["prices"] == {"cached": {"price": 2220, "rule": "model"}}


_closing_price_base = test
def test(run, kit):
    _closing_price_base(run, kit)
    ns = run.__globals__
    noon, end = ns["CLEARANCE_AT"], ns["ROUND_END"]
    food = {"unit": "fresh", "sku": "F", "grade": "A", "kind": "food", "cost": 10001,
            "expires_at": end + 86400}
    goods = {**food, "unit": "old", "sku": "G", "kind": "goods", "cost": 10000,
             "expires_at": None, "received_at": noon - 10 * 86400}
    fresh_goods = {**goods, "unit": "new", "sku": "H", "received_at": noon - 3600}
    fixture = {"stock": [food, goods, fresh_goods], "catalog": {}, "trend": {}}

    def minimum(sku, at, credits=1):
        return run.native({"dry": True, "requested": {"sku": sku, "grade": "A", "credits": credits},
                           "fixture": dict(fixture, now=at)}, kit)["min"]

    assert [minimum("F", at) for at in (noon-1, noon, noon+1, end-1, end)] == [
        10610, 4010, 4010, 4010, 10610]
    assert minimum("G", noon) == 1000
    assert [minimum("H", at) for at in (noon-1, noon, noon+1)] == [10320] * 3
    assert minimum("F", noon, 5000) == 5000
    thresholds = json.load(open('data/policy.json'))['thresholds']
    for hours, shift, expected in ((48, -1, 10320), (48, 0, 10000), (48, 1, 10000),
                                     (168, -1, 4010), (168, 0, 4000), (168, 1, 4000),
                                     (169, 0, 3950), (228, 0, 1000)):
        fresh_goods["received_at"] = noon - hours * 3600 - shift
        for at in (noon-1, noon, noon+1):
            unit = dict(fresh_goods, received_at=fresh_goods["received_at"] + at - noon)
            assert ns["goods_unit_floor"](unit, thresholds, at) == expected, (hours, shift, expected)
        assert minimum("H", noon) == expected, (hours, shift, expected)
    return "food-only noon floor and 1-credit goods requests at the 48h and seven-day boundaries"


_refrigerator_floor_base = test
def test(run, kit):
    _refrigerator_floor_base(run, kit)
    ns = run.__globals__
    now = ns["CLEARANCE_AT"] - 86400
    unit = {"unit": ns["REFRIGERATOR_UNIT"], "sku": ns["REFRIGERATOR_SKU"], "grade": "C",
            "kind": "goods", "cost": 246220, "received_at": now - 15 * 86400}
    other = dict(unit, unit="another-refrigerator")
    request = {"sku": unit["sku"], "grade": "C", "credits": 1}
    fixture = {"now": now, "stock": [unit, other], "catalog": {}, "trend": {},
               "prices": {other["unit"]: {"price": 24630}}}
    exact = run.native({"dry": True, "requested": dict(request, unit=unit["unit"]), "fixture": fixture}, kit)
    assert exact == {"units": 1, "min": 212, "max": 212}
    both = run.native({"dry": True, "requested": request, "fixture": fixture}, kit)
    assert both == {"units": 2, "min": 212, "max": 24630}
    assert 211 - (211 * 100 // 10000) - 210 < 0
    assert 212 - (212 * 100 // 10000) - 210 == 0
    return "approved serial at 212 credits and other refrigerator at the existing floor"
