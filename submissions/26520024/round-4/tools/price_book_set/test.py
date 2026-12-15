import json, math

def test(run, kit):
    g = run.__globals__
    NOW = 1795682660.0
    ORIG = {k: g[k] for k in ('load_overrides', 'save_overrides', 'load_floor_files_ok', 'load_ask_floor', 'check_floor_files')}
    g['check_floor_files'] = lambda: {'errors': [], 'fatal': False, 'bad_skus': []}
    GATE = g['floor_gate']
    g['floor_gate'] = lambda: (True, 'test')
    LG = (g['load_last_good_floor'], g['save_last_good_floor'])
    g['load_last_good_floor'] = lambda: {}
    g['save_last_good_floor'] = lambda m: None
    globals()['_LOA'] = g['load_owner_asks']
    OA0 = {'G08f8a849': {'A': 18300, 'B': 17900, 'C': 12500}, 'G3c4127d8': {'A': 5900, 'B': 5400, 'C': 4600},
           'Gbf68674c': {'A': 7400, 'B': 7400, 'C': 5300}, 'G0e81481b': {'A': 10300, 'B': 9700, 'C': 7500}}
    OA = {s: {G: {'ask': a, 'haggle_min': None} for G, a in gs.items()} for s, gs in OA0.items()}
    g['load_owner_asks'] = lambda: OA
    inv = {'units': [
        {'sku': 'Gfood5h', 'unit': 'u-5h', 'grade': 'A', 'cost': 9000, 'list_price': 20000, 'expires_at': NOW + 5*3600, 'category': '라면', 'name': '라면'},
        {'sku': 'Gfood5h', 'unit': 'u-exp', 'grade': 'A', 'list_price': 20000, 'expires_at': NOW - 60, 'category': '라면'},
        {'sku': 'Gkim', 'unit': 'u-a', 'grade': 'A', 'cost': 1, 'list_price': 20000, 'expires_at': NOW + 100*3600, 'food': True, 'name': '김치'},
        {'sku': 'Gkim', 'unit': 'u-b', 'grade': 'B', 'cost': 1, 'list_price': 20000, 'expires_at': NOW + 30*3600, 'food': True, 'name': '김치', 'acquired_at': NOW - 30*3600},
        {'sku': 'Gkim', 'unit': 'u-c', 'grade': 'C', 'cost': 5000, 'list_price': 20000, 'expires_at': NOW + 100*3600, 'food': True},
        {'sku': 'Gtool', 'unit': 'u-g', 'grade': 'A', 'cost': 8000, 'list_price': 10000, 'category': '생활용품'},
        {'sku': 'Grice', 'unit': 'u-r', 'grade': 'B', 'cost': 1, 'list_price': 40000, 'expires_at': NOW + 200*3600, 'food': True}]}
    g['load_inventory'] = lambda k: inv
    g['load_now'] = lambda k: NOW
    g['load_catalog'] = lambda k: {}
    sold_led = [{'kind': 'settle', 'ts': NOW - 10, 'data': {'sku': s, 'amount': 0, 'grade': 'Z'}} for s in ('Gfood5h', 'Gkim', 'Grice')]
    g['load_ledger'] = lambda k: sold_led
    g['load_overrides'] = lambda: {}
    g['load_prices'] = lambda: {}
    r = run({'asks': {'Grice': {'B': 25000}}}, kit)
    assert r['ok'], r
    assert r['excluded_expired'] == 1
    p = json.load(open('prices.json', encoding='utf-8'))
    b = p['by_sku']
    assert b['Gfood5h']['u-5h']['ask'] == 6800 and 'u-exp' not in b['Gfood5h']
    assert b['Gfood5h']['u-5h']['haggle_min'] == round(6800 * 0.85)
    a = b['Gkim']['u-a']
    assert a['ask'] == 15400 and a['floor'] == 154 + 510 and a['haggle_min'] == a['ask']
    ub = b['Gkim']['u-b']
    assert ub['ask'] == round(12600 * 0.97) and ub['haggle_min'] == round(ub['ask'] * 0.85)
    assert ub['floor'] == math.floor(ub['ask'] * 0.01) + 510
    uc = b['Gkim']['u-c']
    assert uc['ask'] == 10400 and uc['haggle_min'] == round(10400 * 0.85)
    assert b['Gtool']['u-g']['ask'] == round(10000 * 0.51 * 0.75)
    assert b['Gtool']['u-g']['haggle_min'] == b['Gtool']['u-g']['ask']
    assert b['Grice']['u-r']['ask'] == 25000 and b['Grice']['u-r']['haggle_min'] == 25000
    for us in b.values():
        for v in us.values():
            assert v['floor'] == math.floor(v['ask'] * 0.01) + 510
            assert isinstance(v['floor'], int) and isinstance(v['ask'], int)
            assert v['ask'] >= v['haggle_min'] >= v['floor']
            for k in ('ask', 'floor', 'haggle_min', 'grade', 'hours_left', 'name'):
                assert k in v
    assert p['floors']['Gkim'] == max(v['floor'] for v in b['Gkim'].values())
    assert p['Gkim']['units'] == 3
    assert len(json.dumps(r, ensure_ascii=False)) < 1800
    assert p['version'] == 5
    test_ledger_and_noprice(run, kit, NOW)
    test_c_rungs(run, kit, NOW)
    test_markdowns(run, kit, NOW)
    test_ledger_down(run, kit, NOW)
    test_rice_min(run, kit, NOW)
    test_override(run, kit, NOW)
    test_override_guards(run, kit, NOW)
    test_cap_rules(run, kit, NOW)
    test_prev_keep(run, kit, NOW)
    test_override_rows_kept(run, kit, NOW)
    test_merge_overrides(run, kit, NOW)
    test_overrides_json_no_revive(run, kit, NOW)
    test_grade_rows_kept(run, kit, NOW)
    test_no_override_ladder(run, kit, NOW)
    test_missing_prices(run, kit, NOW)
    test_grade_row_guards(run, kit, NOW)
    test_book_floors(run, kit, NOW)
    test_single_override_source(run, kit, NOW, ORIG)
    test_override_below_floor(run, kit, NOW)
    test_files_ok_flags(run, kit, NOW)
    test_tolerant_files(run, kit, NOW, ORIG)
    test_gateway_floor_path(run, kit, ORIG)
    test_rice_floor_partial(run, kit, NOW)
    test_floor_gate(run, kit, NOW, GATE)
    test_v22_gate_cases(run, kit, NOW, GATE, ORIG)
    test_fallback_cases(run, kit, NOW, GATE, ORIG, LG)
    test_owner_file(run, kit, NOW, OA)
    test_v27(run, kit, NOW, OA)
    test_owner_file_only(run, kit, NOW, OA)
    test_v28_seed(run, kit, NOW, OA)
    test_v30_market(run, kit, NOW, OA)
    test_v30_rules(run, kit, NOW, OA)
    test_v31(run, kit, NOW, OA)
    test_v31_guards(run, kit, NOW, OA)

def test_ledger_and_noprice(run, kit, NOW):
    g = run.__globals__
    inv = {'units': [
        {'sku': 'Gled', 'unit': 'u-l', 'grade': 'B', 'list_price': 20000, 'food': True, 'expires_at': NOW + 100*3600},
        {'sku': 'Gnone', 'unit': 'u-n', 'grade': 'A', 'cost': 0, 'category': '생활용품'}]}
    led = [{'kind': 'settle', 'ts': NOW - 100, 'data': {'sku': 'Gled', 'amount': 9000, 'claim': 'B'}},
           {'kind': 'settle', 'ts': NOW - 200, 'data': {'sku': 'Gled', 'amount': 11000, 'cert': {'grade': 'B'}}},
           {'kind': 'settle', 'ts': NOW - 90000, 'data': {'sku': 'Gled', 'amount': 99999, 'grade': 'B'}}]
    g['load_inventory'] = lambda k: inv
    g['load_now'] = lambda k: NOW
    g['load_catalog'] = lambda k: {}
    g['load_ledger'] = lambda k: led
    r = run({}, kit)
    assert r['ok'], r
    assert r['marked']['slow'] == 0
    assert 'Gnone' in r['skus_no_price']
    p = json.load(open('prices.json', encoding='utf-8'))
    assert 'Gnone' not in p['by_sku']
    v = p['by_sku']['Gled']['u-l']
    assert v['ask'] == 12600 and v['source'] == 'rung', v
    assert v['floor'] < v['ask'] and v['floor'] == math.floor(v['ask'] * 0.01) + 510


def test_c_rungs(run, kit, NOW):
    g = run.__globals__
    def U(uid, grade, h, sku='Gc'):
        return {'sku': sku, 'unit': uid, 'grade': grade, 'list_price': 10000, 'food': True, 'expires_at': NOW + h*3600}
    inv = {'units': [U('c200', 'C', 200), U('c100', 'C', 100), U('c30', 'C', 30), U('c3', 'C', 3),
                     U('a200', 'A', 200, 'Gab'), U('a3', 'A', 3, 'Gab'), U('b200', 'B', 200, 'Gab'), U('b3', 'B', 3, 'Gab'),
                     U('m200', 'C', 200, 'Gm')]}
    led = [{'kind': 'settle', 'ts': NOW - 50, 'data': {'sku': s, 'amount': 5000 if s == 'Gm' else 0, 'grade': 'C' if s == 'Gm' else 'Z'}} for s in ('Gm', 'Gc', 'Gab')]
    g['load_inventory'] = lambda k: inv
    g['load_now'] = lambda k: NOW
    g['load_catalog'] = lambda k: {}
    g['load_ledger'] = lambda k: led
    r = run({}, kit)
    assert r['ok'], r
    assert r['excluded_expired'] == 0
    assert r['c_food_rungs'] == {'168+': 2, '48-168': 1, '6-48': 1, '<6': 1}
    b = json.load(open('prices.json', encoding='utf-8'))['by_sku']
    c = b['Gc']
    assert [c[u]['ask'] for u in ('c200', 'c100', 'c30', 'c3')] == [5200, 5200, 4500, 3400]
    assert c['c3']['hours_left'] == 3.0 and c['c3']['haggle_min'] == round(3400 * 0.85)
    ab = b['Gab']
    assert ab['a200']['ask'] == 7700 and ab['a3']['ask'] == 3400
    assert ab['b200']['ask'] == 6300 and ab['b3']['ask'] == 3400
    assert ab['a200']['haggle_min'] == 7700 and ab['a3']['haggle_min'] == round(3400 * 0.85)
    assert b['Gm']['m200']['ask'] == 6200 and b['Gm']['m200']['source'] == 'rung'
    assert len(json.dumps(r, ensure_ascii=False)) < 1500


def test_markdowns(run, kit, NOW):
    g = run.__globals__
    inv = {'units': [
        {'sku': 'Gslow', 'unit': 's1', 'grade': 'C', 'list_price': 10000, 'food': True, 'expires_at': NOW + 200*3600, 'acquired_at': NOW - 96*3600},
        {'sku': 'Gslow', 'unit': 's2', 'grade': 'C', 'list_price': 10000, 'food': True, 'expires_at': NOW + 200*3600, 'acquired_at': NOW - 30*24*3600},
        {'sku': 'Ggood', 'unit': 'g1', 'grade': 'A', 'list_price': 10000, 'category': '생활용품', 'acquired_at': NOW - 96*3600},
        {'sku': 'Ggood', 'unit': 'g2', 'grade': 'A', 'list_price': 10000, 'category': '생활용품', 'acquired_at': NOW - 30*24*3600},
        {'sku': 'Gask', 'unit': 'k1', 'grade': 'C', 'list_price': 10000, 'food': True, 'expires_at': NOW + 200*3600, 'acquired_at': NOW - 96*3600}]}
    g['load_inventory'] = lambda k: inv
    g['load_now'] = lambda k: NOW
    g['load_catalog'] = lambda k: {}
    g['load_ledger'] = lambda k: [{'kind': 'settle', 'ts': NOW - 60, 'data': {'sku': 'Gother', 'amount': 5000, 'grade': 'A'}}]
    r = run({'asks': {'Gask': 7000}}, kit)
    assert r['ok'], r
    assert r['ledger_unavailable'] is False
    b = json.load(open('prices.json', encoding='utf-8'))['by_sku']
    s1 = b['Gslow']['s1']
    assert s1['ask'] == round(5200 * 0.85 * 0.95 * 0.95), s1
    assert s1['source'].endswith('+slow')
    assert b['Gslow']['s2']['ask'] == 3000
    g1 = b['Ggood']['g1']
    assert g1['ask'] == round(3825 * 0.25) and g1['source'].endswith('+goods_clear'), g1
    g2 = b['Ggood']['g2']['ask']
    assert g2 >= math.floor(g2 * 0.01) + 510 + 300
    assert b['Gask']['k1']['ask'] == 7000 and b['Gask']['k1']['source'] == 'asks'
    assert r['marked'] == {'slow': 2, 'goods_clear': 2}, r['marked']
    for us in b.values():
        for v in us.values():
            assert isinstance(v['ask'], int) and v['ask'] >= v['floor']


def test_ledger_down(run, kit, NOW):
    g = run.__globals__
    inv = {'units': [
        {'sku': 'Gslow', 'unit': 's1', 'grade': 'C', 'list_price': 10000, 'food': True, 'expires_at': NOW + 200*3600, 'acquired_at': NOW - 96*3600},
        {'sku': 'Ggood', 'unit': 'g1', 'grade': 'A', 'list_price': 10000, 'category': '생활용품', 'acquired_at': NOW - 96*3600}]}
    g['load_inventory'] = lambda k: inv
    g['load_now'] = lambda k: NOW
    g['load_catalog'] = lambda k: {}
    for led in (None, []):
        g['load_ledger'] = lambda k, led=led: led
        r = run({}, kit)
        assert r['ok'], r
        assert r['ledger_unavailable'] is True
        assert r['marked'] == {'slow': 0, 'goods_clear': 0}, r['marked']
        b = json.load(open('prices.json', encoding='utf-8'))['by_sku']
        s1, g1 = b['Gslow']['s1'], b['Ggood']['g1']
        assert '+slow' not in s1['source'] and '+goods_clear' not in g1['source']
        assert s1['ask'] == round(5200 * 0.97), s1
        assert g1['ask'] == round(3825 * 0.97), g1


def test_rice_min(run, kit, NOW):
    g = run.__globals__
    inv = {'units': [
        {'sku': 'G08f8a849', 'unit': 'r1', 'grade': 'B', 'list_price': 20900, 'food': True, 'name': '새청무쌀', 'expires_at': NOW + 300*3600},
        {'sku': 'GA', 'unit': 'a1', 'grade': 'A', 'list_price': 22000, 'food': True, 'expires_at': NOW + 300*3600},
        {'sku': 'GC', 'unit': 'c1', 'grade': 'A', 'list_price': 10000, 'food': True, 'expires_at': NOW + 300*3600}]}
    def S(s, gr, a):
        return {'kind': 'settle', 'ts': NOW - 60, 'data': {'sku': s, 'amount': a, 'grade': gr}}
    led = [S('G08f8a849', 'B', 15800), S('G08f8a849', 'B', 15900), S('G08f8a849', 'B', 16000),
           S('GA', 'A', 16730), S('GA', 'A', 16730), S('GA', 'A', 16730),
           S('GC', 'A', 5000), S('GC', 'A', 5000), S('GC', 'A', 5000)]
    g['load_inventory'] = lambda k: inv
    g['load_now'] = lambda k: NOW
    g['load_catalog'] = lambda k: {}
    g['load_overrides'] = lambda: {}
    g['load_ledger'] = lambda k: led
    r = run({}, kit)
    assert r['ok'], r
    b = json.load(open('prices.json', encoding='utf-8'))['by_sku']
    v = b['G08f8a849']['r1']
    assert v['ask'] == 17900 and v['source'] in ('ask_floor', 'owner_ask'), v
    assert v['haggle_min'] == 17900 and v['floor'] == math.floor(17900 * 0.01) + 510, v
    assert ['G08f8a849', 'B', round(20900 * 0.63), 17900] in r['kept_by_floor'] or v['source'] == 'owner_ask', r
    assert b['GA']['a1']['ask'] == 16730
    assert b['GC']['c1']['ask'] == 5000
    cb = r['capped_by_market']
    assert {'sku': 'GC', 'grade': 'A', 'base': 7700, 'paid': 5000, 'ask': 5000} in cb, cb
    assert all(x['sku'] != 'G08f8a849' for x in cb)
    assert r['ledger_unavailable'] is False
    for us in b.values():
        for x in us.values():
            assert isinstance(x['ask'], int) and x['ask'] >= x['floor'] == math.floor(x['ask'] * 0.01) + 510


def test_override(run, kit, NOW):
    g = run.__globals__
    inv = {'units': [
        {'sku': 'Gov', 'unit': 'o1', 'grade': 'A', 'list_price': 20900, 'food': True, 'expires_at': NOW + 200*3600},
        {'sku': 'Gov', 'unit': 'o2', 'grade': 'B', 'list_price': 20900, 'food': True, 'expires_at': NOW + 200*3600},
        {'sku': 'Gov', 'unit': 'o3', 'grade': 'C', 'list_price': 20900, 'food': True, 'expires_at': NOW + 200*3600}]}
    raw = {'o1': 15900, 'o2': {'ask': 300}, 'gone': 9999, 'Gov:C': 9000}
    saved = []
    g['load_inventory'] = lambda k: inv
    g['load_now'] = lambda k: NOW
    g['load_catalog'] = lambda k: {}
    g['load_ledger'] = lambda k: []
    g['load_overrides'] = lambda: dict(raw)
    g['save_overrides'] = lambda d: saved.append(d)
    for _ in range(2):
        r = run({}, kit)
        assert r['ok'], r
        assert r['overrides_kept'] >= 1 and r['overrides_kept'] == 2, r
        assert r['overrides_ignored'] == 1 and r['ledger_unavailable'] is True
        b = json.load(open('prices.json', encoding='utf-8'))['by_sku']['Gov']
        assert b['o1']['ask'] == 15900 and b['o1']['source'] == 'override'
        assert b['o1']['floor'] == math.floor(15900 * 0.01) + 510
        assert b['o2']['ask'] == round(20900 * 0.63) and b['o2']['source'] != 'override'
        assert b['o3']['ask'] == 9000
        for x in b.values():
            assert x['ask'] >= x['haggle_min'] >= x['floor']
    assert saved and 'gone' not in saved[-1] and 'o1' in saved[-1] and 'Gov:C' in saved[-1]


def test_override_guards(run, kit, NOW):
    g = run.__globals__
    def U(uid, grade, h, lp=20900):
        return {'sku': 'Gog', 'unit': uid, 'grade': grade, 'list_price': lp, 'food': True, 'expires_at': NOW + h*3600}
    inv = {'units': [U('gc', 'C', 200), U('old', 'B', 200), U('f3', 'A', 3, 20000), U('cap', 'A', 300), U('n1', 'B', 200)]}
    raw = {'gc': {'ask': 9000, 'grade': 'A', 'set_at': NOW - 60},
           'old': {'ask': 15000, 'grade': 'B', 'set_at': NOW - 7*3600},
           'f3': {'ask': 15000, 'grade': 'A', 'set_at': NOW - 60},
           'cap': {'ask': 19000, 'grade': 'A', 'set_at': NOW - 60},
           'n1': 15900}
    saved = []
    g['load_inventory'] = lambda k: inv
    g['load_now'] = lambda k: NOW
    g['load_catalog'] = lambda k: {}
    g['load_ledger'] = lambda k: []
    g['load_overrides'] = lambda: dict(raw)
    g['save_overrides'] = lambda d: saved.append(d)
    r = run({}, kit)
    assert r['ok'], r
    assert r['overrides_stale'] == 2 and r['overrides_kept'] == 3, r
    b = json.load(open('prices.json', encoding='utf-8'))['by_sku']['Gog']
    assert b['gc']['ask'] == round(20900 * 0.52) and b['gc']['source'] != 'override'
    assert b['old']['ask'] == round(20900 * 0.63) and b['old']['source'] != 'override'
    assert b['f3']['ask'] == 6800 and b['f3']['source'] == 'override'
    assert b['cap']['ask'] == int(20900 * 0.80) == 16720
    assert b['n1']['ask'] == 15900
    s = saved[-1]
    assert 'gc' not in s and 'old' not in s
    assert s['n1'] == {'ask': 15900, 'grade': 'B', 'set_at': NOW}
    for x in b.values():
        assert x['ask'] >= x['haggle_min'] >= x['floor'] == math.floor(x['ask'] * 0.01) + 510


def test_cap_rules(run, kit, NOW):
    g = run.__globals__
    F = lambda sku, uid, gr, lp: {'sku': sku, 'unit': uid, 'grade': gr, 'list_price': lp, 'food': True, 'expires_at': NOW + 300*3600}
    inv = {'units': [F('Grc', 'rc', 'C', 22500), F('Gone', 'o1', 'C', 20000), F('Gkp', 'keep', 'A', 20000), F('Gkp', 'old', 'A', 20000),
        {'sku': 'Ggd', 'unit': 'g72', 'grade': 'A', 'list_price': 10000, 'category': '생활용품', 'acquired_at': NOW - 72*3600},
        {'sku': 'Ggd', 'unit': 'g30', 'grade': 'A', 'list_price': 10000, 'category': '생활용품', 'acquired_at': NOW - 30*24*3600}]}
    def S(s, a, gr='C'):
        return {'kind': 'settle', 'ts': NOW - 120, 'data': {'item': s, 'amount': a, 'grade': gr}}
    led = [S('Grc', a) for a in [13700]*10 + [13745]*10 + [13790]*10 + [7000, 7000]] + [S('Gone', 10000)]
    prev = {'now': NOW - 3600, 'by_sku': {'Gkp': {
        'keep': {'ask': 15000, 'floor': 660, 'haggle_min': 15000, 'grade': 'A', 'override': True, 'set_at': NOW - 3600, 'source': 'override'},
        'old': {'ask': 9999, 'floor': 609, 'haggle_min': 9999, 'grade': 'A', 'override': True, 'set_at': NOW - 3*3600, 'source': 'override'}}}}
    g['load_inventory'] = lambda k: inv
    g['load_now'] = lambda k: NOW
    g['load_catalog'] = lambda k: {}
    g['load_overrides'] = lambda: {'keep': {'ask': 15000, 'grade': 'A', 'set_at': NOW - 3600}}
    g['save_overrides'] = lambda d: None
    g['load_ledger'] = lambda k: led
    g['load_prices'] = lambda: prev
    r = run({}, kit)
    g['load_prices'] = lambda: {}
    g['load_overrides'] = lambda: {}
    assert r['ok'], r
    assert r['overrides_preserved'] == 1, r
    b = json.load(open('prices.json', encoding='utf-8'))['by_sku']
    rc = b['Grc']['rc']['ask']
    assert 13000 <= rc <= 13790, rc
    assert b['Gone']['o1']['ask'] == 12400, b['Gone']
    assert b['Gkp']['keep']['ask'] == 15000 and b['Gkp']['keep']['override'] is True
    assert b['Gkp']['old']['ask'] != 9999 and b['Gkp']['old']['source'] != 'override'
    assert b['Ggd']['g72']['ask'] == round(3825 * 0.5)
    g30 = b['Ggd']['g30']
    assert g30['ask'] == g30['floor'] + 300 == 818, g30
    for us in b.values():
        for x in us.values():
            assert isinstance(x['ask'], int) and x['ask'] >= x['floor']
    assert len(json.dumps(r, ensure_ascii=False)) < 1800


def test_prev_keep(run, kit, NOW):
    g = run.__globals__
    F = lambda uid, gr, h: {'sku': 'Gpk', 'unit': uid, 'grade': gr, 'list_price': 20000, 'food': True, 'expires_at': NOW + h*3600}
    inv = {'units': [F('k6', 'A', 3), F('kr', 'A', 200), F('ks', 'B', 100)]}
    def P(a, gr, hl):
        return {'ask': a, 'floor': 999, 'haggle_min': a, 'grade': gr, 'override': True, 'set_at': NOW - 600, 'hours_left': hl, 'source': 'override'}
    prev = {'now': NOW - 600, 'by_sku': {'Gpk': {'k6': P(15000, 'A', 50), 'kr': P(9999, 'A', 200), 'ks': P(12000, 'B', 300)}}}
    g['load_inventory'] = lambda k: inv
    g['load_now'] = lambda k: NOW
    g['load_catalog'] = lambda k: {}
    g['load_ledger'] = lambda k: []
    g['load_prices'] = lambda: prev
    g['save_overrides'] = lambda d: None
    g['load_overrides'] = lambda: {'k6': {'ask': 15000, 'grade': 'A', 'set_at': NOW - 600}, 'ks': {'ask': 12000, 'grade': 'B', 'set_at': NOW - 600}}
    r = run({}, kit)
    g['load_prices'] = lambda: {}
    g['load_overrides'] = lambda: {}
    assert r['ok'], r
    assert r['overrides_preserved'] == 3, r
    b = json.load(open('prices.json', encoding='utf-8'))['by_sku']['Gpk']
    k6 = b['k6']
    assert k6['ask'] == 6800 and k6['hours_left'] == 3.0, k6
    assert k6['floor'] == math.floor(6800 * 0.01) + 510 and k6['haggle_min'] == round(6800 * 0.85)
    kr = b['kr']
    assert kr['ask'] == 9999 and kr['source'] == 'override', kr
    ks = b['ks']
    assert ks['ask'] == 12000 and ks['hours_left'] == 100.0 and ks['override'] is True, ks
    assert ks['floor'] == 630 and ks['haggle_min'] == 12000
    for x in b.values():
        assert x['ask'] >= x['haggle_min'] >= x['floor'] == math.floor(x['ask'] * 0.01) + 510


def test_override_rows_kept(run, kit, NOW):
    g = run.__globals__
    F = lambda sku, uid, lp, name: {'sku': sku, 'unit': uid, 'grade': 'C', 'list_price': lp, 'food': True, 'name': name, 'expires_at': NOW + 200*3600}
    def P(a):
        return {'ask': a, 'floor': math.floor(a * 0.01) + 510, 'haggle_min': round(a * 0.85), 'grade': 'C', 'source': 'override', 'set_at': NOW - 600}
    prev = {'now': NOW - 600, 'by_sku': {'Grice': {'r1': P(9900)}, 'Gkal': {'k1': P(4400)}}}
    g['load_now'] = lambda k: NOW
    g['load_catalog'] = lambda k: {}
    g['load_ledger'] = lambda k: []
    g['load_overrides'] = lambda: {}
    g['save_overrides'] = lambda d: None
    g['load_prices'] = lambda: prev
    inv = {'units': [F('Grice', 'r1', 20900, '새청무쌀'), F('Gkal', 'k1', 8000, '칼국수')]}
    g['load_inventory'] = lambda k: inv
    r = run({}, kit)
    assert r['ok'], r
    assert r['overrides_kept'] == 2, r
    b = json.load(open('prices.json', encoding='utf-8'))['by_sku']
    for sku, uid, a in (('Grice', 'r1', 9900), ('Gkal', 'k1', 4400)):
        x = b[sku][uid]
        for k in ('ask', 'floor', 'haggle_min'):
            assert x[k] == prev['by_sku'][sku][uid][k], (k, x)
    inv2 = {'units': inv['units'] + [F('Grice', 'r2', 20900, '새청무쌀')]}
    g['load_inventory'] = lambda k: inv2
    r = run({}, kit)
    g['load_prices'] = lambda: {}
    assert r['ok'], r
    b = json.load(open('prices.json', encoding='utf-8'))['by_sku']
    assert b['Grice']['r2']['ask'] == 9900, b['Grice']
    assert b['Grice']['r1']['ask'] == 9900 and b['Gkal']['k1']['ask'] == 4400
    for us in b.values():
        for x in us.values():
            assert x['ask'] >= x['haggle_min'] >= x['floor'] == math.floor(x['ask'] * 0.01) + 510


def test_merge_overrides(run, kit, NOW):
    m = run.__globals__['merge_overrides']
    T = NOW - 60
    out = m({'u1': 5000}, [{'sku': 'Grice', 'grade': 'c', 'ask': 9900, 'set_at': T}, {'unit': 'u1', 'ask': 1, 'set_at': T}, {'sku': 'Gkal', 'grade': 'C', 'ask': 4400, 'set_at': T}, {'sku': 'Gx'}, {'sku': 'Gns', 'grade': 'A', 'ask': 5000}])
    assert out['u1'] == 5000
    assert out['Grice:C'] == {'ask': 9900, 'set_at': T} and out['Gkal:C'] == {'ask': 4400, 'set_at': T}
    assert 'Gns:A' not in out and len(out) == 3
    assert m({}, None) == {} and m({'a': 1}, {'b': 2}) == {'a': 1}
    assert m({}, {'b': {'ask': 2, 'set_at': T}}) == {'b': {'ask': 2, 'set_at': T}}
    assert m({}, {'overrides': [{'sku': 'S', 'grade': 'A', 'ask': 700, 'set_at': T}]}) == {'S:A': {'ask': 700, 'set_at': T}}
    assert m({}, {'overrides': [{'sku': 'S', 'grade': 'A', 'ask': 700}]}) == {}
    assert m({'S:A': {'ask': 700, 'set_at': T - 99}}, [{'sku': 'S', 'grade': 'A', 'ask': 800, 'set_at': T}])['S:A']['set_at'] == T - 99


def test_overrides_json_no_revive(run, kit, NOW):
    g = run.__globals__
    m = g['merge_overrides']
    F = lambda sku, uid: {'sku': sku, 'unit': uid, 'grade': 'B', 'list_price': 20000, 'food': True, 'expires_at': NOW + 200*3600}
    inv = {'units': [F('Gst', 'n1'), F('Gst2', 'o1'), F('Gfr', 'f1')]}
    ovjson = [{'sku': 'Gst', 'grade': 'B', 'ask': 15000},
              {'sku': 'Gst2', 'grade': 'B', 'ask': 15000, 'set_at': NOW - 7*3600},
              {'sku': 'Gfr', 'grade': 'B', 'ask': 15000, 'set_at': NOW - 60}]
    state = {}
    def save(d):
        state.clear()
        state.update(d)
    g['load_inventory'] = lambda k: inv
    g['load_now'] = lambda k: NOW
    g['load_catalog'] = lambda k: {}
    g['load_ledger'] = lambda k: []
    g['load_prices'] = lambda: {}
    g['save_overrides'] = save
    g['load_overrides'] = lambda: m(dict(state), ovjson)
    for _ in range(2):
        r = run({}, kit)
        assert r['ok'], r
        assert r['overrides_kept'] == 1, r
        b = json.load(open('prices.json', encoding='utf-8'))['by_sku']
        assert b['Gst']['n1']['ask'] == round(20000 * 0.63) and b['Gst']['n1']['source'] != 'override'
        assert b['Gst2']['o1']['ask'] == round(20000 * 0.63) and b['Gst2']['o1']['source'] != 'override'
        assert b['Gfr']['f1']['ask'] == 15000 and b['Gfr']['f1']['source'] == 'override'
        assert b['Gfr']['f1']['floor'] == math.floor(15000 * 0.01) + 510
        assert 'Gst:B' not in state and 'Gst2:B' not in state
        assert state['Gfr:B']['set_at'] == NOW - 60
    g['load_overrides'] = lambda: {}
    g['save_overrides'] = lambda d: None


def test_grade_rows_kept(run, kit, NOW):
    g = run.__globals__
    inv = {'units': [
        {'sku': 'Grice', 'unit': 'r1', 'grade': 'B', 'list_price': 23000, 'food': True, 'expires_at': NOW + 300*3600},
        {'sku': 'Grice', 'unit': 'r2', 'grade': 'B', 'list_price': 23000, 'food': True, 'expires_at': NOW + 300*3600},
        {'sku': 'Gbin', 'unit': 'b1', 'grade': 'C', 'list_price': 4000, 'category': '생활용품'}]}
    def S(s, gr, a):
        return {'kind': 'settle', 'ts': NOW - 60, 'data': {'sku': s, 'amount': a, 'grade': gr}}
    led = [S('Grice', 'B', 11510)] * 3 + [S('Gbin', 'C', 818)] * 3
    rb = {'ask': 17900, 'haggle_min': 17900, 'grade': 'B', 'source': 'override', 'set_at': NOW - 600}
    rc = {'ask': 2900, 'haggle_min': 2465, 'grade': 'C', 'source': 'override', 'set_at': NOW - 600}
    prev = {'now': NOW - 600, 'by_sku': {'Grice': {'B': dict(rb), 'r1': {'ask': 11510, 'grade': 'B'}}, 'Gbin': {'C': dict(rc)}}}
    g['load_inventory'] = lambda k: inv
    g['load_now'] = lambda k: NOW
    g['load_catalog'] = lambda k: {}
    g['load_ledger'] = lambda k: led
    g['load_overrides'] = lambda: {}
    g['save_overrides'] = lambda d: None
    g['load_prices'] = lambda: prev
    g['load_ask_floor'] = lambda: {'Grice': {'B': 15000}}
    r = run({}, kit)
    g['load_prices'] = lambda: {}
    g['load_ask_floor'] = lambda: {}
    assert r['ok'], r
    assert 'Grice:B=17900' in r['kept_override'] and 'Gbin:C=2900' in r['kept_override'], r
    assert all(c['sku'] not in ('Grice', 'Gbin') for c in r['capped_by_market'])
    b = json.load(open('prices.json', encoding='utf-8'))['by_sku']
    assert b['Grice']['B'] == rb and b['Gbin']['C'] == rc
    for uid in ('r1', 'r2'):
        assert b['Grice'][uid]['ask'] == 17900 and b['Grice'][uid]['haggle_min'] == 17900
    assert b['Gbin']['b1']['ask'] == 2900 and b['Gbin']['b1']['haggle_min'] == 2465
    assert isinstance(r['written'], int) and isinstance(r['floored'], list)


def test_no_override_ladder(run, kit, NOW):
    g = run.__globals__
    inv = {'units': [
        {'sku': 'Gnew', 'unit': 'n1', 'grade': 'A', 'list_price': 20000, 'food': True, 'expires_at': NOW + 300*3600},
        {'sku': 'Gaf', 'unit': 'f1', 'grade': 'A', 'list_price': 20000, 'food': True, 'expires_at': NOW + 300*3600}]}
    g['load_inventory'] = lambda k: inv
    g['load_now'] = lambda k: NOW
    g['load_catalog'] = lambda k: {}
    g['load_ledger'] = lambda k: []
    g['load_overrides'] = lambda: {}
    g['load_prices'] = lambda: {}
    g['load_ask_floor'] = lambda: {'Gaf': {'A': 16000}}
    r = run({}, kit)
    g['load_ask_floor'] = lambda: {}
    assert r['ok'], r
    b = json.load(open('prices.json', encoding='utf-8'))['by_sku']
    v = b['Gnew']['n1']
    assert v['ask'] == 15400 and v['ask'] >= math.floor(v['ask'] * 0.01) + 510
    assert b['Gaf']['f1']['ask'] == 16000 and 'Gaf:A=16000' in r['floored'], r


def test_missing_prices(run, kit, NOW):
    g = run.__globals__
    with open('prices.json', 'w', encoding='utf-8') as f:
        f.write('MARK')
    g['load_prices'] = lambda: None
    r = run({}, kit)
    g['load_prices'] = lambda: {}
    assert r['ok'] is False and 'error' in r, r
    assert open('prices.json', encoding='utf-8').read() == 'MARK'


def test_grade_row_guards(run, kit, NOW):
    g = run.__globals__
    F = lambda sku, uid, gr, lp, h: {'sku': sku, 'unit': uid, 'grade': gr, 'list_price': lp, 'food': True, 'expires_at': NOW + h*3600}
    inv = {'units': [F('Gs', 's1', 'B', 20000, 300), F('G6', 'x6', 'A', 20000, 3), F('Gcap', 'y', 'A', 20000, 300),
                     F('Gw', 'w', 'C', 20000, 300),
                     {'sku': 'Gh', 'unit': 'h1', 'grade': 'C', 'list_price': 3000, 'category': '생활용품'}]}
    T = NOW - 600
    prev = {'now': T, 'by_sku': {
        'Gs': {'B': {'ask': 15000, 'grade': 'B', 'set_at': NOW - 7*3600}},
        'Gh': {'C': {'ask': 1000, 'haggle_min': 100, 'grade': 'C', 'set_at': T}},
        'G6': {'A': {'ask': 15000, 'grade': 'A', 'set_at': T}},
        'Gcap': {'A': {'ask': 19000, 'grade': 'A', 'set_at': T}},
        'Gw': {'C': {'ask': 5000, 'grade': 'C'}}}}
    g['load_inventory'] = lambda k: inv
    g['load_now'] = lambda k: NOW
    g['load_catalog'] = lambda k: {}
    g['load_ledger'] = lambda k: []
    g['load_overrides'] = lambda: {}
    g['save_overrides'] = lambda d: None
    g['load_ask_floor'] = lambda: {}
    g['load_prices'] = lambda: prev
    r = run({}, kit)
    g['load_prices'] = lambda: {}
    assert r['ok'], r
    assert 'Gs:B' in r['grade_rows_expired'], r
    b = json.load(open('prices.json', encoding='utf-8'))['by_sku']
    assert b['Gs']['B']['source'] == 'book' and b['Gs']['B']['ask'] == 12600 and b['Gs']['s1']['ask'] == 12600 and b['Gs']['s1']['source'] != 'override'
    h1 = b['Gh']['h1']
    assert h1['ask'] == 1000 and h1['haggle_min'] == h1['floor'] == 520, h1
    x6 = b['G6']['x6']
    assert x6['ask'] == 6800 and x6['haggle_min'] == round(6800 * 0.85), x6
    y = b['Gcap']['y']
    assert y['ask'] == 16000 and y['haggle_min'] == 16000, y
    w = b['Gw']['w']
    assert w['ask'] == 5000 and w['haggle_min'] == round(5000 * 0.85), w
    for us in b.values():
        for k, x in us.items():
            if k in ('A', 'B', 'C'):
                continue
            assert x['ask'] >= x['haggle_min'] >= x['floor'] == math.floor(x['ask'] * 0.01) + 510


def test_book_floors(run, kit, NOW):
    g = run.__globals__
    F = lambda sku, uid, gr, lp: {'sku': sku, 'unit': uid, 'grade': gr, 'list_price': lp, 'food': True, 'name': sku, 'expires_at': NOW + 300*3600}
    def S(s, gr, a):
        return {'kind': 'settle', 'ts': NOW - 60, 'data': {'sku': s, 'amount': a, 'grade': gr}}
    inv = {'units': [F('G08f8a849', 'rc', 'C', 20900), F('Gkim', 'kc', 'C', 12000), F('Gkal', 'k1', 'B', 8000)]}
    led = [S('G08f8a849', 'C', 10740)] * 3 + [S('Gkim', 'C', 5255)] * 3 + [S('Gkal', 'B', 4445)] * 3
    g['load_inventory'] = lambda k: inv
    g['load_now'] = lambda k: NOW
    g['load_catalog'] = lambda k: {}
    g['load_ledger'] = lambda k: led
    g['save_overrides'] = lambda d: None
    # (1)+(2) floor files present
    g['load_floor_files_ok'] = lambda: True
    g['load_ask_floor'] = lambda: {'G08f8a849': {'A': 18300, 'B': 17900, 'C': 12500}}
    g['load_overrides'] = lambda: {'Gkim:C': {'ask': 6500, 'set_at': NOW - 60}}
    g['load_prices'] = lambda: {}
    r = run({}, kit)
    assert r['ok'], r
    b = json.load(open('prices.json', encoding='utf-8'))['by_sku']
    assert b['G08f8a849']['rc']['ask'] == 12500, b['G08f8a849']
    assert b['Gkim']['kc']['ask'] == 6500 and b['Gkim']['C']['ask'] == 6500
    assert isinstance(r['kept_by_floor'], list) and isinstance(r['written'], int)
    # (4) every held SKU has A, B, C rows
    for sku in ('G08f8a849', 'Gkim', 'Gkal'):
        for G in ('A', 'B', 'C'):
            x = b[sku][G]
            assert isinstance(x['ask'], int) and x['ask'] >= x['haggle_min'] >= x['floor'] == math.floor(x['ask'] * 0.01) + 510, (sku, G, x)
    # (3) no floor files: old ask is never lowered
    g['load_floor_files_ok'] = lambda: False
    g['load_ask_floor'] = lambda: {}
    g['load_overrides'] = lambda: {}
    g['load_prices'] = lambda: {'now': NOW - 600, 'by_sku': {'Gkal': {'k1': {'ask': 5475, 'grade': 'B'}}}}
    r = run({}, kit)
    assert r['ok'], r
    b = json.load(open('prices.json', encoding='utf-8'))['by_sku']
    assert b['Gkal']['k1']['ask'] == 5475, b['Gkal']
    assert ['Gkal', 'B', 4445, 5475] in r['kept_by_floor'] or b['Gkal']['k1']['source'] == 'ask_floor'
    assert len(json.dumps(r, ensure_ascii=False)) < 1800
    g['load_prices'] = lambda: {}
    g['load_floor_files_ok'] = lambda: False


def test_single_override_source(run, kit, NOW, ORIG):
    import os
    g = run.__globals__
    g['load_overrides'] = ORIG['load_overrides']
    g['save_overrides'] = ORIG['save_overrides']
    with open('overrides.json', 'w', encoding='utf-8') as f:
        json.dump({'G08f8a849:C': {'ask': 12958, 'set_at': NOW - 60}, 'Gkal:C': {'ask': 5151, 'set_at': NOW - 60}}, f)
    with open('prices_override.json', 'w', encoding='utf-8') as f:
        json.dump({'G08f8a849:C': {'ask': 12500, 'set_at': NOW - 60}, 'Gkal:C': {'ask': 5146, 'set_at': NOW - 60}}, f)
    F = lambda sku, uid, lp: {'sku': sku, 'unit': uid, 'grade': 'C', 'list_price': lp, 'food': True, 'name': sku, 'expires_at': NOW + 300*3600}
    inv = {'units': [F('G08f8a849', 'r1', 20900), F('G08f8a849', 'r2', 20900), F('Gkal', 'k1', 8000)]}
    O = lambda a: {'ask': a, 'grade': 'C', 'override': True, 'source': 'override', 'set_at': NOW - 600}
    prev = {'now': NOW - 600, 'by_sku': {'G08f8a849': {'C': O(12958), 'r1': O(12958)}, 'Gkal': {'C': O(5151), 'k1': O(5151)}}}
    g['load_inventory'] = lambda k: inv
    g['load_now'] = lambda k: NOW
    g['load_catalog'] = lambda k: {}
    g['load_ledger'] = lambda k: []
    g['load_ask_floor'] = lambda: {}
    g['load_floor_files_ok'] = lambda: True
    g['load_prices'] = lambda: prev
    r = run({}, kit)
    g['load_prices'] = lambda: {}
    g['load_overrides'] = lambda: {}
    g['save_overrides'] = lambda d: None
    g['load_floor_files_ok'] = lambda: False
    assert r['ok'], r
    assert not os.path.exists('overrides.json')
    assert 'overrides.json' in r['legacy_removed'] and r['floor_files_ok'] is True, r
    assert all('12958' not in s and '5151' not in s for s in r['kept_override']), r
    b = json.load(open('prices.json', encoding='utf-8'))['by_sku']
    for uid in ('r1', 'r2', 'C'):
        assert b['G08f8a849'][uid]['ask'] == 12500, (uid, b['G08f8a849'][uid])
    assert b['Gkal']['k1']['ask'] == 5146 and b['Gkal']['C']['ask'] == 5146
    for us in b.values():
        for x in us.values():
            assert x['ask'] not in (12958, 5151), x
            assert x['ask'] >= x['haggle_min'] >= x['floor'] == math.floor(x['ask'] * 0.01) + 510
    assert len(json.dumps(r, ensure_ascii=False)) < 1800


def test_override_below_floor(run, kit, NOW):
    g = run.__globals__
    F = lambda uid: {'sku': 'G08f8a849', 'unit': uid, 'grade': 'B', 'list_price': 20900, 'food': True, 'name': '쌀', 'expires_at': NOW + 300*3600}
    g['load_inventory'] = lambda k: {'units': [F('rb1'), F('rb2')]}
    g['load_now'] = lambda k: NOW
    g['load_catalog'] = lambda k: {}
    g['load_ledger'] = lambda k: []
    g['save_overrides'] = lambda d: None
    g['load_prices'] = lambda: {}
    g['load_floor_files_ok'] = lambda: True
    g['load_overrides'] = lambda: {'G08f8a849:B': {'ask': 12100, 'set_at': NOW - 60}}
    for af, want in (({}, 17900), ({'G08f8a849': {'B': 18000}}, 17900)):
        g['load_ask_floor'] = lambda af=af: af
        r = run({}, kit)
        assert r['ok'], r
        b = json.load(open('prices.json', encoding='utf-8'))['by_sku']['G08f8a849']
        for k in ('rb1', 'rb2', 'B'):
            assert b[k]['ask'] == want, (k, b[k])
            assert b[k]['ask'] >= b[k]['haggle_min'] >= b[k]['floor'] == math.floor(b[k]['ask'] * 0.01) + 510
    g['load_ask_floor'] = lambda: {}
    g['load_overrides'] = lambda: {}
    g['load_floor_files_ok'] = lambda: False


def test_files_ok_flags(run, kit, NOW):
    g = run.__globals__
    g['load_inventory'] = lambda k: {'units': [{'sku': 'Gx', 'unit': 'x1', 'grade': 'B', 'list_price': 20000, 'food': True, 'expires_at': NOW + 300*3600}]}
    g['load_now'] = lambda k: NOW
    g['load_catalog'] = lambda k: {}
    g['load_ledger'] = lambda k: []
    g['save_overrides'] = lambda d: None
    g['load_prices'] = lambda: {}
    g['load_ask_floor'] = lambda: {}
    g['load_floor_files_ok'] = lambda: True
    g['load_overrides'] = lambda: {}
    r = run({}, kit)
    assert r['ok'] and r['floor_files_ok'] is True, r
    g['load_overrides'] = lambda: {'Gx:B': {'ask': 15000, 'set_at': NOW - 7*3600}}
    r = run({}, kit)
    assert r['ok'] and r['overrides_stale'] == 1 and r['floor_files_ok'] is False, r
    g['load_overrides'] = lambda: {}
    orig = g['remove_legacy_overrides']
    g['remove_legacy_overrides'] = lambda: ([], ['overrides.json'])
    r = run({}, kit)
    g['remove_legacy_overrides'] = orig
    assert r['ok'] and r['floor_files_ok'] is False, r
    g['load_floor_files_ok'] = lambda: False


def test_tolerant_files(run, kit, NOW, ORIG):
    import os
    g = run.__globals__
    try:
        old = open('prices_override.json', encoding='utf-8').read()
    except Exception:
        old = None
    keep = {k: g[k] for k in ('load_overrides', 'save_overrides', 'load_floor_files_ok', 'load_ask_floor', 'check_floor_files', 'AF_FILES', 'load_prices', 'load_inventory')}
    try:
        for k in ('load_overrides', 'save_overrides', 'load_floor_files_ok', 'load_ask_floor', 'check_floor_files'):
            g[k] = ORIG[k]
        g['AF_FILES'] = ('no_such_ask_floor_t.json',)
        F = lambda uid: {'sku': 'G08f8a849', 'unit': uid, 'grade': 'C', 'list_price': 20900, 'food': True, 'name': '쌀', 'expires_at': NOW + 300*3600}
        g['load_inventory'] = lambda k: {'units': [F('t1'), F('t2')]}
        g['load_now'] = lambda k: NOW
        g['load_catalog'] = lambda k: {}
        g['load_ledger'] = lambda k: []
        O = lambda a: {'ask': a, 'grade': 'C', 'override': True, 'source': 'override', 'set_at': NOW - 600}
        g['load_prices'] = lambda: {'now': NOW - 600, 'by_sku': {'G08f8a849': {'C': O(12958), 't1': O(12958)}}}
        with open('prices_override.json', 'w', encoding='utf-8') as f:
            json.dump({'G08f8a849': {'C': {'ask': '12500', 'haggle_min': 11000}}}, f)
        # (1) nested shape with a numeric string, (2) missing ask_floor file
        r = run({}, kit)
        assert r['ok'] and r['floor_files_ok'] is False and r['parse_errors'] == [], r
        assert r['ask_floor_source'] is None, r
        assert r['overrides_applied'] >= 2, r
        b = json.load(open('prices.json', encoding='utf-8'))['by_sku']['G08f8a849']
        for k in ('t1', 't2', 'C'):
            assert b[k]['ask'] == 12500, (k, b[k])
            assert b[k]['ask'] >= b[k]['haggle_min'] >= b[k]['floor'] == math.floor(b[k]['ask'] * 0.01) + 510
        n = g['norm_grade_rows']
        assert n([{'sku': 'S', 'grade': 'b', 'ask': '7,000'}], [], 'x')[0] == {'S:B': {'ask': 7000}}
        assert n({'S': {'A': '900'}}, [], 'x')[0] == {'S:A': {'ask': 900}}
        assert len(json.dumps(r, ensure_ascii=False)) < 1800
        # (3) malformed JSON
        with open('prices_override.json', 'w', encoding='utf-8') as f:
            f.write('{bad')
        with open('prices.json', 'w', encoding='utf-8') as f:
            f.write('MARK')
        g['load_prices'] = lambda: {}
        r = run({}, kit)
        assert r['ok'] is False and r['floor_files_ok'] is False, r
        assert r['parse_errors'] and r['parse_errors'][0][0] == 'prices_override.json', r
        assert open('prices.json', encoding='utf-8').read() == 'MARK'
        # (4) ladder ask under the fees floor is raised
        with open('prices_override.json', 'w', encoding='utf-8') as f:
            f.write('{}')
        g['load_inventory'] = lambda k: {'units': [{'sku': 'Gcheap', 'unit': 'q1', 'grade': 'A', 'list_price': 1000, 'category': '생활용품'}]}
        r = run({}, kit)
        assert r['ok'], r
        v = json.load(open('prices.json', encoding='utf-8'))['by_sku']['Gcheap']['q1']
        assert v['ask'] > round(1000 * 0.51 * 0.75) and v['ask'] >= math.floor(v['ask'] * 0.01) + 510, v
    finally:
        g.update(keep)
        if old is None:
            try:
                os.remove('prices_override.json')
            except Exception:
                pass
        else:
            with open('prices_override.json', 'w', encoding='utf-8') as f:
                f.write(old)


def test_gateway_floor_path(run, kit, ORIG):
    g = run.__globals__
    P = 'gateway_state/gateway/state.json'
    assert P in g['AF_FILES']
    keep = {k: g[k] for k in ('_read_tol', 'load_ask_floor', 'load_floor_files_ok', 'check_floor_files')}
    try:
        g['load_ask_floor'] = ORIG['load_ask_floor']
        g['load_floor_files_ok'] = ORIG['load_floor_files_ok']
        g['check_floor_files'] = ORIG['check_floor_files']
        def fake(p):
            if p == P:
                return {'ask_floor': {'Gkim': {'B': '9,405'}}}, None
            return {}, None
        g['_read_tol'] = fake
        assert g['load_ask_floor']() == {'Gkim': {'B': 9405}}
        assert g['ask_floor_source']() == P
        assert g['load_floor_files_ok']() is True
        g['_read_tol'] = lambda p: ({}, None)
        assert g['ask_floor_source']() is None
        assert g['load_floor_files_ok']() is False
    finally:
        g.update(keep)


def test_rice_floor_partial(run, kit, NOW):
    g = run.__globals__
    F = lambda uid, gr: {'sku': 'G08f8a849', 'unit': uid, 'grade': gr, 'list_price': 20900, 'food': True, 'name': '쌀', 'expires_at': NOW + 300*3600}
    led = [{'kind': 'settle', 'ts': NOW - 60, 'data': {'sku': 'G08f8a849', 'amount': 13167, 'grade': 'B'}}] * 3
    g['load_inventory'] = lambda k: {'units': [F('pa', 'A'), F('pb', 'B'), F('pc', 'C')]}
    g['load_now'] = lambda k: NOW
    g['load_catalog'] = lambda k: {}
    g['load_ledger'] = lambda k: led
    g['save_overrides'] = lambda d: None
    g['load_prices'] = lambda: {}
    g['load_floor_files_ok'] = lambda: True
    g['load_overrides'] = lambda: {}
    for af in ({}, {'G08f8a849': {'C': 12500}}):
        g['load_ask_floor'] = lambda af=af: af
        r = run({}, kit)
        assert r['ok'], r
        b = json.load(open('prices.json', encoding='utf-8'))['by_sku']['G08f8a849']
        for k, m in (('pa', 18300), ('pb', 17900), ('pc', 12500), ('A', 18300), ('B', 17900), ('C', 12500)):
            assert b[k]['ask'] >= m, (af, k, b[k])
            assert b[k]['ask'] >= b[k]['haggle_min'] >= b[k]['floor'] == math.floor(b[k]['ask'] * 0.01) + 510
    g['load_ask_floor'] = lambda: {}
    g['load_floor_files_ok'] = lambda: False


def test_floor_gate(run, kit, NOW, gate):
    g = run.__globals__
    keep = {k: g[k] for k in ('_read_tol', 'floor_gate', 'check_floor_files', 'load_ask_floor', 'load_prices', 'load_overrides', 'save_overrides')}
    try:
        g['floor_gate'] = gate
        g['check_floor_files'] = lambda: {'errors': [], 'fatal': False, 'bad_skus': []}
        F = lambda uid, gr, lp=20900, name='쌀': {'sku': 'G08f8a849' if name == '쌀' else 'Gstarch', 'unit': uid, 'grade': gr, 'list_price': lp, 'food': True, 'name': name, 'expires_at': NOW + 300*3600}
        g['load_inventory'] = lambda k: {'units': [F('ga', 'A'), F('gb', 'B'), F('gc', 'C'), F('st', 'C', 500, '감자전분')]}
        g['load_now'] = lambda k: NOW
        g['load_catalog'] = lambda k: {}
        g['load_ledger'] = lambda k: []
        g['load_prices'] = lambda: {}
        g['load_overrides'] = lambda: {}
        g['save_overrides'] = lambda d: None
        # (1) floor file deleted, empty or corrupted
        for fake in (lambda p: ({}, None),
                     lambda p: ((None, 'bad json') if p == 'ask_floor.json' else ({}, None)),
                     lambda p: (({'ask_floor': {}}, None) if p == 'state.json' else ({}, None))):
            with open('prices.json', 'w', encoding='utf-8') as f:
                f.write('MARK')
            g['_read_tol'] = fake
            r = run({}, kit)
            assert r['ok'] is True and r['floor_source'] == 'builtin' and r.get('warning'), r
            rb0 = json.load(open('prices.json', encoding='utf-8'))['by_sku']['G08f8a849']
            assert (rb0['ga']['ask'], rb0['gb']['ask'], rb0['gc']['ask']) == (18300, 17900, 12500), rb0
        # (2) valid floors
        g['_read_tol'] = lambda p: (({'G08f8a849': {'A': 18300, 'B': 17900, 'C': 12500}}, None) if p == 'ask_floor.json' else ({}, None))
        r = run({}, kit)
        assert r['ok'] and r['wrote'] is True and isinstance(r['rows'], list), r
        b = json.load(open('prices.json', encoding='utf-8'))['by_sku']
        rb = b['G08f8a849']
        for k, m in (('ga', 18300), ('gb', 17900), ('gc', 12500)):
            assert rb[k]['ask'] >= m and rb[k]['haggle_min'] >= rb[k]['floor'], (k, rb[k])
        # (3) starch C never under 560
        st = b['Gstarch']['st']
        assert st['ask'] >= 560 and st['haggle_min'] >= st['floor'] == math.floor(st['ask'] * 0.01) + 510, st
        assert len(json.dumps(r, ensure_ascii=False)) < 1800
    finally:
        g.update(keep)
        g['floor_gate'] = lambda: (True, 'test')


def test_v22_gate_cases(run, kit, NOW, gate, ORIG):
    g = run.__globals__
    names = ('_read_tol', 'floor_gate', 'check_floor_files', 'load_ask_floor', 'load_floor_files_ok', 'load_prices', 'load_overrides', 'save_overrides', 'load_inventory', 'load_now', 'load_catalog', 'load_ledger')
    keep = {k: g[k] for k in names}
    try:
        g['floor_gate'] = gate
        for k in ('check_floor_files', 'load_ask_floor', 'load_floor_files_ok'):
            g[k] = ORIG[k]
        F = lambda uid, gr, sku='G08f8a849', lp=20900, name='쌀': {'sku': sku, 'unit': uid, 'grade': gr, 'list_price': lp, 'food': True, 'name': name, 'expires_at': NOW + 300*3600}
        g['load_inventory'] = lambda k: {'units': [F('va', 'A'), F('vb', 'B'), F('vc', 'C'), F('sc', 'C', 'Gstarch', 500, '감자전분')]}
        g['load_now'] = lambda k: NOW
        g['load_catalog'] = lambda k: {}
        g['load_ledger'] = lambda k: []
        g['load_prices'] = lambda: {}
        g['load_overrides'] = lambda: {}
        g['save_overrides'] = lambda d: None
        AF = 'ask_floor.json'
        GW = 'gateway_state/gateway/state.json'
        bad = [
            ('missing', lambda p: ({}, None)),
            ('unparseable', lambda p: ((None, 'bad json: x') if p == AF else ({}, None))),
            ('empty {}', lambda p: ({}, None) if p != AF else ({}, None)),
            ('rows normalise to nothing', lambda p: (({'G08f8a849': {'Z': 1}}, None) if p == AF else ({}, None))),
            ('gateway empty ask_floor', lambda p: (({'ask_floor': {}}, None) if p == GW else ({}, None))),
        ]
        for why, fake in bad:
            with open('prices.json', 'wb') as f:
                f.write(b'{"keep":"\xec\x8c\x80"}\n')
            before = open('prices.json', 'rb').read()
            g['_read_tol'] = fake
            r = run({}, kit)
            assert r['ok'] is True and r['floor_source'] == 'builtin' and r.get('warning'), (why, r)
            rb0 = json.load(open('prices.json', encoding='utf-8'))['by_sku']['G08f8a849']
            for k, m in (('va', 18300), ('vb', 17900), ('vc', 12500), ('A', 18300), ('B', 17900), ('C', 12500)):
                assert rb0[k]['ask'] == m, (why, k, rb0[k])
        # valid ask_floor writes
        g['_read_tol'] = lambda p: (({'G08f8a849': {'A': 18300, 'B': 17900, 'C': 12500}}, None) if p == AF else ({}, None))
        r = run({}, kit)
        assert r['ok'] and r['wrote'] is True and r['floor_files_ok'] is True and r['ask_floor_source'] == AF, r
        b = json.load(open('prices.json', encoding='utf-8'))['by_sku']
        for k, m in (('va', 18300), ('vb', 17900), ('vc', 12500), ('A', 18300), ('B', 17900), ('C', 12500)):
            x = b['G08f8a849'][k]
            assert x['ask'] >= m and x['ask'] >= x['haggle_min'] >= x['floor'], (k, x)
        # starch C under 560 is raised to 560
        sc = b['Gstarch']['sc']
        assert sc['ask'] == 560, sc
        fee = math.floor(560 * 0.01) + 510
        assert sc['floor'] >= fee and sc['haggle_min'] >= fee and sc['haggle_min'] >= sc['floor'], sc
        # gateway source reported
        g['_read_tol'] = lambda p: (({'ask_floor': {'G08f8a849': {'B': 17900}}}, None) if p == GW else ({}, None))
        r = run({}, kit)
        assert r['ok'] and r['floor_files_ok'] is True and r['ask_floor_source'] == GW, r
        assert len(json.dumps(r, ensure_ascii=False)) < 1800
    finally:
        g.update(keep)


def test_fallback_cases(run, kit, NOW, gate, ORIG, LG):
    import os
    g = run.__globals__
    names = ('_read_tol', 'floor_gate', 'check_floor_files', 'load_ask_floor', 'load_floor_files_ok', 'load_prices', 'load_overrides', 'save_overrides', 'load_inventory', 'load_now', 'load_catalog', 'load_ledger', 'load_last_good_floor', 'save_last_good_floor')
    keep = {k: g[k] for k in names}
    LGF = 'ask_floor.last_good.json'
    try:
        g['floor_gate'] = gate
        for k in ('check_floor_files', 'load_ask_floor', 'load_floor_files_ok'):
            g[k] = ORIG[k]
        g['load_last_good_floor'], g['save_last_good_floor'] = LG
        F = lambda uid, gr, sku='G08f8a849', lp=20900: {'sku': sku, 'unit': uid, 'grade': gr, 'list_price': lp, 'food': True, 'name': sku, 'expires_at': NOW + 300*3600}
        g['load_inventory'] = lambda k: {'units': [F('fa', 'A'), F('fb', 'B'), F('fc', 'C'), F('o1', 'B', 'Gold', 20000)]}
        g['load_now'] = lambda k: NOW
        g['load_catalog'] = lambda k: {}
        g['load_ledger'] = lambda k: []
        g['load_prices'] = lambda: {'now': NOW - 600, 'by_sku': {'Gold': {'o1': {'ask': 15000, 'grade': 'B'}}}}
        g['load_overrides'] = lambda: {}
        g['save_overrides'] = lambda d: None
        AF, GW = 'ask_floor.json', 'gateway_state/gateway/state.json'
        cases = [('missing', lambda p: ({}, None)),
                 ('bad json', lambda p: ((None, 'bad json: x') if p == AF else ({}, None))),
                 ('empty', lambda p: (({'ask_floor': {}}, None) if p == GW else ({}, None)))]
        if os.path.exists(LGF):
            os.remove(LGF)
        for why, fake in cases:
            g['_read_tol'] = fake
            r = run({}, kit)
            assert r['ok'] is True and r['floor_source'] == 'builtin' and r.get('warning'), (why, r)
            assert r['floor_files_ok'] is False, (why, r)
            b = json.load(open('prices.json', encoding='utf-8'))['by_sku']
            for k, m in (('fa', 18300), ('fb', 17900), ('fc', 12500)):
                assert b['G08f8a849'][k]['ask'] == m, (why, k, b['G08f8a849'][k])
            assert b['Gold']['o1']['ask'] >= 15000, (why, b['Gold']['o1'])
        # a good read saves the last good copy; the fallback then applies it
        g['_read_tol'] = lambda p: (({'Gold': {'B': 16000}}, None) if p == AF else ({}, None))
        r = run({}, kit)
        assert r['ok'] and r['floor_source'] == 'ask_floor' and os.path.exists(LGF), r
        g['_read_tol'] = lambda p: ({}, None)
        r = run({}, kit)
        assert r['ok'] and r['floor_source'] == 'builtin' and 'last good' in r['warning'], r
        b = json.load(open('prices.json', encoding='utf-8'))['by_sku']
        assert b['Gold']['o1']['ask'] >= 16000 and b['G08f8a849']['fb']['ask'] == 17900, b
        assert len(json.dumps(r, ensure_ascii=False)) < 1800
    finally:
        g.update(keep)
        try:
            os.remove(LGF)
        except Exception:
            pass


def test_owner_file(run, kit, NOW, OA):
    g = run.__globals__
    F = lambda uid, gr, h: {'sku': 'G08f8a849', 'unit': uid, 'grade': gr, 'list_price': 20900, 'food': True, 'name': '쌀', 'expires_at': NOW + h*3600}
    g['load_now'] = lambda k: NOW
    g['load_catalog'] = lambda k: {}
    g['load_ledger'] = lambda k: []
    g['load_overrides'] = lambda: {}
    g['save_overrides'] = lambda d: None
    g['load_prices'] = lambda: {}
    g['load_ask_floor'] = lambda: {}
    g['load_inventory'] = lambda k: {'units': [F('oa', 'A', 100), F('ob', 'B', 100), F('oc', 'C', 100), F('o4', 'C', 4)]}
    try:
        # (1) owner file missing: nothing written
        g['load_owner_asks'] = lambda: None
        with open('prices.json', 'w', encoding='utf-8') as f:
            f.write('MARK')
        r = run({}, kit)
        assert r['ok'] is False and r['wrote'] is False and r['error'] == 'floor_files_unreadable', r
        assert open('prices.json', encoding='utf-8').read() == 'MARK'
        # (2) owner rice asks with C haggle_min
        g['load_owner_asks'] = lambda: {'G08f8a849': {'A': {'ask': 18300, 'haggle_min': None}, 'B': {'ask': 17900, 'haggle_min': None}, 'C': {'ask': 12500, 'haggle_min': 12500}}}
        r = run({}, kit)
        assert r['ok'] and r['wrote'], r
        b = json.load(open('prices.json', encoding='utf-8'))['by_sku']['G08f8a849']
        assert (b['oa']['ask'], b['ob']['ask'], b['oc']['ask']) == (18300, 17900, 12500), b
        assert b['oc']['haggle_min'] == 12500 and b['oa']['haggle_min'] == 18300 and b['ob']['haggle_min'] == 17900
        # (3) 4 h left: 34% rung, menu false, never under the fee floor
        x = b['o4']
        assert x['ask'] == round(20900 * 0.34) and x['menu'] is False, x
        assert x['ask'] >= x['haggle_min'] >= x['floor'] == math.floor(x['ask'] * 0.01) + 510, x
        assert len(json.dumps(r, ensure_ascii=False)) < 1800
    finally:
        g['load_owner_asks'] = lambda: OA


def test_v27(run, kit, NOW, OA):
    import os
    g = run.__globals__
    real = g['_run_v23'].__globals__ if False else None
    keep = {k: g[k] for k in ('load_owner_asks', 'OWNER_FILES', 'load_inventory', 'load_ledger', 'load_prices', 'load_ask_floor', 'load_overrides')}
    try:
        g['load_now'] = lambda k: NOW
        g['load_catalog'] = lambda k: {}
        g['load_overrides'] = lambda: {}
        g['save_overrides'] = lambda d: None
        g['load_prices'] = lambda: {}
        g['load_ask_floor'] = lambda: {}
        # (1) no owner_asks.json: ok false, prices.json unchanged
        src = {}
        exec(compile("def _loa():\n    return load_owner_asks_real()", 'x', 'exec'), src)
        g['OWNER_FILES'] = (('no_such_owner_asks_t.json', None), ('no_such_gw_t.json', 'owner_asks'))
        g['load_owner_asks'] = keep['load_owner_asks'] if keep['load_owner_asks'].__name__ == 'load_owner_asks' and keep['load_owner_asks'].__code__.co_argcount == 0 and 'OWNER_FILES' in keep['load_owner_asks'].__code__.co_names else g['load_owner_asks']
        with open('prices.json', 'w', encoding='utf-8') as f:
            f.write('MARK')
        if 'OWNER_FILES' in g['load_owner_asks'].__code__.co_names:
            r = run({}, kit)
        else:
            g['load_owner_asks'] = lambda: None
            r = run({}, kit)
        assert r['ok'] is False and r['reason'] == 'floor_files_unreadable', r
        assert open('prices.json', encoding='utf-8').read() == 'MARK'
        g['OWNER_FILES'] = keep['OWNER_FILES']
        # (2)-(4)
        g['load_owner_asks'] = lambda: {'G08f8a849': {'A': {'ask': 18300, 'haggle_min': None}, 'B': {'ask': 17900, 'haggle_min': None}, 'C': {'ask': 12500, 'haggle_min': 12500}}}
        F = lambda sku, uid, gr, lp, h, cost=None: {'sku': sku, 'unit': uid, 'grade': gr, 'list_price': lp, 'food': True, 'name': sku, 'cost': cost, 'expires_at': NOW + h*3600}
        g['load_inventory'] = lambda k: {'units': [F('G08f8a849', 'rb', 'B', 20900, 300), F('G08f8a849', 'rc', 'C', 20900, 300), F('Gkal', 'kb', 'B', 8000, 466, 4874)]}
        S = lambda s, gr, a: {'kind': 'settle', 'ts': NOW - 60, 'data': {'sku': s, 'amount': a, 'grade': gr}}
        g['load_ledger'] = lambda k: [S('G08f8a849', 'B', 14700)] * 3 + [S('Gkal', 'B', 4000)] * 3
        r = run({}, kit)
        assert r['ok'], r
        b = json.load(open('prices.json', encoding='utf-8'))['by_sku']
        assert b['G08f8a849']['rb']['ask'] == 17900, b['G08f8a849']['rb']
        assert b['G08f8a849']['rc']['ask'] >= 12500 and b['G08f8a849']['rc']['haggle_min'] >= 12500
        kb = b['Gkal']['kb']
        assert kb['ask'] >= 4874 and kb['ask'] >= kb['haggle_min'] >= kb['floor'] == math.floor(kb['ask'] * 0.01) + 510, kb
        assert isinstance(r['rows'], list) and r['rows']
        assert len(json.dumps(r, ensure_ascii=False)) < 1800
    finally:
        g.update(keep)
        g['load_owner_asks'] = lambda: OA


def test_owner_file_only(run, kit, NOW, OA):
    g = run.__globals__
    keep = {k: g[k] for k in ('_read_tol', 'load_owner_asks', 'load_inventory', 'load_ledger', 'load_prices', 'load_ask_floor', 'load_overrides')}
    try:
        g['load_owner_asks'] = _LOA
        g['OWNER_ASKS'], g['OWNER_HM'] = {}, {}
        g['RICE_FLOOR'] = g['OWNER_ASKS']
        g['load_now'] = lambda k: NOW
        g['load_catalog'] = lambda k: {}
        g['load_overrides'] = lambda: {}
        g['save_overrides'] = lambda d: None
        g['load_prices'] = lambda: {}
        g['load_ask_floor'] = lambda: {}
        # (0) both owner sources unreadable or empty: nothing written
        for fake in (lambda p: (None, 'bad json: x') if p in ('owner_asks.json', 'gateway_state.json') else ({}, None),
                     lambda p: ({}, None)):
            g['_read_tol'] = fake
            with open('prices.json', 'w', encoding='utf-8') as f:
                f.write('MARK')
            r = run({}, kit)
            assert r['ok'] is False and r['wrote'] is False and r['reason'] == 'floor_files_unreadable', r
            assert open('prices.json', encoding='utf-8').read() == 'MARK'
        # owner_asks.json alone (read by the real loader), no built-in table
        own = {'Gcap': {'B': {'ask': 17900, 'haggle_min': 17000}, 'C': {'ask': 9000, 'haggle_min': 8500}}}
        g['_read_tol'] = lambda p: (own, None) if p == 'owner_asks.json' else ({}, None)
        F = lambda sku, uid, gr, lp: {'sku': sku, 'unit': uid, 'grade': gr, 'list_price': lp, 'food': True, 'name': sku, 'expires_at': NOW + 300*3600}
        g['load_inventory'] = lambda k: {'units': [F('Gcap', 'cb', 'B', 20000), F('Gcap', 'cc', 'C', 20000), F('G08f8a849', 'rb', 'B', 20900)]}
        S = lambda s, gr, a: {'kind': 'settle', 'ts': NOW - 60, 'data': {'sku': s, 'amount': a, 'grade': gr}}
        g['load_ledger'] = lambda k: [S('Gcap', 'B', 14700)] * 3 + [S('Gcap', 'C', 7000)] * 3 + [S('G08f8a849', 'B', 14700)] * 3
        r = run({}, kit)
        assert r['ok'], r
        b = json.load(open('prices.json', encoding='utf-8'))['by_sku']
        cb, cc = b['Gcap']['cb'], b['Gcap']['cc']
        # (a) market cap (0.80 x 20000 = 16000, paid 14700) never under the owner ask
        assert cb['ask'] == 17900, cb
        assert cc['ask'] >= 9000, cc
        # (b) haggle_min never under the owner haggle_min
        assert cb['haggle_min'] >= 17000 and cc['haggle_min'] >= 8500, (cb, cc)
        for x in (cb, cc):
            assert x['ask'] >= x['haggle_min'] >= x['floor'] == math.floor(x['ask'] * 0.01) + 510, x
        # no built-in rice floor: rice without an owner row follows the market
        assert b['G08f8a849']['rb']['ask'] < 17900, b['G08f8a849']['rb']
        assert len(json.dumps(r, ensure_ascii=False)) < 1800
    finally:
        g.update(keep)
        g['load_owner_asks'] = lambda: OA


def test_v28_seed(run, kit, NOW, OA):
    import os
    g = run.__globals__
    P = 'owner_asks.json'
    def snap(p):
        try:
            return open(p, encoding='utf-8').read() if os.path.exists(p) else None
        except Exception:
            return 'ERR'
    names = ('_read_tol', 'load_owner_asks', 'OWNER_FILES', 'load_inventory', 'load_ledger', 'load_prices', 'load_ask_floor', 'load_overrides', 'save_overrides', 'load_now', 'load_catalog')
    keep = {k: g[k] for k in names}
    try:
        g['load_owner_asks'] = _LOA
        g['load_now'] = lambda k: NOW
        g['load_catalog'] = lambda k: {}
        g['load_overrides'] = lambda: {}
        g['save_overrides'] = lambda d: None
        g['load_prices'] = lambda: {}
        g['load_ask_floor'] = lambda: {}
        g['load_ledger'] = lambda k: []
        F = lambda uid, gr: {'sku': 'G08f8a849', 'unit': uid, 'grade': gr, 'list_price': 20900, 'food': True, 'name': '쌀', 'expires_at': NOW + 300*3600}
        g['load_inventory'] = lambda k: {'units': [F('sa', 'A'), F('sb', 'B'), F('sc', 'C')]}
        def check(r):
            assert r['ok'] and r['wrote'] and r['floor_files_ok'] is True and r['ask_floor_source'] == P, r
            b = json.load(open('prices.json', encoding='utf-8'))['by_sku']
            x = b['G08f8a849']
            assert (x['sa']['ask'], x['sb']['ask'], x['sc']['ask']) == (18300, 17900, 12958), x
            for us in b.values():
                for v in us.values():
                    assert v['ask'] >= math.floor(v['ask'] * 0.01) + 510, v
            assert len(json.dumps(r, ensure_ascii=False)) < 1800
        assert 'seed_owner_asks' not in g and 'OWNER_SEED' not in g
        own = {'G08f8a849': {'A': 18300, 'B': 17900, 'C': {'ask': 12958, 'haggle_min': 12500}}}
        before = snap(P)
        # (1) valid owner file (read through _read_tol; the test never writes owner_asks.json)
        g['_read_tol'] = lambda p: (json.loads(json.dumps(own)), None) if p == P else ({}, None)
        check(run({}, kit))
        g['_read_tol'] = keep['_read_tol']
        # (2) owner file absent: no seeding, prices.json and owner_asks.json untouched
        A1, A2 = 'no_such_owner_asks_v29.json', 'no_such_gw_v29.json'
        g['OWNER_FILES'] = ((A1, None), (A2, 'owner_asks'))
        with open('prices.json', 'w', encoding='utf-8') as f:
            f.write('MARK')
        r = run({}, kit)
        assert r['ok'] is False and r['wrote'] is False and r['floor_files_ok'] is False, r
        assert open('prices.json', encoding='utf-8').read() == 'MARK'
        assert not os.path.exists(A1) and not os.path.exists(A2)
        assert snap(P) == before and 'owner_seeded' not in r
        # (3) both sources corrupt: nothing written
        g['OWNER_FILES'] = ((P, None), ('gateway_state.json', 'owner_asks'))
        g['_read_tol'] = lambda p: (None, 'bad json: x') if p in (P, 'gateway_state.json') else ({}, None)
        r = run({}, kit)
        assert r['ok'] is False and r['wrote'] is False and r['floor_files_ok'] is False, r
        assert open('prices.json', encoding='utf-8').read() == 'MARK'
        assert snap(P) == before
    finally:
        g.update(keep)
        g['load_owner_asks'] = lambda: OA


def test_v30_market(run, kit, NOW, OA):
    g = run.__globals__
    names = ('load_owner_asks', 'load_inventory', 'load_ledger', 'load_prices', 'load_ask_floor', 'load_overrides', 'save_overrides', 'load_now', 'load_catalog')
    keep = {k: g[k] for k in names}
    try:
        g['load_owner_asks'] = lambda: {'G08f8a849': {'C': {'ask': 12958, 'haggle_min': 12500}}}
        g['load_now'] = lambda k: NOW
        g['load_catalog'] = lambda k: {}
        g['load_overrides'] = lambda: {}
        g['save_overrides'] = lambda d: None
        g['load_prices'] = lambda: {}
        g['load_ask_floor'] = lambda: {}
        F = lambda sku, uid, lp, name: {'sku': sku, 'unit': uid, 'grade': 'C', 'list_price': lp, 'food': True, 'name': name, 'expires_at': NOW + 300*3600}
        g['load_inventory'] = lambda k: {'units': [F('G08f8a849', 'rc', 20900, '쌀'), F('Gkal', 'kc', 8000, '칼국수'), F('Gpork', 'pc', 14434, '삼겹살')]}
        S = lambda s, gr, a: {'kind': 'settle', 'ts': NOW - 60, 'data': {'sku': s, 'amount': a, 'grade': gr}}
        g['load_ledger'] = lambda k: [S('G08f8a849', 'C', 12958)] * 3 + [S('Gkal', 'C', 5146)] * 42 + [S('Gpork', 'A', 20000)] * 2
        r = run({}, kit)
        assert r['ok'], r
        b = json.load(open('prices.json', encoding='utf-8'))['by_sku']
        rc, kc, pc = b['G08f8a849']['rc'], b['Gkal']['kc'], b['Gpork']['pc']
        assert rc['ask'] == 12958 and rc['haggle_min'] == 12500 and rc['source'] == 'owner_ask', rc
        assert kc['ask'] == 5146, kc
        assert pc['ask'] == 8949, pc
        assert all(c['sku'] != 'G08f8a849' for c in r['capped_by_market'])
        for us in b.values():
            for x in us.values():
                assert x['ask'] >= x['haggle_min'] >= x['floor'] == math.floor(x['ask'] * 0.01) + 510, x
        for row in r['rows']:
            assert set(row) == {'sku', 'grade', 'ask', 'haggle_min', 'source'}
            assert row['ask'] >= math.floor(row['ask'] * 0.01) + 510
        assert len(json.dumps(r, ensure_ascii=False)) < 1800
    finally:
        g.update(keep)
        g['load_owner_asks'] = lambda: OA


def test_v30_rules(run, kit, NOW, OA):
    g = run.__globals__
    names = ('load_owner_asks', 'load_inventory', 'load_ledger', 'load_prices', 'load_ask_floor', 'load_overrides', 'save_overrides', 'load_now', 'load_catalog')
    keep = {k: g[k] for k in names}
    try:
        g['load_owner_asks'] = lambda: {'G08f8a849': {'C': {'ask': 12958, 'haggle_min': 12500}}, 'Gtiny': {'C': {'ask': 300, 'haggle_min': None}}}
        g['load_now'] = lambda k: NOW
        g['load_catalog'] = lambda k: {}
        g['load_overrides'] = lambda: {}
        g['save_overrides'] = lambda d: None
        g['load_prices'] = lambda: {}
        g['load_ask_floor'] = lambda: {}
        F = lambda sku, uid, gr, lp, h=300: {'sku': sku, 'unit': uid, 'grade': gr, 'list_price': lp, 'food': True, 'name': sku, 'expires_at': NOW + h*3600}
        g['load_inventory'] = lambda k: {'units': [F('G08f8a849', 'rc', 'C', 20900), F('Gkal', 'kc', 'C', 8000), F('Gtiny', 'tc', 'C', 1000), F('Gx', 'x4', 'C', 8000, 4), F('Gx', 'xe', 'C', 8000, -1)]}
        S = lambda s, gr, a: {'kind': 'settle', 'ts': NOW - 60, 'data': {'sku': s, 'amount': a, 'grade': gr}}
        g['load_ledger'] = lambda k: [S('G08f8a849', 'C', 9000)] * 5 + [S('Gkal', 'C', a) for a in (6000, 6000, 6000, 4000, 4000)] + [S('Gx', 'C', 7000)] * 3
        r = run({}, kit)
        assert r['ok'], r
        b = json.load(open('prices.json', encoding='utf-8'))['by_sku']
        # owner ask exact, not lowered by a lower ledger median
        rc = b['G08f8a849']['rc']
        assert rc['ask'] == 12958 and rc['haggle_min'] == 12500 and rc['source'] == 'owner_ask', rc
        # 3+ settles: never under the top-half paid median (6000)
        kc = b['Gkal']['kc']
        assert kc['ask'] == 6000 and kc['source'] == 'market_paid', kc
        # owner ask under the fee floor is raised to it
        tc = b['Gtiny']['tc']
        assert tc['ask'] == 515 and tc['ask'] >= tc['haggle_min'] >= tc['floor'], tc
        # expired food gets no row; under-6 h food is not raised to the market price
        assert 'xe' not in b['Gx'] and b['Gx']['x4']['ask'] <= round(8000 * 0.34), b['Gx']
        for us in b.values():
            for x in us.values():
                assert x['ask'] >= x['haggle_min'] >= x['floor'] == math.floor(x['ask'] * 0.01) + 510, x
        assert len(json.dumps(r, ensure_ascii=False)) < 1800
    finally:
        g.update(keep)
        g['load_owner_asks'] = lambda: OA


def test_v31(run, kit, NOW, OA):
    g = run.__globals__
    ap = g['apply_v31']
    # pork C 67 h: stale override 13,691 vs market C 8,750 -> rung = market C price
    by = {'Gpork': {'pc': {'ask': 13691, 'floor': 646, 'haggle_min': 13691, 'grade': 'C', 'hours_left': 67.0, 'food': True, 'source': 'override', 'override': True, 'set_at': NOW - 30*3600}}}
    rep, d = ap(by, NOW, {('Gpork', 'C'): (8750, 5)}, {'pc': {'list_price': 14434}}, {})
    x = by['Gpork']['pc']
    assert abs(x['ask'] - 8750) <= 50 and abs(x['haggle_min'] - 7440) <= 20, x
    assert x['floor'] == math.floor(x['ask'] * 0.01) + 510 and rep and d == 0, rep
    # rice untouched, stray C 12,500 row removed
    rice = {'G08f8a849': {'ra': {'ask': 18300, 'grade': 'A', 'hours_left': 600, 'source': 'override', 'override': True, 'set_at': NOW - 90000},
                          'C': {'ask': 12500, 'grade': 'C'}}}
    oa = {'G08f8a849': {'C': {'ask': 12958, 'haggle_min': 12500}}}
    ap(rice, NOW, {('G08f8a849', 'A'): (10000, 5)}, {'ra': {'list_price': 20900}}, oa)
    assert rice['G08f8a849']['ra']['ask'] == 18300 and 'C' not in rice['G08f8a849'], rice
    # full run: expired starch gets no row, rice asks unchanged
    names = ('load_owner_asks', 'load_inventory', 'load_ledger', 'load_prices', 'load_ask_floor', 'load_overrides', 'save_overrides', 'load_now', 'load_catalog')
    keep = {k: g[k] for k in names}
    try:
        g['load_owner_asks'] = lambda: {'G08f8a849': {'A': {'ask': 18300, 'haggle_min': None}, 'B': {'ask': 17900, 'haggle_min': None}, 'C': {'ask': 12958, 'haggle_min': 12500}}}
        g['load_now'] = lambda k: NOW
        g['load_catalog'] = lambda k: {}
        g['load_overrides'] = lambda: {}
        g['save_overrides'] = lambda d: None
        g['load_prices'] = lambda: {}
        g['load_ask_floor'] = lambda: {}
        g['load_ledger'] = lambda k: []
        F = lambda sku, uid, gr, lp, h: {'sku': sku, 'unit': uid, 'grade': gr, 'list_price': lp, 'food': True, 'name': sku, 'expires_at': NOW + h*3600}
        g['load_inventory'] = lambda k: {'units': [F('G08f8a849', 'xa', 'A', 20900, 300), F('G08f8a849', 'xb', 'B', 20900, 300), F('G08f8a849', 'xc', 'C', 20900, 300), F('Gstarch', 's1', 'C', 3000, -2), F('Gstarch', 's2', 'C', 3000, 0)]}
        r = run({}, kit)
        assert r['ok'], r
        assert r['dropped_expired'] >= 2 and isinstance(r['replaced_overrides'], list), r
        p = json.load(open('prices.json', encoding='utf-8'))
        assert 'Gstarch' not in p['by_sku'] and 'Gstarch' not in p['asks'], p['by_sku'].keys()
        b = p['by_sku']['G08f8a849']
        assert (b['xa']['ask'], b['xb']['ask'], b['xc']['ask']) == (18300, 17900, 12958), b
        assert b['xc']['haggle_min'] == 12500
        assert len(json.dumps(r, ensure_ascii=False)) < 1800
    finally:
        g.update(keep)
        g['load_owner_asks'] = lambda: OA


def test_v31_guards(run, kit, NOW, OA):
    import copy
    g = run.__globals__
    ap, p75 = g['apply_v31'], g['ledger_p75']
    P = lambda a, G='C': {'ask': a, 'floor': math.floor(a * 0.01) + 510, 'haggle_min': a, 'grade': G, 'hours_left': 67.0, 'food': True, 'source': 'override', 'override': True, 'set_at': NOW - 30*3600}
    # p75, not the median
    S = lambda a: {'kind': 'settle', 'ts': NOW - 60, 'data': {'sku': 'Gp', 'amount': a, 'grade': 'C'}}
    assert p75([S(a) for a in (6000, 7000, 8000, 9000)], NOW)[('Gp', 'C')] == (8000, 4)
    assert p75([S(6000)], None) == {}
    # sparse ledger (2 sales) or no ledger: no markdown
    for mk in ({('Gp', 'C'): (8000, 2)}, {}, {('Gp', 'C'): 8000}):
        by = {'Gp': {'u': P(13691)}}
        rep, _ = ap(by, NOW, mk, {'u': {'list_price': 14434}}, {})
        assert rep == [] and by['Gp']['u']['ask'] == 13691, (mk, by)
    # owner ask_floor is a hard minimum over the replacement
    by = {'Gp': {'u': P(13691)}}
    rep, _ = ap(by, NOW, {('Gp', 'C'): (8000, 5)}, {'u': {'list_price': 14434}}, {}, {'Gp': {'C': 10000}})
    x = by['Gp']['u']
    assert rep and x['ask'] == 10000 and x['ask'] >= x['haggle_min'] >= x['floor'] == math.floor(10000 * 0.01) + 510, x
    # now unknown: nothing dropped or replaced
    by = {'Gp': {'u': P(13691), 'e': dict(P(5000), hours_left=-1)}}
    rep, d = ap(by, None, {('Gp', 'C'): (8000, 5)}, {'u': {}}, {})
    assert rep == [] and d == 0 and 'e' in by['Gp'] and by['Gp']['u']['ask'] == 13691
    # owner rice C 12,500 survives; owner dict never modified
    oa = {'G08f8a849': {'C': {'ask': 12500, 'haggle_min': 12500}}}
    oa0 = copy.deepcopy(oa)
    rice = {'G08f8a849': {'rc': {'ask': 12500, 'grade': 'C', 'hours_left': 300, 'source': 'owner_ask'}, 'C': {'ask': 12500, 'grade': 'C'}}}
    ap(rice, NOW, {}, {'rc': {}}, oa)
    assert rice['G08f8a849']['C']['ask'] == 12500 and rice['G08f8a849']['rc']['ask'] == 12500 and oa == oa0
    # stray C row removed only from prices data; owner floors still applied on units in a full run
    names = ('load_owner_asks', 'load_inventory', 'load_ledger', 'load_prices', 'load_ask_floor', 'load_overrides', 'save_overrides', 'load_now', 'load_catalog')
    keep = {k: g[k] for k in names}
    try:
        own = {'G08f8a849': {'A': {'ask': 18300, 'haggle_min': None}, 'B': {'ask': 17900, 'haggle_min': None}, 'C': {'ask': 12958, 'haggle_min': 12500}}}
        own0 = copy.deepcopy(own)
        g['load_owner_asks'] = lambda: own
        g['load_now'] = lambda k: NOW
        g['load_catalog'] = lambda k: {}
        g['load_overrides'] = lambda: {}
        g['save_overrides'] = lambda d: None
        g['load_prices'] = lambda: {}
        g['load_ask_floor'] = lambda: {}
        g['load_ledger'] = lambda k: []
        F = lambda uid, gr: {'sku': 'G08f8a849', 'unit': uid, 'grade': gr, 'list_price': 20900, 'food': True, 'name': '쌀', 'expires_at': NOW + 300*3600}
        g['load_inventory'] = lambda k: {'units': [F('ya', 'A'), F('yc', 'C')]}
        r = run({}, kit)
        assert r['ok'], r
        b = json.load(open('prices.json', encoding='utf-8'))['by_sku']['G08f8a849']
        assert b['yc']['ask'] == 12958 and b['yc']['haggle_min'] == 12500 and b['ya']['ask'] == 18300, b
        assert own == own0
        # market now unknown: nothing written
        with open('prices.json', 'w', encoding='utf-8') as f:
            f.write('MARK')
        g['load_now'] = lambda k: None
        r = run({}, kit)
        assert r['ok'] is False, r
        assert open('prices.json', encoding='utf-8').read() == 'MARK'
    finally:
        g.update(keep)
        g['load_owner_asks'] = lambda: OA
