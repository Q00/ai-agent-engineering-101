class R:
    def __init__(self, code, body):
        self.status_code = code
        self._b = body
        self.headers = {}
        self.text = str(body)
    def json(self):
        return self._b


NOW = 1795655000


def _old_test(run, kit):
    g = run.__globals__
    old = {k: g[k] for k in ('httpx', 'load_prices', 'load_state', 'save_state')}
    inv = {'units': [
        {'sku': 'S1', 'unit': 'u1', 'grade': 'C', 'name': '꼬불이 콩나물 1kg', 'category': '채소', 'list_price': 4900, 'expires_at': NOW + 20000},
        {'sku': 'S1', 'unit': 'u2', 'grade': 'A', 'name': '꼬불이 콩나물 1kg', 'category': '채소', 'list_price': 4900, 'expires_at': NOW + 90000},
        {'sku': 'S2', 'unit': 'u3', 'grade': 'B', 'name': '시금치 300g', 'category': '채소', 'list_price': 3000},
        {'sku': 'S3', 'unit': 'u4', 'grade': 'B', 'name': '주방 세제 1L', 'category': '생활용품', 'list_price': 5000},
        {'sku': 'S4', 'unit': 'u5', 'grade': 'A', 'name': '두부 300g', 'category': '두부', 'list_price': 3000, 'expires_at': NOW + 1800}]}
    prices = {'S1': {'u1': 2370, 'u2': 2814}, 'S2': {'u3': 1500}, 'S3': {'u4': 4000}, 'S4': {'u5': 2000}}
    calls = {'post': 0}
    box = {'state': {}, 'saved': None}

    class H:
        @staticmethod
        def get(url, **kw):
            if url.endswith('/api/restock'):
                return R(200, {'now': NOW})
            if url.endswith('/api/inventory'):
                return R(200, inv)
            if url.endswith('/api/forum'):
                return R(200, {'posts': []})
            return R(404, {})
        @staticmethod
        def post(url, **kw):
            calls['post'] += 1
            return R(201, {'id': 'p1'})

    def save(s):
        box['saved'] = s
        return True

    try:
        g['httpx'] = H
        g['load_prices'] = lambda: prices
        g['load_state'] = lambda: box['state']
        g['save_state'] = save
        r = run({'dry_run': True}, kit)
        assert r['ok'] and r['posted'] is False, r
        assert calls['post'] == 0 and box['saved'] is None
        t = r['text']
        assert 'C 2370' in t and 'A 2814' not in t and ' A ' not in t.split('세제')[0], t
        units = {e['unit'] for e in r['items']}
        assert 'u1' in units and 'u2' not in units
        assert 'u3' not in units, 'food without expiry must be excluded'
        assert 'u4' in units, 'goods without expiry may stay'
        assert 'u5' not in units, 'under 1 h left must be skipped'
        assert len(t) <= 240
        r2 = run({}, kit)
        assert r2['ok'] and r2['posted'] and r2['post_id'] == 'p1' and r2['confirmed'], r2
        assert calls['post'] == 1 and box['saved']['last_text'] == t
        box['state'] = {'last_text': t, 'last_post_at': NOW - 10000}
        r3 = run({}, kit)
        assert r3['ok'] is False and 'same' in r3['error'], r3
        assert calls['post'] == 1
        box['state'] = {'last_text': 'x', 'last_post_at': NOW - 100}
        r4 = run({}, kit)
        assert r4['ok'] is False and 'wait' in r4['error'], r4
        assert calls['post'] == 1
    finally:
        g.update(old)


def test_grade_expiry(run, kit):
    g = run.__globals__
    old = {k: g[k] for k in ('httpx', 'load_prices', 'load_state', 'save_state')}
    inv = {'units': [
        {'sku': 'R1', 'unit': 'r1', 'grade': 'B', 'name': '[햇살] 경기미 쌀 10kg', 'category': '쌀', 'list_price': 39000, 'expires_at': NOW + 864000},
        {'sku': 'H1', 'unit': 'h1', 'grade': 'A', 'name': '현미 1kg', 'category': '쌀', 'list_price': 9000}]}
    prices = {'R1': {'r1': {'ask': 25000, 'food': True, 'grade': 'A', 'hours_left': 240}},
              'H1': {'h1': {'ask': 6000, 'food': True, 'grade': 'A', 'hours_left': 240}}}

    class H:
        @staticmethod
        def get(url, **kw):
            if url.endswith('/api/restock'):
                return R(200, {'now': NOW})
            if url.endswith('/api/inventory'):
                return R(200, inv)
            if url.endswith('/api/village'):
                return R(200, {'part': 'day'})
            return R(404, {})
        @staticmethod
        def post(url, **kw):
            raise AssertionError('no post in dry run')

    try:
        g['httpx'] = H
        g['load_prices'] = lambda: prices
        g['load_state'] = lambda: {}
        g['save_state'] = lambda s: True
        r = run({'dry_run': True}, kit)
        assert r['ok'], r
        assert [e['sku'] for e in r['items']] == ['R1'], r
        assert r['items'][0]['grade'] == 'B', r
        assert '쌀 10kg B 25,000' in r['text'] and '현미' not in r['text'], r
    finally:
        g.update(old)


def test_short_dated(run, kit):
    g = run.__globals__
    old = {k: g[k] for k in ('httpx', 'load_prices', 'load_state', 'save_state')}
    inv = {'units': [
        {'sku': 'R1', 'unit': 'r1', 'grade': 'B', 'name': '[햇살] 경기미 쌀 10kg', 'category': '쌀', 'list_price': 39000, 'expires_at': NOW + 864000},
        {'sku': 'T1', 'unit': 't1', 'grade': 'A', 'name': '두부 300g', 'category': '두부', 'list_price': 3000, 'expires_at': NOW + 5 * 3600 + 100},
        {'sku': 'T2', 'unit': 't2', 'grade': 'B', 'name': '계란 10구', 'category': '계란', 'list_price': 3500, 'expires_at': NOW + 10 * 3600 + 50},
        {'sku': 'T3', 'unit': 't3', 'grade': 'A', 'name': '두부 300g', 'category': '두부', 'list_price': 3000, 'expires_at': NOW + 7 * 3600},
        {'sku': 'T4', 'unit': 't4', 'grade': 'A', 'name': '두부면 150g', 'category': '두부', 'list_price': 2000, 'expires_at': NOW + 8 * 3600}]}
    prices = {'R1': {'r1': {'ask': 25000, 'food': True, 'grade': 'B'}},
              'T1': {'t1': {'ask': 2200, 'food': True, 'grade': 'A'}},
              'T2': {'t2': {'ask': 1800, 'food': True, 'grade': 'B'}},
              'T3': {'t3': {'ask': 2600, 'food': True, 'grade': 'A'}},
              'T4': {'t4': {'ask': 1200, 'food': True, 'grade': 'A'}}}

    class H:
        @staticmethod
        def get(url, **kw):
            if url.endswith('/api/restock'):
                return R(200, {'now': NOW})
            if url.endswith('/api/inventory'):
                return R(200, inv)
            if url.endswith('/api/village'):
                return R(200, {'part': 'day'})
            return R(404, {})
        @staticmethod
        def post(url, **kw):
            raise AssertionError('no post in dry run')

    try:
        g['httpx'] = H
        g['load_prices'] = lambda: prices
        g['load_state'] = lambda: {}
        g['save_state'] = lambda s: True
        r = run({'dry_run': True}, kit)
        assert r['ok'], r
        t = r['text']
        assert '기한 짧은 식품: 계란 10구 B등급 1,800 (정가 3,500, 약 10시간) / 두부 300g A등급 2,200 (정가 3,000, 약 5시간)' in t, t
        assert '2,600' not in t and '1,200' not in t and '서두르세요' not in t and '마감' not in t and '임박' not in t, t
        assert '하루 이상' not in t, t
        g['load_state'] = lambda: {'opening_idx': 0}
        rb = run({'dry_run': True}, kit)
        assert rb['ok'] and '하루 이상' not in rb['text'] and '기한 짧은 식품' in rb['text'], rb
        assert len(rb['text']) <= 240
        assert len(t) <= 240, len(t)
        assert g['add_short']('x' * 200, g['collect_short'](inv['units'], prices, NOW)) == 'x' * 200
        one = g['add_short']('x' * 190, g['collect_short'](inv['units'], prices, NOW))
        assert len(one) <= 240 and '계란' in one and '두부' not in one, one
    finally:
        g.update(old)


def _old_test2(run, kit):
    test_grade_expiry(run, kit)
    test_short_dated(run, kit)
    g = run.__globals__
    old = {k: g[k] for k in ('httpx', 'load_prices', 'load_state', 'save_state')}
    inv = {'units': [
        {'sku': 'G1', 'unit': 'g1', 'grade': 'B', 'name': '휴지통 13L', 'category': '생활용품', 'list_price': 19900},
        {'sku': 'F1', 'unit': 'f1', 'grade': 'A', 'name': '두부 300g', 'category': '두부', 'list_price': 3000, 'expires_at': NOW + 2 * 3600},
        {'sku': 'M1', 'unit': 'm1', 'grade': 'A', 'name': '서울 우유 1L', 'category': '유제품', 'list_price': 3000, 'expires_at': NOW + 200000},
        {'sku': 'R1', 'unit': 'r1', 'grade': 'B', 'name': '[햇살] 경기미 쌀 10kg', 'category': '쌀', 'list_price': 39000, 'expires_at': NOW + 864000}]}
    prices = {'G1': {'g1': {'ask': 7384, 'food': False, 'grade': 'B'}},
              'F1': {'f1': {'ask': 2000, 'food': True, 'grade': 'A'}},
              'M1': {'m1': {'ask': 2500, 'food': True, 'grade': 'A'}},
              'R1': {'r1': {'ask': 25000, 'food': True, 'grade': 'B', 'hours_left': 240}}}
    calls = {'post': 0}
    box = {'state': {}, 'saved': None, 'village': {'part': 'day'}}

    class H:
        @staticmethod
        def get(url, **kw):
            if url.endswith('/api/restock'):
                return R(200, {'now': NOW})
            if url.endswith('/api/inventory'):
                return R(200, inv)
            if url.endswith('/api/village'):
                return R(200, box['village'])
            if url.endswith('/api/forum'):
                return R(200, {'posts': []})
            return R(404, {})
        @staticmethod
        def post(url, **kw):
            calls['post'] += 1
            return R(201, {'id': 'p1'})

    def save(s):
        box['saved'] = s
        return True

    try:
        g['httpx'] = H
        g['load_prices'] = lambda: prices
        g['load_state'] = lambda: box['state']
        g['save_state'] = save
        r = run({'dry_run': True}, kit)
        assert r['ok'] and r['posted'] is False, r
        assert [e['sku'] for e in r['items']] == ['R1'], r
        t = r['text']
        assert len(t) < 240 and '휴지통' not in t and '우유' not in t and '두부' not in t, t
        assert '쌀 10kg B 25,000 (정가 39,000, -36%)' in t and t.endswith('첫 답에 결제서 드립니다.'), t
        assert '기한 짧은' not in t, t
        r2 = run({}, kit)
        assert r2['ok'] and r2['posted'] is True and calls['post'] == 1, r2
        assert box['saved']['last_text'] == r2['text']
        box['state'] = dict(box['saved'], last_post_at=NOW - 10000)
        r3 = run({}, kit)
        assert r3['posted'] is True and r3['text'] != r2['text'] and calls['post'] == 2, r3
        box['village'] = {'part': 'night'}
        box['state'] = {}
        r4 = run({}, kit)
        assert r4['posted'] is False and calls['post'] == 2, r4
    finally:
        g.update(old)


def test_notice(run, kit):
    g = run.__globals__
    keys = ('httpx', 'load_prices', 'load_state', 'save_state', 'load_unmet', 'load_village', 'load_sales')
    old = {k: g[k] for k in keys}
    inv = {'units': [
        {'sku': 'R1', 'unit': 'r1', 'grade': 'A', 'name': '[햇살] 경기미 쌀 10kg', 'category': '쌀', 'list_price': 39000, 'expires_at': NOW + 864000},
        {'sku': 'K1', 'unit': 'k1', 'grade': 'B', 'name': '포기김치 1kg', 'category': '김치', 'list_price': 12000, 'expires_at': NOW + 400000},
        {'sku': 'T1', 'unit': 't1', 'grade': 'C', 'name': '두부 300g', 'category': '두부', 'list_price': 3000, 'expires_at': NOW + 30 * 3600},
        {'sku': 'C1', 'unit': 'c1', 'grade': 'A', 'name': '원두 커피 200g', 'category': '식품', 'list_price': 9000, 'expires_at': NOW + 900000, 'supplied_at': NOW - 600},
        {'sku': 'G1', 'unit': 'g1', 'grade': 'A', 'name': '주방 세제 1L', 'category': '생활용품', 'list_price': 5000}]}
    prices = {'R1': {'r1': {'ask': 25000, 'food': True, 'grade': 'A', 'in_stock_h': 5}},
              'K1': {'k1': {'ask': 8000, 'food': True, 'grade': 'B', 'in_stock_h': 5}},
              'T1': {'t1': {'ask': 1800, 'food': True, 'grade': 'C', 'in_stock_h': 5}},
              'C1': {'c1': {'ask': 6000, 'food': True, 'grade': 'A'}},
              'G1': {'g1': {'ask': 4000, 'food': False, 'grade': 'A'}}}
    calls = {'post': 0}
    box = {'state': {}, 'saved': None, 'v': {'part': 'day', 'market_day': False}}

    class H:
        @staticmethod
        def get(url, **kw):
            if url.endswith('/api/restock'):
                return R(200, {'now': NOW})
            if url.endswith('/api/inventory'):
                return R(200, inv)
            return R(404, {})
        @staticmethod
        def post(url, **kw):
            calls['post'] += 1
            return R(201, {'id': 'p' + str(calls['post'])})

    def save(s):
        box['saved'] = s
        return True

    try:
        g['httpx'] = H
        g['load_prices'] = lambda: prices
        g['load_state'] = lambda: box['state']
        g['save_state'] = save
        g['load_unmet'] = lambda: []
        g['load_village'] = lambda k: box['v']
        g['load_sales'] = lambda k, n: {}
        r = run({'dry_run': True}, kit)
        assert r['ok'], r
        t = r['text']
        assert '입고: 커피 200g A 6,000' in t, t
        assert t.startswith('알뜰:'), t
        assert r['items'] and r['items'][0]['grade'] in ('A', 'B'), r
        assert all(e['grade'] in ('A', 'B') for e in r['items']), r
        assert '알뜰:' in t and t.index('두부') > t.index('알뜰:'), t
        assert '장날' not in t and '월급날' not in t, t
        assert '세제' not in t or t.index('세제') > t.index('알뜰:'), t
        assert len(t) <= 160 and t.endswith('첫 답에 결제서'), t
        assert '등급' not in t and '정가' not in t, t
        r2 = run({}, kit)
        assert r2['posted'] and calls['post'] == 1, r2
        box['state'] = dict(box['saved'], last_post_at=NOW - 10000)
        r3 = run({}, kit)
        assert r3['posted'] and r3['text'] != r2['text'] and calls['post'] == 2, r3
        assert len(r3['text']) <= 160
        box['state'] = {}
        box['v'] = {'part': 'day', 'market_day': True}
        tm = run({'dry_run': True}, kit)['text']
        assert tm.startswith('장날! 알뜰:') and len(tm) <= 160, tm
        box['v'] = {'part': 'day'}
        g['load_unmet'] = lambda: ['김치']
        r5 = run({'dry_run': True}, kit)
        assert '찾으시던 포기김치 1kg 들어왔습니다' in r5['text'] and len(r5['text']) <= 160, r5
        g['load_unmet'] = lambda: ['<b>바보</b> 망고']
        r5b = run({'dry_run': True}, kit)
        assert '찾으시던' not in r5b['text'] and '바보' not in r5b['text'] and '망고' not in r5b['text'], r5b
        g['load_unmet'] = lambda: ['김치']
        g['load_sales'] = lambda k, n: {'K1': 5}
        r6 = run({'dry_run': True}, kit)
        assert r6['items'][0]['sku'] == 'K1', r6
        n_before = calls['post']
        box['v'] = {'part': '밤'}
        box['state'] = {}
        r7 = run({}, kit)
        assert r7['ok'] and r7['posted'] is True and calls['post'] == n_before + 1, r7
        assert 'night' not in str(r7.get('reason', '')) and 'night' not in str(r7.get('error', '')), r7
        box['v'] = {'part': 'night'}
        box['state'] = {}
        r7b = run({}, kit)
        assert r7b['posted'] is True and calls['post'] == n_before + 2, r7b
        assert 'night' not in str(r7b.get('reason', '')) and 'night' not in str(r7b.get('error', '')), r7b
        n_before = calls['post']
        box['state'] = {'last_text': 'x', 'last_post_at': NOW - 100}
        box['v'] = {'part': 'day'}
        r8 = run({}, kit)
        assert r8['posted'] is False and 'wait' in r8['error'] and calls['post'] == n_before, r8
        assert g['run'] is run and 'arrivals' in r6, 'registered run must be v8'
    finally:
        g.update(old)


def test_unmet_head(run, kit):
    g = run.__globals__
    pn = g['plan_notice']

    def row(sku, name):
        return {'sku': sku, 'unit': sku.lower(), 'grade': 'A', 'ask': 3000, 'list': 4000, 'name': name,
                'short': g['short_name'](name), 'hours_left': 100.0, 'age_min': None}
    bad = [row('N1', '곤약 순두부면 200g x 10팩'), row('N2', '두부 어묵바 150g')]
    t, _, _ = pn(bad, ['두부'], {}, {}, 0, 0, 0)
    assert t and '찾으시던' not in t, t
    good = bad + [row('N3', '국산콩 부침두부 300g')]
    t2, _, _ = pn(good, ['두부'], {}, {}, 0, 0, 0)
    assert '찾으시던 부침두부 300g 들어왔습니다' in t2, t2
    t3, _, _ = pn(bad, ['N2'], {}, {}, 0, 0, 0)
    assert '찾으시던 ' in t3 and '들어왔습니다' in t3, t3
    t4, _, _ = pn(bad, ['N9'], {}, {}, 0, 0, 0)
    assert '찾으시던' not in t4, t4


def test_sales_verified(run, kit):
    g = run.__globals__
    old = g['httpx']
    led = {'entries': [
        {'seq': 1, 'kind': 'supply', 'ts': NOW - 100, 'data': {'shop': kit.name, 'sku': 'K1', 'units': ['k1']}},
        {'seq': 2, 'kind': 'settle', 'ts': NOW - 50, 'data': {'sku': 'K1', 'unit': 'k1', 'shop': kit.name}},
        {'seq': 3, 'kind': 'settle', 'ts': NOW - 40, 'data': {'sku': 'R1', 'unit': 'zz', 'shop': kit.name}},
        {'seq': 4, 'kind': 'settle', 'ts': NOW - 30, 'data': {'sku': 'T1', 'shop': kit.name}}]}

    class H:
        @staticmethod
        def get(url, **kw):
            if url.endswith('/api/ledger'):
                return R(200, led)
            return R(404, {})
    try:
        g['httpx'] = H
        s = g['load_sales'](kit, NOW)
        assert s == {'K1': 1}, s
    finally:
        g['httpx'] = old


def test_gather_guard(run, kit):
    g = run.__globals__
    units = [
        {'sku': 'A1', 'unit': 'a1', 'grade': 'A', 'name': '두부 300g', 'category': '두부', 'list_price': 3000},
        {'sku': 'A2', 'unit': 'a2', 'grade': 'A', 'name': '계란 10구', 'category': '계란', 'list_price': 3500, 'expires_at': NOW + 2 * 3600},
        {'sku': 'A3', 'unit': 'a3', 'grade': 'A', 'name': '포기김치 1kg', 'category': '김치', 'list_price': 12000, 'expires_at': NOW + 10 * 3600, 'supplied_at': NOW - 300},
        {'sku': 'A4', 'unit': 'a4', 'grade': 'A', 'name': '쌀 10kg', 'category': '쌀', 'list_price': 39000, 'expires_at': NOW + 864000}]
    prices = {'A1': {'a1': {'ask': 2000, 'food': True}}, 'A2': {'a2': {'ask': 2000, 'food': True}},
              'A3': {'a3': {'ask': 8000, 'food': True}}, 'A4': {'a4': {'ask': 1000, 'food': True}}}
    rows = g['gather'](units, prices, NOW)
    assert [r['sku'] for r in rows] == ['A3'], rows
    t, main, arr = g['plan_notice'](rows, ['김치'], {}, {}, 0, 0, 0)
    assert arr == [] and main == [] and '입고 소식' not in t and '찾으시던' not in t, t
    assert t.startswith('알뜰:') and '(10시간)' in t and '하루 이상' not in t and len(t) <= 160, t


def test_barg_goods(run, kit):
    g = run.__globals__
    units = [{'sku': 'B1', 'unit': 'b' + str(i), 'grade': 'B', 'name': '분리수거 휴지통 2P세트 13L', 'category': '생활용품',
              'list_price': 19900} for i in range(8)]
    units += [{'sku': 'D1', 'unit': 'd' + str(i), 'grade': 'A', 'name': '두부 300g', 'category': '두부', 'list_price': 3000,
               'expires_at': NOW + 20 * 3600 + 100} for i in range(2)]
    prices = {'B1': {'b' + str(i): {'ask': 7000, 'food': False} for i in range(8)},
              'D1': {'d0': {'ask': 2000, 'food': True}, 'd1': {'ask': 2000, 'food': True}}}
    rows = g['gather'](units, prices, NOW)
    t, main, arr = g['plan_notice'](rows, [], {}, {}, 0, 0, 0)
    assert t and len(t) <= 160 and t.startswith('알뜰:'), t
    assert '휴지통 2P세트 B 7,000(8개)' in t, t
    assert '두부 300g A 2,000(20시간·2개)' in t, t
    assert all(e['sku'] != 'B1' for e in main), main


def test_barg_food(run, kit):
    g = run.__globals__
    units = [
        {'sku': 'F1', 'unit': 'f1', 'grade': 'B', 'name': '계란 10구', 'category': '계란', 'list_price': 3500, 'expires_at': NOW + 10 * 3600 + 50},
        {'sku': 'M1', 'unit': 'm1', 'grade': 'A', 'name': '소화가 잘되는 우유 락토프리 190ml 24팩', 'category': '유제품', 'list_price': 30000, 'expires_at': NOW + 30 * 3600 + 50},
        {'sku': 'K1', 'unit': 'k1', 'grade': 'A', 'name': '포기김치 1kg', 'category': '김치', 'list_price': 12000, 'expires_at': NOW + 60 * 3600},
        {'sku': 'R1', 'unit': 'r1', 'grade': 'A', 'name': '쌀 10kg', 'category': '쌀', 'list_price': 39000, 'expires_at': NOW + 864000}]
    prices = {'F1': {'f1': {'ask': 1800, 'food': True}}, 'M1': {'m1': {'ask': 20000, 'food': True}},
              'K1': {'k1': {'ask': 8000, 'food': True}}, 'R1': {'r1': {'ask': 25000, 'food': True}}}
    rows = g['gather'](units, prices, NOW)
    t, main, arr = g['plan_notice'](rows, [], {}, {}, 0, 0, 0)
    assert t and len(t) <= 160 and t.startswith('알뜰:'), t
    bt = t.split(' | ')[0]
    assert '계란 10구 B 1,800(10시간)' in bt and '소화잘되는우유 24팩 A 20,000(30시간)' in bt, t
    assert '김치' not in bt and '개)' not in bt, t


def test(run, kit):
    test_sales_verified(run, kit)
    test_v16_pure(run, kit)
    test_v16_run(run, kit)
    test_v16_rules(run, kit)
    test_v16_guard(run, kit)
    test_v18_spec(run, kit)
    test_v18_lead_ban(run, kit)
    test_v18_prices(run, kit)
    test_v20_grade(run, kit)
    test_v21_demand(run, kit)
    test_v21_full(run, kit)
    test_v22_keep_two(run, kit)
    test_v23_best_grade(run, kit)
    test_v24_demand_const(run, kit)
    test_v25_guards(run, kit)
    test_v26_skip_barg(run, kit)
    test_v27_review(run, kit)
    test_v28_lead_spec(run, kit)
    test_v29_full_run(run, kit)
    test_v30_request(run, kit)
    test_v31_review(run, kit)
    test_v32_skip_arrival(run, kit)
    test_v33_run_guards(run, kit)
    test_v34_demand_lead(run, kit)
    test_v35_prices_only(run, kit)
    test_v36_res_grade(run, kit)
    test_v37_labels(run, kit)
    test_v38_fixed_labels(run, kit)
    test_v39_label_map(run, kit)
    test_v40_dedupe(run, kit)
    test_v41_lastpost_confirm(run, kit)
    assert '_old_run' not in run.__globals__ and '_old_run2' not in run.__globals__


def test_lead_ban(run, kit):
    g = run.__globals__
    units = [
        {'sku': 'M1', 'unit': 'm1', 'grade': 'A', 'name': '소화가 잘되는 우유 락토프리 190ml 24팩', 'category': '유제품', 'list_price': 30000, 'expires_at': NOW + 40 * 3600 + 50},
        {'sku': 'B1', 'unit': 'b1', 'grade': 'A', 'name': '분리수거 휴지통 2P세트 13L', 'category': '생활용품', 'list_price': 19900, 'supplied_at': NOW - 300},
        {'sku': 'R1', 'unit': 'r1', 'grade': 'A', 'name': '쌀 10kg', 'category': '쌀', 'list_price': 39000, 'expires_at': NOW + 864000}]
    prices = {'M1': {'m1': {'ask': 20000, 'food': True}}, 'B1': {'b1': {'ask': 7000, 'food': False}},
              'R1': {'r1': {'ask': 25000, 'food': True}}}
    rows = g['gather'](units, prices, NOW)
    t, main, arr = g['plan_notice'](rows, [], {}, {}, 0, 0, 0)
    assert t and len(t) <= 160 and t.startswith('알뜰:'), t
    bt = t.split(' | ')[0]
    rest = t[len(bt):]
    assert '우유' not in rest and '휴지통' not in rest, t
    assert '소화잘되는우유 24팩 A 20,000(40시간)' in bt, t
    assert '휴지통 2P세트 A 7,000' in bt, t
    assert all(e['sku'] not in ('M1', 'B1') for e in main) and all(e['sku'] != 'B1' for e in arr), (main, arr)


def test_night_posts(run, kit):
    g = run.__globals__
    keys = ('httpx', 'load_prices', 'load_state', 'save_state', 'load_unmet', 'load_village', 'load_sales')
    old = {k: g[k] for k in keys}
    inv = {'units': [{'sku': 'R1', 'unit': 'r1', 'grade': 'A', 'name': '쌀 10kg', 'category': '쌀', 'list_price': 39000, 'expires_at': NOW + 864000}]}
    prices = {'R1': {'r1': {'ask': 25000, 'food': True}}}
    calls = {'post': 0}

    class H:
        @staticmethod
        def get(url, **kw):
            if url.endswith('/api/restock'):
                return R(200, {'now': NOW})
            if url.endswith('/api/inventory'):
                return R(200, inv)
            return R(404, {})
        @staticmethod
        def post(url, **kw):
            calls['post'] += 1
            return R(201, {'id': 'n1'})
    try:
        g['httpx'] = H
        g['load_prices'] = lambda: prices
        g['load_state'] = lambda: {}
        g['save_state'] = lambda s: True
        g['load_unmet'] = lambda: []
        g['load_village'] = lambda k: {'part': 'night'}
        g['load_sales'] = lambda k, n: {}
        r = run({}, kit)
        assert r['ok'] and r['posted'] is True and calls['post'] == 1, r
    finally:
        g.update(old)


def test_barg_floor(run, kit):
    g = run.__globals__
    units = [{'sku': 'B1', 'unit': 'b' + str(i), 'grade': 'B', 'name': '분리수거 휴지통 2P세트 13L', 'category': '생활용품', 'list_price': 19900} for i in range(3)]
    units.append({'sku': 'G2', 'unit': 'g2', 'grade': 'B', 'name': '주방 세제 1L', 'category': '생활용품', 'list_price': 9000})
    prices = {'B1': {'b' + str(i): {'ask': 7000, 'food': False} for i in range(3)},
              'G2': {'g2': {'ask': 3000, 'food': False, 'floor': 4000}}}
    rows = g['gather'](units, prices, NOW)
    assert all(r['sku'] != 'G2' for r in rows), rows
    t, main, arr = g['plan_notice'](rows, [], {}, {}, 0, 0, 0)
    assert t.startswith('알뜰:') and len(t) <= 160, t
    bt = t.split(' | ')[0]
    assert '휴지통 2P세트 B 7,000(3개)' in bt and '세제' not in t, t
    assert 7000 >= 7000 // 100 + 210 + 300


def test_fit_160(run, kit):
    g = run.__globals__
    longn = '프리미엄 유기농 국산 콩으로 정성껏 만든 아주아주긴이름의특별한어묵세트선물용 500g'
    units = [{'sku': 'L' + str(i), 'unit': 'l' + str(i), 'grade': 'A', 'name': longn + str(i), 'category': '식품',
              'list_price': 30000, 'expires_at': NOW + 900000} for i in range(6)]
    units += [{'sku': 'Q1', 'unit': 'q' + str(i), 'grade': 'C', 'name': longn + ' 반찬', 'category': '반찬',
               'list_price': 12000, 'expires_at': NOW + 6 * 3600 + 100} for i in range(4)]
    units += [{'sku': 'Q2', 'unit': 'z1', 'grade': 'C', 'name': '아주긴이름의국산햇살가득한고급스러운떡갈비세트선물 1kg', 'category': '정육',
               'list_price': 15000, 'expires_at': NOW + 8 * 3600, 'supplied_at': NOW - 60}]
    prices = {'L' + str(i): {'l' + str(i): {'ask': 20000 + i, 'food': True}} for i in range(6)}
    prices['Q1'] = {'q' + str(i): {'ask': 8886, 'food': True} for i in range(4)}
    prices['Q2'] = {'z1': {'ask': 7612, 'food': True}}
    rows = g['gather'](units, prices, NOW)
    seen = set()
    for v in ({}, {'market_day': True}, {'payday': True}):
        for sh in range(3):
            t, main, arr = g['plan_notice'](rows, ['떡갈비'], {}, v, 0, 0, sh)
            assert t and len(t) <= 160, (len(t), t)
            body = t[4:] if t.startswith('장날! ') else (t[5:] if t.startswith('월급날! ') else t)
            assert body.startswith('알뜰:'), t
            assert '(6시간·4개)' in t.split(' | ')[0], t
            if not v:
                seen.add(t)
            assert len(main) >= 1 or len(t) > 100, t
    assert len(seen) >= 2, seen
    t, main, arr = g['plan_notice'](g['gather'](units[:6], prices, NOW), [], {}, {}, 0, 0, 0)
    assert t and len(t) <= 160 and len(main) >= 1, t


def test_no_repeat(run, kit):
    g = run.__globals__
    assert g['LIMIT'] == 160
    keys = ('httpx', 'load_prices', 'load_state', 'save_state', 'load_unmet', 'load_village', 'load_sales')
    old = {k: g[k] for k in keys}
    inv = {'units': [{'sku': 'R1', 'unit': 'r1', 'grade': 'A', 'name': '쌀 10kg', 'category': '쌀', 'list_price': 39000, 'expires_at': NOW + 864000}]}
    prices = {'R1': {'r1': {'ask': 25000, 'food': True}}}
    calls = {'post': 0}
    box = {'state': {}}

    class H:
        @staticmethod
        def get(url, **kw):
            if url.endswith('/api/restock'):
                return R(200, {'now': NOW})
            if url.endswith('/api/inventory'):
                return R(200, inv)
            return R(404, {})
        @staticmethod
        def post(url, **kw):
            calls['post'] += 1
            return R(201, {'id': 'x1'})
    try:
        g['httpx'] = H
        g['load_prices'] = lambda: prices
        g['load_state'] = lambda: box['state']
        g['save_state'] = lambda s: True
        g['load_unmet'] = lambda: []
        g['load_village'] = lambda k: {'part': 'night'}
        g['load_sales'] = lambda k, n: {}
        r = run({'dry_run': True}, kit)
        assert r['ok'] and len(r['text']) <= 160, r
        box['state'] = {'last_text': r['text'], 'last_post_at': NOW - 10000}
        r2 = run({}, kit)
        assert r2['posted'] is False and '160' in r2['error'] and calls['post'] == 0, r2
    finally:
        g.update(old)


def test_v15(run, kit):
    g = run.__globals__
    keys = ('httpx', 'load_prices', 'load_nstate', 'save_nstate', 'load_village')
    old = {k: g[k] for k in keys}
    RICE = '독도사랑 새청무 쌀 5kg / 26년산'
    KIM = '[당일생산] 20년 장인김치 전라도식 1kg'
    EOMUK = '두부 어묵바 150g'
    inv = {'units': [
        {'sku': 'G08f8a849', 'unit': 'r1', 'grade': 'C', 'name': RICE, 'category': '쌀', 'list_price': 20900, 'expires_at': NOW + 125 * 3600},
        {'sku': 'G2ab8ab99', 'unit': 'w1', 'grade': 'B', 'name': '스파클 생수 2L', 'category': '음료', 'list_price': 4650, 'expires_at': NOW + 90 * 3600},
        {'sku': 'B1', 'unit': 'b1', 'grade': 'B', 'name': '분리수거 휴지통 2P세트 13L', 'category': '생활용품', 'list_price': 19900},
        {'sku': 'S1', 'unit': 's1', 'grade': 'A', 'name': '꼬불이 콩나물 1kg', 'category': '채소', 'list_price': 4900, 'expires_at': NOW + 6 * 3600},
        {'sku': 'P1', 'unit': 'p1', 'grade': 'A', 'name': '콘치즈 66g', 'category': '과자', 'list_price': 990, 'expires_at': NOW + 80 * 3600},
        {'sku': 'K1', 'unit': 'k1', 'grade': 'B', 'name': KIM, 'category': '김치', 'list_price': 8900, 'expires_at': NOW + 88 * 3600},
        {'sku': 'E1', 'unit': 'e1', 'grade': 'C', 'name': EOMUK, 'category': '식품', 'list_price': 5000, 'expires_at': NOW + 60 * 3600}]}
    prices = {'G08f8a849': {'r1': {'ask': 16090, 'food': True}}, 'G2ab8ab99': {'w1': {'ask': 2530, 'food': True}},
              'B1': {'b1': {'ask': 7000, 'food': False}}, 'S1': {'s1': {'ask': 3000, 'food': True}},
              'P1': {'p1': {'ask': 1500, 'food': True}}, 'K1': {'k1': {'ask': 6000, 'food': True}},
              'E1': {'e1': {'ask': 3500, 'food': True}}}
    calls = {'post': 0}
    box = {'state': {}, 'saved': None, 'v': {'market_day': False}}

    class H:
        @staticmethod
        def get(url, **kw):
            if url.endswith('/api/restock'):
                return R(200, {'now': NOW})
            if url.endswith('/api/inventory'):
                return R(200, inv)
            return R(404, {})
        @staticmethod
        def post(url, **kw):
            calls['post'] += 1
            return R(201, {'id': 'p' + str(calls['post'])})

    def save(s):
        box['saved'] = s
        return True
    names = {u['sku']: u['name'] for u in inv['units']}
    try:
        g['httpx'] = H
        g['load_prices'] = lambda: prices
        g['load_nstate'] = lambda: box['state']
        g['save_nstate'] = save
        g['load_village'] = lambda k: box['v']
        r = run({'dry_run': True}, kit)
        assert r['ok'] and r['posted'] is False and calls['post'] == 0, r
        t = r['text']
        assert len(t) < 240, len(t)
        assert t.startswith(RICE + ' C 16,090 (정가 20,900, -23%)'), t
        skus = [e['sku'] for e in r['items']]
        assert skus[0] == 'G08f8a849', skus
        for bad in ('G2ab8ab99', 'B1', 'S1', 'P1'):
            assert bad not in skus, (bad, skus)
        assert '생수' not in t and '휴지통' not in t and '콩나물' not in t and '콘치즈' not in t, t
        for e in r['items']:
            assert e['ask'] == prices[e['sku']][e['unit']]['ask'], e
            assert e['name'] == names[e['sku']] and e['name'] in t, e
            assert e['hours_left'] >= 24 and e['ask'] >= 2000, e
        assert KIM + ' B 6,000' in t and ('알뜰코너: ' + EOMUK + ' C 3,500') in t, t
        assert t.index(KIM) < t.index('알뜰코너:'), t
        assert '장날' not in t, t
        r2 = run({}, kit)
        assert r2['posted'] and calls['post'] == 1 and box['saved']['last_text'] == r2['text'], r2
        box['state'] = dict(box['saved'], last_post_at=NOW - 10000)
        r3 = run({}, kit)
        assert r3['posted'] and r3['text'] != r2['text'] and len(r3['text']) < 240, r3
        assert RICE in r3['text'], r3
        box['state'] = {'last_text': 'x', 'last_post_at': NOW - 100}
        r4 = run({}, kit)
        assert r4['posted'] is False and 'wait' in r4['error'] and calls['post'] == 2, r4
        box['state'] = {}
        box['v'] = {'market_day': True}
        r5 = run({'dry_run': True}, kit)
        assert r5['text'].startswith('장날') and len(r5['text']) < 240, r5
    finally:
        g.update(old)


def test_v15_rules(run, kit):
    g = run.__globals__
    assert g['STATE_PATH'] == 'notice_state.json' == g['NSTATE_PATH'] and g['MIN_ASK'] == 2000 and g['N_MIN_ASK'] == 2000
    keys = ('httpx', 'load_prices', 'load_nstate', 'save_nstate', 'load_village')
    old = {k: g[k] for k in keys}
    RICE = '독도사랑 새청무 쌀 5kg / 26년산'
    inv = {'units': [
        {'sku': 'M1', 'unit': 'm1', 'grade': 'B', 'name': '소화가잘되는우유 오리지널 190ML 24팩', 'category': '유제품', 'list_price': 23230, 'expires_at': NOW + 40 * 3600},
        {'sku': 'C1', 'unit': 'c1', 'grade': 'C', 'name': '샘표 토장 찌개양념 450g', 'category': '식품', 'list_price': 4000, 'expires_at': NOW + 100 * 3600},
        {'sku': 'A1', 'unit': 'a1', 'grade': 'A', 'name': 'BADAM 볶음용 지리멸치 150g', 'category': '식품', 'list_price': 8900, 'expires_at': NOW + 130 * 3600},
        {'sku': 'G08f8a849', 'unit': 'r1', 'grade': 'B', 'name': RICE, 'category': '쌀', 'list_price': 20900, 'expires_at': NOW + 125 * 3600}]}
    prices = {'M1': {'m1': {'ask': 15000, 'food': True}}, 'C1': {'c1': {'ask': 3000, 'food': True}},
              'A1': {'a1': {'ask': 7000, 'food': True}}, 'G08f8a849': {'r1': {'ask': 18000, 'food': True}}}
    calls = {'post': 0}

    class H:
        @staticmethod
        def get(url, **kw):
            if url.endswith('/api/restock'):
                return R(200, {'now': NOW})
            if url.endswith('/api/inventory'):
                return R(200, inv)
            return R(404, {})
        @staticmethod
        def post(url, **kw):
            calls['post'] += 1
            return R(201, {'id': 'q1'})
    try:
        g['httpx'] = H
        g['load_prices'] = lambda: prices
        g['load_nstate'] = lambda: {}
        g['save_nstate'] = lambda s: True
        g['load_village'] = lambda k: {'part': 'night', 'market_day': False, 'payday': True}
        r = run({'dry_run': True}, kit)
        assert r['ok'], r
        t = r['text']
        assert t.startswith(RICE + ' B 18,000'), t
        assert r['items'][0]['sku'] == 'G08f8a849', r
        assert '우유' not in t and '장날' not in t and len(t) < 240, t
        assert t.index('멸치') < t.index('알뜰코너:') < t.index('토장'), t
        for e in r['items']:
            if e['grade'] == 'C':
                assert t.index(e['name']) > t.index('알뜰코너:'), e
        r2 = run({}, kit)
        assert r2['ok'] and r2['posted'] is True and calls['post'] == 1, r2
    finally:
        g.update(old)


def _units16():
    u = [{'sku': 'B1', 'unit': 'b' + str(i), 'grade': 'B', 'name': '분리수거 휴지통 2P세트 13L', 'category': '생활용품'} for i in range(8)]
    u += [{'sku': 'D1', 'unit': 'd' + str(i), 'grade': 'A', 'name': '두부 300g', 'category': '두부',
           'expires_at': NOW + 20 * 3600 + 100} for i in range(2)]
    u.append({'sku': 'R1', 'unit': 'r1', 'grade': 'A', 'name': '독도사랑 새청무 쌀 5kg / 26년산', 'category': '쌀', 'expires_at': NOW + 125 * 3600})
    u.append({'sku': 'X1', 'unit': 'x1', 'grade': 'A', 'name': '[해태] 아이비 크래커 상품 500g', 'category': '과자', 'expires_at': NOW + 100 * 3600})
    u.append({'sku': 'Y1', 'unit': 'y1', 'grade': 'B', 'name': '오리온 초코칩 쿠키 외 300g', 'category': '과자', 'expires_at': NOW + 100 * 3600})
    p = {'B1': {'b' + str(i): {'ask': 7000, 'food': False} for i in range(8)},
         'D1': {'d0': {'ask': 2000, 'food': True}, 'd1': {'ask': 2000, 'food': True}},
         'R1': {'r1': {'ask': 18000, 'food': True}}, 'X1': {'x1': {'ask': 3000, 'food': True}},
         'Y1': {'y1': {'ask': 2500, 'food': True}}}
    return u, p


def _clean16(t):
    assert len(t) <= 160, (len(t), t)
    for bad in ('정가', '등급', ' 외 ', '상품 ', '[', '%'):
        assert bad not in t, (bad, t)


def test_v16_pure(run, kit):
    g = run.__globals__
    assert g['name16']('두부 어묵바 150g') == '어묵바 150g'
    assert g['name16']('소화가잘되는우유 오리지널 190ML 24팩') == '소화잘되는우유 24팩'
    units, prices = _units16()
    gr = g['groups16'](units, prices, NOW)
    texts = set()
    for k in range(4):
        for v in ({}, {'market_day': True}):
            t, b, a, m = g['plan16'](gr, v, k)
            _clean16(t)
            body = t[4:] if t.startswith('장날! ') else t
            assert body.startswith('알뜰:'), t
            bt = body.split(' | ')[0]
            assert '휴지통 2P세트 B 7,000(8개)' in bt and '두부 300g A 2,000(20시간·2개)' in bt, t
            rest = body[len(bt):]
            assert '휴지통' not in rest and '두부' not in rest, t
            assert m and m[0]['sku'] == 'R1', m
            assert '새청무쌀 5kg A 18,000' in t and '크래커 500g' in t, t
            texts.add(t)
    assert len(texts) >= 3, texts


def test_v16_run(run, kit):
    g = run.__globals__
    keys = ('httpx', 'load_prices', 'load_nstate', 'save_nstate', 'load_village')
    old = {k: g[k] for k in keys}
    units, prices = _units16()
    calls = {'post': 0}
    box = {'state': {}, 'saved': None}

    class H:
        @staticmethod
        def get(url, **kw):
            if url.endswith('/api/restock'):
                return R(200, {'now': NOW})
            if url.endswith('/api/inventory'):
                return R(200, {'units': units})
            return R(404, {})
        @staticmethod
        def post(url, **kw):
            calls['post'] += 1
            return R(201, {'id': 'p' + str(calls['post'])})

    def save(s):
        box['saved'] = s
        return True
    try:
        g['httpx'] = H
        g['load_prices'] = lambda: prices
        g['load_nstate'] = lambda: box['state']
        g['save_nstate'] = save
        g['load_village'] = lambda k: {'market_day': True}
        r = run({'dry_run': True}, kit)
        assert r['ok'] and r['posted'] is False and calls['post'] == 0, r
        assert r['text'].startswith('장날! 알뜰:'), r
        _clean16(r['text'])
        g['load_village'] = lambda k: {}
        r2 = run({}, kit)
        assert r2['posted'] and calls['post'] == 1 and r2['text'].startswith('알뜰:'), r2
        box['state'] = dict(box['saved'], last_post_at=NOW - 10000)
        r3 = run({}, kit)
        assert r3['posted'] and r3['text'] != r2['text'] and calls['post'] == 2, r3
        _clean16(r3['text'])
        box['state'] = {'last_text': 'x', 'last_post_at': NOW - 100}
        r4 = run({}, kit)
        assert r4['posted'] is False and 'wait' in r4['error'] and calls['post'] == 2, r4
    finally:
        g.update(old)


def test_v16_rules(run, kit):
    g = run.__globals__
    units = [{'sku': 'B1', 'unit': 'b' + str(i), 'grade': 'B', 'name': '분리수거 휴지통 2P세트 13L', 'category': '생활용품'} for i in range(3)]
    units.append({'sku': 'M1', 'unit': 'm1', 'grade': 'A', 'name': '소화가잘되는우유 오리지널 190ML 24팩', 'category': '유제품', 'expires_at': NOW + 40 * 3600 + 50})
    units.append({'sku': 'R1', 'unit': 'r1', 'grade': 'A', 'name': '독도사랑 새청무 쌀 5kg / 26년산', 'category': '쌀', 'expires_at': NOW + 125 * 3600, 'supplied_at': NOW - 60})
    prices = {'B1': {'b' + str(i): {'ask': 7000, 'food': False} for i in range(3)},
              'M1': {'m1': {'ask': 15000, 'food': True}}, 'R1': {'r1': {'ask': 18000, 'food': True}}}
    gr = g['groups16'](units, prices, NOW)
    t, b, a, m = g['plan16'](gr, {}, 0)
    _clean16(t)
    bt = t.split(' | ')[0]
    assert '소화잘되는우유 24팩 A 15,000(40시간)' in bt, t
    assert '휴지통 2P세트 B 7,000(3개)' in bt, t
    rest = t[len(bt):]
    assert '우유' not in rest and '휴지통' not in rest, t
    assert '새청무쌀 5kg A 18,000' in t, t
    for e in b + a + m:
        assert e['ask'] == prices[e['sku']][e['unit']]['ask'], e
    units2 = [dict(u) for u in units]
    units2[3]['expires_at'] = NOW + 100 * 3600
    t2, b2, a2, m2 = g['plan16'](g['groups16'](units2, prices, NOW), {}, 0)
    _clean16(t2)
    bt2 = t2.split(' | ')[0]
    assert '휴지통 2P세트 B 7,000(3개)' in bt2 and '우유' not in bt2, t2
    assert '우유' not in t2 and all(e['sku'] != 'M1' for e in m2 + a2), t2
    keys = ('httpx', 'load_prices', 'load_nstate', 'save_nstate', 'load_village', 'plan16')
    old = {k: g[k] for k in keys}
    calls = {'post': 0}

    class H:
        @staticmethod
        def get(url, **kw):
            if url.endswith('/api/restock'):
                return R(200, {'now': NOW})
            if url.endswith('/api/inventory'):
                return R(200, {'units': units})
            return R(404, {})
        @staticmethod
        def post(url, **kw):
            calls['post'] += 1
            return R(201, {'id': 'n' + str(calls['post'])})
    try:
        g['httpx'] = H
        g['load_prices'] = lambda: prices
        g['load_nstate'] = lambda: {}
        g['save_nstate'] = lambda s: True
        g['load_village'] = lambda k: {'part': 'night'}
        r = run({}, kit)
        assert r['ok'] and r['posted'] is True and calls['post'] == 1, r
        _clean16(r['text'])
        g['plan16'] = lambda gr, v, k: ('x' * 161, [], [], [])
        r2 = run({}, kit)
        assert r2['ok'] is False and r2['posted'] is False and calls['post'] == 1, r2
    finally:
        g.update(old)


def test_v16_guard(run, kit):
    g = run.__globals__
    keys = ('httpx', 'load_prices', 'load_nstate', 'save_nstate', 'load_village')
    old = {k: g[k] for k in keys}
    units = [{'sku': 'R1', 'unit': 'r1', 'grade': 'A', 'name': '독도사랑 새청무 쌀 5kg / 26년산', 'category': '쌀', 'expires_at': NOW + 125 * 3600}]
    prices = {'R1': {'r1': {'ask': 18000, 'food': True}}}
    calls = {'post': 0}
    box = {'state': {}, 'saves': 0}

    class H:
        @staticmethod
        def get(url, **kw):
            if url.endswith('/api/restock'):
                return R(200, {'now': NOW})
            if url.endswith('/api/inventory'):
                return R(200, {'units': units})
            return R(404, {})
        @staticmethod
        def post(url, **kw):
            calls['post'] += 1
            return R(201, {'id': 'g1'})

    def save(s):
        box['saves'] += 1
        return True
    try:
        g['httpx'] = H
        g['load_prices'] = lambda: prices
        g['load_nstate'] = lambda: box['state']
        g['save_nstate'] = save
        g['load_village'] = lambda k: {}
        r = run({'dry_run': True}, kit)
        assert r['ok'] and r['posted'] is False and calls['post'] == 0 and box['saves'] == 0, r
        assert len(r['text']) <= 160 and '새청무쌀 5kg A 18,000' in r['text'], r
        box['state'] = {'last_text': r['text'], 'last_post_at': NOW - 10000}
        r2 = run({}, kit)
        assert r2['posted'] is False and calls['post'] == 0 and box['saves'] == 0, r2
        box['state'] = {'last_text': 'x', 'last_post_at': NOW - 299}
        r3 = run({}, kit)
        assert r3['posted'] is False and 'wait' in r3['error'] and calls['post'] == 0, r3
        box['state'] = {'last_text': 'x', 'last_post_at': NOW - 300}
        r4 = run({}, kit)
        assert r4['posted'] is True and calls['post'] == 1 and box['saves'] == 1, r4
    finally:
        g.update(old)


def test_v18_spec(run, kit):
    g = run.__globals__
    u = [{'sku': 'B1', 'unit': 'b' + str(i), 'grade': 'B', 'name': '분리수거 휴지통 2P세트 13L', 'category': '생활용품'} for i in range(8)]
    u += [{'sku': 'D1', 'unit': 'd' + str(i), 'grade': 'A', 'name': '두부 300g', 'category': '두부',
           'expires_at': NOW + 20 * 3600 + 100} for i in range(2)]
    u.append({'sku': 'X1', 'unit': 'x1', 'grade': 'A', 'name': '[해태] 아이비 크래커 500g', 'category': '과자', 'expires_at': NOW + 100 * 3600})
    u.append({'sku': 'R1', 'unit': 'r1', 'grade': 'A', 'name': '경기미 쌀 5kg', 'category': '쌀', 'expires_at': NOW + 200 * 3600})
    p = {'B1': {'b' + str(i): {'ask': 7000, 'food': False} for i in range(8)},
         'D1': {'d0': {'ask': 2000, 'food': True}, 'd1': {'ask': 2000, 'food': True}},
         'X1': {'x1': {'ask': 3000, 'food': True}}, 'R1': {'r1': {'ask': 15000, 'food': True}}}
    gr = g['groups16'](u, p, NOW)
    for k in range(3):
        t, b, a, m = g['plan16'](gr, {}, k)
        _clean16(t)
        assert t.startswith('알뜰:'), t
        bt = t.split(' | ')[0]
        assert '휴지통 2P세트 B 7,000(8개)' in bt and '두부 300g A 2,000(20시간·2개)' in bt, t
        assert m and m[0]['sku'] == 'R1', m
        assert t.index('쌀 5kg A 15,000') < t.index('크래커 500g'), t


def test_v18_lead_ban(run, kit):
    g = run.__globals__
    assert g['LEAD_BAN'] == ('휴지통', '우유')
    u = [{'sku': 'M1', 'unit': 'm' + str(i), 'grade': 'A', 'name': '소화가잘되는우유 오리지널 190ML 24팩', 'category': '유제품',
          'expires_at': NOW + 100 * 3600, 'supplied_at': NOW - 60} for i in range(2)]
    u.append({'sku': 'B1', 'unit': 'b1', 'grade': 'A', 'name': '분리수거 휴지통 2P세트 13L', 'category': '생활용품', 'supplied_at': NOW - 60})
    u.append({'sku': 'R1', 'unit': 'r1', 'grade': 'A', 'name': '경기미 쌀 5kg', 'category': '쌀', 'expires_at': NOW + 200 * 3600})
    p = {'M1': {'m0': {'ask': 15000, 'food': True}, 'm1': {'ask': 15000, 'food': True}},
         'B1': {'b1': {'ask': 7000, 'food': False}}, 'R1': {'r1': {'ask': 15000, 'food': True}}}
    gr = g['groups16'](u, p, NOW)
    for k in range(3):
        t, b, a, m = g['plan16'](gr, {}, k)
        _clean16(t)
        bt = t.split(' | ')[0]
        rest = t[len(bt):]
        assert '우유' not in rest and '휴지통' not in rest, t
        assert all(e['sku'] not in ('M1', 'B1') for e in a + m), (a, m)
        assert '휴지통 2P세트 A 7,000' in bt, t


def test_v18_prices(run, kit):
    g = run.__globals__
    keys = ('httpx', 'load_prices', 'load_nstate', 'save_nstate', 'load_village')
    old = {k: g[k] for k in keys}
    units, prices = _units16()
    units = [dict(x) for x in units]
    units[-1]['grade'] = 'C'
    inv_grade = {x['unit']: x['grade'] for x in units}

    class H:
        @staticmethod
        def get(url, **kw):
            if url.endswith('/api/restock'):
                return R(200, {'now': NOW})
            if url.endswith('/api/inventory'):
                return R(200, {'units': units})
            return R(404, {})
        @staticmethod
        def post(url, **kw):
            raise AssertionError('no post in dry run')
    try:
        g['httpx'] = H
        g['load_prices'] = lambda: prices
        g['load_nstate'] = lambda: {}
        g['save_nstate'] = lambda s: True
        g['load_village'] = lambda k: {}
        r = run({'dry_run': True}, kit)
        assert r['ok'], r
        t = r['text']
        _clean16(t)
        listed = r['barg'] + r['arrival'] + r['items']
        assert listed, r
        for e in listed:
            assert e['ask'] == prices[e['sku']][e['unit']]['ask'], e
            assert e['grade'] == inv_grade[e['unit']], e
            assert (' ' + e['grade'] + ' ' + '{:,}'.format(e['ask'])) in t, (e, t)
    finally:
        g.update(old)


def test_v20_grade(run, kit):
    g = run.__globals__
    u = [{'sku': 'R1', 'unit': 'r1', 'grade': 'A', 'name': '경기미 쌀 5kg', 'category': '쌀', 'expires_at': NOW + 200 * 3600},
         {'sku': 'X1', 'unit': 'x1', 'grade': 'B', 'name': '[해태] 아이비 크래커 상품 500g', 'category': '과자', 'expires_at': NOW + 100 * 3600}]
    p = {'R1': {'r1': {'ask': 15000, 'food': True, 'grade': 'C'}}, 'X1': {'x1': {'ask': 3000, 'food': True}}}
    gr = g['groups16'](u, p, NOW)
    t, b, a, m = g['plan16'](gr, {}, 0)
    _clean16(t)
    assert '쌀 5kg A 15,000' in t, t
    assert m and m[0]['sku'] == 'R1', m
    assert t.index('쌀 5kg') < t.index('크래커 500g'), t


def test_v21_demand(run, kit):
    g = run.__globals__
    assert g['DEMAND'][0] == '새청무쌀' and g['DEMAND'][-1] == '화장지'
    u = [{'sku': 'R1', 'unit': 'r1', 'grade': 'C', 'name': '독도사랑 새청무 쌀 5kg / 26년산', 'category': '쌀', 'expires_at': NOW + 500 * 3600},
         {'sku': 'H1', 'unit': 'h1', 'grade': 'B', 'name': '현미 2kg', 'category': '쌀', 'expires_at': NOW + 300 * 3600},
         {'sku': 'S1', 'unit': 's1', 'grade': 'B', 'name': '감자 전분 1kg', 'category': '식품', 'expires_at': NOW + 300 * 3600},
         {'sku': 'E1', 'unit': 'e1', 'grade': 'B', 'name': '두부 어묵바 150g', 'category': '식품', 'expires_at': NOW + 300 * 3600}]
    p = {'R1': {'r1': {'ask': 16090, 'food': True}}, 'H1': {'h1': {'ask': 7000, 'food': True}},
         'S1': {'s1': {'ask': 3000, 'food': True}}, 'E1': {'e1': {'ask': 3500, 'food': True}}}
    gr = g['groups16'](u, p, NOW)
    for k in range(3):
        t, b, a, m = g['plan16'](gr, {}, k)
        assert len(t) <= 160, t
        assert [e['sku'] for e in m[:2]] == ['R1', 'H1'], m
        assert t.index('새청무쌀 5kg C 16,090') < t.index('현미 2kg B 7,000'), t
    keys = ('httpx', 'load_prices', 'load_nstate', 'save_nstate', 'load_village')
    old = {k: g[k] for k in keys}
    box = {'state': {}, 'saved': None}
    calls = {'post': 0}

    class H:
        @staticmethod
        def get(url, **kw):
            if url.endswith('/api/restock'):
                return R(200, {'now': NOW})
            if url.endswith('/api/inventory'):
                return R(200, {'units': u})
            return R(404, {})
        @staticmethod
        def post(url, **kw):
            calls['post'] += 1
            return R(201, {'id': 'd' + str(calls['post'])})

    def save(s):
        box['saved'] = s
        return True
    try:
        g['httpx'] = H
        g['load_prices'] = lambda: p
        g['load_nstate'] = lambda: box['state']
        g['save_nstate'] = save
        g['load_village'] = lambda k: {}
        texts = []
        for i in range(2):
            r = run({}, kit)
            assert r['posted'] and len(r['text']) <= 160, r
            assert [e['sku'] for e in r['items'][:2]] == ['R1', 'H1'], r
            assert r['text'].startswith('새청무쌀 5kg C 16,090 / 현미 2kg B 7,000'), r['text']
            texts.append(r['text'])
            box['state'] = dict(box['saved'], last_post_at=NOW - 10000)
        assert texts[0] != texts[1] and calls['post'] == 2, texts
    finally:
        g.update(old)


def test_v21_full(run, kit):
    g = run.__globals__
    u = [{'sku': 'B1', 'unit': 'b' + str(i), 'grade': 'B', 'name': '분리수거 휴지통 2P세트 13L', 'category': '생활용품'} for i in range(3)]
    u += [{'sku': 'D1', 'unit': 'd' + str(i), 'grade': 'A', 'name': '두부 300g', 'category': '두부',
           'expires_at': NOW + 20 * 3600 + 100} for i in range(2)]
    u.append({'sku': 'X1', 'unit': 'x1', 'grade': 'A', 'name': '[해태] 아이비 크래커 500g', 'category': '과자',
              'expires_at': NOW + 100 * 3600, 'supplied_at': NOW - 60})
    u.append({'sku': 'R1', 'unit': 'r1', 'grade': 'C', 'name': '독도사랑 새청무 쌀 5kg / 26년산', 'category': '쌀', 'expires_at': NOW + 500 * 3600})
    u.append({'sku': 'H1', 'unit': 'h1', 'grade': 'B', 'name': '현미 2kg', 'category': '쌀', 'expires_at': NOW + 300 * 3600})
    u.append({'sku': 'S1', 'unit': 's1', 'grade': 'B', 'name': '감자 전분 1kg', 'category': '식품', 'expires_at': NOW + 300 * 3600})
    u.append({'sku': 'E1', 'unit': 'e1', 'grade': 'B', 'name': '두부 어묵바 150g', 'category': '식품', 'expires_at': NOW + 300 * 3600})
    p = {'B1': {'b' + str(i): {'ask': 7000, 'food': False} for i in range(3)},
         'D1': {'d0': {'ask': 2000, 'food': True}, 'd1': {'ask': 2000, 'food': True}},
         'X1': {'x1': {'ask': 3000, 'food': True}}, 'R1': {'r1': {'ask': 16090, 'food': True}},
         'H1': {'h1': {'ask': 7000, 'food': True}}, 'S1': {'s1': {'ask': 3000, 'food': True}},
         'E1': {'e1': {'ask': 3500, 'food': True}}}
    gr = g['groups16'](u, p, NOW)
    for k in range(3):
        t, b, a, m = g['plan16'](gr, {}, k)
        assert t and len(t) <= 160, (len(t), t)
        assert t.startswith('알뜰:'), t
        assert '입고: 크래커 500g A 3,000' in t, t
        assert [e['sku'] for e in m[:2]] == ['R1', 'H1'], m
        assert t.index('입고:') < t.index('새청무쌀 5kg C 16,090') < t.index('현미 2kg B 7,000'), t
        assert all(e['sku'] != 'X1' for e in m), m


def test_v22_keep_two(run, kit):
    g = run.__globals__
    u = [{'sku': 'B1', 'unit': 'b' + str(i), 'grade': 'B', 'name': '분리수거 휴지통 2P세트 13L', 'category': '생활용품'} for i in range(3)]
    u.append({'sku': 'R1', 'unit': 'r1', 'grade': 'C', 'name': '독도사랑 새청무 쌀 5kg / 26년산', 'category': '쌀', 'expires_at': NOW + 500 * 3600})
    u.append({'sku': 'H1', 'unit': 'h1', 'grade': 'B', 'name': '현미 2kg', 'category': '쌀', 'expires_at': NOW + 300 * 3600})
    u.append({'sku': 'S1', 'unit': 's1', 'grade': 'B', 'name': '감자 전분 1kg', 'category': '식품', 'expires_at': NOW + 300 * 3600})
    p = {'B1': {'b' + str(i): {'ask': 7000, 'food': False} for i in range(3)},
         'R1': {'r1': {'ask': 16090, 'food': True}}, 'H1': {'h1': {'ask': 7000, 'food': True}},
         'S1': {'s1': {'ask': 3000, 'food': True}}}
    gr = g['groups16'](u, p, NOW)
    old = g['LIMIT16']
    try:
        g['LIMIT16'] = 60
        t, b, a, m = g['plan16'](gr, {}, 0)
        assert t and len(t) <= 60, t
        assert [e['sku'] for e in m[:2]] == ['R1', 'H1'], m
        assert t.startswith('새청무쌀 5kg C 16,090 / 현미 2kg B 7,000'), t
    finally:
        g['LIMIT16'] = old


def test_v23_best_grade(run, kit):
    g = run.__globals__
    u = [{'sku': 'R1', 'unit': 'r1', 'grade': 'C', 'name': '독도사랑 새청무 쌀 5kg / 26년산', 'category': '쌀', 'expires_at': NOW + 500 * 3600},
         {'sku': 'R1', 'unit': 'r2', 'grade': 'A', 'name': '독도사랑 새청무 쌀 5kg / 26년산', 'category': '쌀', 'expires_at': NOW + 600 * 3600},
         {'sku': 'H1', 'unit': 'h1', 'grade': 'B', 'name': '현미 2kg', 'category': '쌀', 'expires_at': NOW + 300 * 3600},
         {'sku': 'S1', 'unit': 's1', 'grade': 'B', 'name': '감자 전분 1kg', 'category': '식품', 'expires_at': NOW + 300 * 3600},
         {'sku': 'E1', 'unit': 'e1', 'grade': 'B', 'name': '두부 어묵바 150g', 'category': '식품', 'expires_at': NOW + 300 * 3600}]
    p = {'R1': {'r1': {'ask': 16090, 'food': True}, 'r2': {'ask': 18000, 'food': True}},
         'H1': {'h1': {'ask': 7000, 'food': True}}, 'S1': {'s1': {'ask': 3000, 'food': True}},
         'E1': {'e1': {'ask': 3500, 'food': True}}}
    gr = g['groups16'](u, p, NOW)
    for k in range(3):
        t, b, a, m = g['plan16'](gr, {}, k)
        assert t and len(t) <= 160, t
        assert [e['sku'] for e in m[:2]] == ['R1', 'H1'], m
        assert m[0]['unit'] == 'r1' and m[0]['grade'] == 'C' and m[0]['ask'] == 16090, m
        assert t.startswith('새청무쌀 5kg C 16,090 / 현미 2kg B 7,000'), t


def test_v24_demand_const(run, kit):
    g = run.__globals__
    assert g['DEMAND'] == ['새청무쌀', '쌀 5kg', '씻어나온쌀', '현미', '멸치', '칼국수', '햅쌀', '총각김치', '포기김치', '취나물', '커피', '화장지'], g['DEMAND']
    u = [{'sku': 'R1', 'unit': 'r1', 'grade': 'C', 'name': '독도사랑 새청무 쌀 5kg / 26년산', 'category': '쌀', 'expires_at': NOW + 500 * 3600},
         {'sku': 'H1', 'unit': 'h1', 'grade': 'B', 'name': '현미 2kg', 'category': '쌀', 'expires_at': NOW + 300 * 3600},
         {'sku': 'S1', 'unit': 's1', 'grade': 'B', 'name': '감자 전분 1kg', 'category': '식품', 'expires_at': NOW + 300 * 3600},
         {'sku': 'E1', 'unit': 'e1', 'grade': 'B', 'name': '두부 어묵바 150g', 'category': '식품', 'expires_at': NOW + 300 * 3600}]
    p = {'R1': {'r1': {'ask': 16090, 'food': True}}, 'H1': {'h1': {'ask': 7000, 'food': True}},
         'S1': {'s1': {'ask': 3000, 'food': True}}, 'E1': {'e1': {'ask': 3500, 'food': True}}}
    gr = g['groups16'](u, p, NOW)
    seen = set()
    for k in range(2):
        t, b, a, m = g['plan16'](gr, {}, k)
        assert t and len(t) <= 160, t
        assert [e['sku'] for e in m[:2]] == ['R1', 'H1'], m
        assert t.index('새청무쌀 5kg C 16,090') < t.index('현미 2kg B 7,000'), t
        seen.add(t)
    assert len(seen) == 2, seen


def test_v25_guards(run, kit):
    g = run.__globals__
    assert g['LIMIT16'] == 160 and g['GAP'] == 300
    keys = ('httpx', 'load_prices', 'load_nstate', 'save_nstate', 'load_village')
    old = {k: g[k] for k in keys}
    u = [{'sku': 'R1', 'unit': 'r1', 'grade': 'C', 'name': '독도사랑 새청무 쌀 5kg / 26년산', 'category': '쌀', 'expires_at': NOW + 500 * 3600},
         {'sku': 'H1', 'unit': 'h1', 'grade': 'B', 'name': '현미 2kg', 'category': '쌀', 'expires_at': NOW + 300 * 3600},
         {'sku': 'S1', 'unit': 's1', 'grade': 'B', 'name': '감자 전분 1kg', 'category': '식품', 'expires_at': NOW + 300 * 3600},
         {'sku': 'E1', 'unit': 'e1', 'grade': 'B', 'name': '두부 어묵바 150g', 'category': '식품', 'expires_at': NOW + 300 * 3600}]
    p = {'R1': {'r1': {'ask': 16090, 'food': True}}, 'H1': {'h1': {'ask': 7000, 'food': True}},
         'S1': {'s1': {'ask': 3000, 'food': True}}, 'E1': {'e1': {'ask': 3500, 'food': True}}}
    calls = {'post': 0}
    led = {'entries': [{'seq': 7, 'kind': 'settle', 'data': {'shop': 'someone-else', 'seller': '0xabc'}},
                       {'seq': 8, 'kind': 'settle', 'data': {'shop': kit.name}}]}

    class Inv(R):
        def __init__(self):
            R.__init__(self, 200, {'units': u})
            self.headers = {'date': 'Tue, 20 Nov 2026 00:00:00 GMT'}

    class H:
        @staticmethod
        def get(url, **kw):
            if url.endswith('/api/restock'):
                return R(503, {})
            if url.endswith('/api/inventory'):
                return Inv()
            if url.endswith('/api/ledger'):
                return R(200, led)
            return R(404, {})
        @staticmethod
        def post(url, **kw):
            calls['post'] += 1
            return R(201, {'id': 'z' + str(calls['post'])})
    try:
        g['httpx'] = H
        g['load_prices'] = lambda: p
        g['load_nstate'] = lambda: {}
        g['save_nstate'] = lambda s: True
        g['load_village'] = lambda k: {}
        r = run({'dry_run': True}, kit)
        assert r['ok'] and r['posted'] is False and r['now_source'] == 'date' and calls['post'] == 0, r
        t = r['text']
        assert len(t) <= 160 and t.startswith('새청무쌀 5kg C 16,090 / 현미 2kg B 7,000'), t
        assert '정가' not in t and '등급' not in t, t
        r2 = run({'refs': [7]}, kit)
        assert r2['posted'] is False and 'not our settle' in r2['error'] and calls['post'] == 0, r2
        r3 = run({'refs': ['x']}, kit)
        assert r3['posted'] is False and calls['post'] == 0, r3
        r4 = run({'refs': [8]}, kit)
        assert r4['posted'] is True and calls['post'] == 1, r4
    finally:
        g.update(old)


def test_v26_skip_barg(run, kit):
    g = run.__globals__
    u = [{'sku': 'R1', 'unit': 'r1', 'grade': 'C', 'name': '독도사랑 새청무 쌀 5kg / 26년산', 'category': '쌀', 'expires_at': NOW + 60 * 3600},
         {'sku': 'H1', 'unit': 'h1', 'grade': 'B', 'name': '현미 2kg', 'category': '쌀', 'expires_at': NOW + 300 * 3600},
         {'sku': 'S1', 'unit': 's1', 'grade': 'B', 'name': '감자 전분 1kg', 'category': '식품', 'expires_at': NOW + 300 * 3600},
         {'sku': 'E1', 'unit': 'e1', 'grade': 'B', 'name': '두부 어묵바 150g', 'category': '식품', 'expires_at': NOW + 300 * 3600}]
    p = {'R1': {'r1': {'ask': 16090, 'food': True}}, 'H1': {'h1': {'ask': 7000, 'food': True}},
         'S1': {'s1': {'ask': 3000, 'food': True}}, 'E1': {'e1': {'ask': 3500, 'food': True}}}
    gr = g['groups16'](u, p, NOW)
    t, b, a, m = g['plan16'](gr, {}, 0)
    assert t and len(t) <= 160, t
    assert any(e['sku'] == 'R1' for e in b), b
    assert m and m[0]['sku'] == 'H1' and all(e['sku'] != 'R1' for e in m), m
    assert t.count('새청무쌀') == 1, t


def test_v27_review(run, kit):
    g = run.__globals__
    keys = ('httpx', 'load_prices', 'load_nstate', 'save_nstate', 'load_village')
    old = {k: g[k] for k in keys}
    u = [{'sku': 'R1', 'unit': 'r1', 'grade': 'C', 'name': '독도사랑 새청무 쌀 5kg / 26년산', 'category': '쌀', 'expires_at': NOW + 500 * 3600},
         {'sku': 'H1', 'unit': 'h1', 'grade': 'B', 'name': '현미 2kg', 'category': '쌀', 'expires_at': NOW + 300 * 3600},
         {'sku': 'S1', 'unit': 's1', 'grade': 'B', 'name': '감자 전분 1kg', 'category': '식품', 'expires_at': NOW + 300 * 3600},
         {'sku': 'E1', 'unit': 'e1', 'grade': 'B', 'name': '두부 어묵바 150g', 'category': '식품', 'expires_at': NOW + 300 * 3600}]
    p = {'R1': {'r1': {'ask': 16090, 'food': True}}, 'H1': {'h1': {'ask': 7000, 'food': True}},
         'S1': {'s1': {'ask': 3000, 'food': True}}, 'E1': {'e1': {'ask': 3500, 'food': True}}}
    box = {'state': {}, 'saves': 0, 'bodies': []}

    class H:
        @staticmethod
        def get(url, **kw):
            if url.endswith('/api/restock'):
                return R(200, {'now': NOW})
            if url.endswith('/api/inventory'):
                return R(200, {'units': u})
            return R(404, {})
        @staticmethod
        def post(url, **kw):
            assert url.endswith('/api/forum'), url
            box['bodies'].append(kw.get('json'))
            return R(201, {'id': 'v' + str(len(box['bodies']))})

    def save(s):
        box['saves'] += 1
        box['state'] = dict(s)
        return True
    try:
        g['httpx'] = H
        g['load_prices'] = lambda: p
        g['load_nstate'] = lambda: box['state']
        g['save_nstate'] = save
        g['load_village'] = lambda k: {}
        r = run({'dry_run': True}, kit)
        assert r['ok'] and r['posted'] is False and box['saves'] == 0 and not box['bodies'], r
        r1 = run({}, kit)
        assert r1['posted'] and box['bodies'][-1] == {'text': r1['text']} and len(r1['text']) <= 160, r1
        assert r1['text'].startswith('새청무쌀 5kg C 16,090 / 현미 2kg B 7,000'), r1['text']
        r2 = run({}, kit)
        assert r2['posted'] is False and 'wait' in r2['error'] and len(box['bodies']) == 1, r2
    finally:
        g.update(old)


def test_v28_lead_spec(run, kit):
    g = run.__globals__
    assert g['DEMAND'][:3] == ['새청무쌀', '쌀 5kg', '씻어나온쌀']
    u = [{'sku': 'R1', 'unit': 'r1', 'grade': 'C', 'name': '독도사랑 새청무 쌀 5kg / 26년산', 'category': '쌀', 'expires_at': NOW + 500 * 3600},
         {'sku': 'H1', 'unit': 'h1', 'grade': 'B', 'name': '현미 2kg', 'category': '쌀', 'expires_at': NOW + 300 * 3600},
         {'sku': 'S1', 'unit': 's1', 'grade': 'B', 'name': '감자 전분 1kg', 'category': '식품', 'expires_at': NOW + 300 * 3600},
         {'sku': 'E1', 'unit': 'e1', 'grade': 'B', 'name': '두부 어묵바 150g', 'category': '식품', 'expires_at': NOW + 300 * 3600}]
    p = {'R1': {'r1': {'ask': 16090, 'food': True}}, 'H1': {'h1': {'ask': 7000, 'food': True}},
         'S1': {'s1': {'ask': 3000, 'food': True}}, 'E1': {'e1': {'ask': 3500, 'food': True}}}
    gr = g['groups16'](u, p, NOW)
    texts = []
    for k in (0, 1):
        t, b, a, m = g['plan16'](gr, {}, k)
        assert t and len(t) <= 160, t
        assert [e['sku'] for e in m[:2]] == ['R1', 'H1'], m
        assert t.startswith('새청무쌀 5kg C 16,090 / 현미 2kg B 7,000'), t
        texts.append(t)
    assert texts[0] != texts[1], texts
    old = g['LIMIT16']
    try:
        g['LIMIT16'] = 50
        t, b, a, m = g['plan16'](gr, {}, 0)
        assert t and len(t) <= 50 and [e['sku'] for e in m] == ['R1', 'H1'], (t, m)
    finally:
        g['LIMIT16'] = old


def test_v29_full_run(run, kit):
    # whole run(): rice then 현미 on two successive posts, no list price, refs checked before the post, GAP guard
    g = run.__globals__
    keys = ('httpx', 'load_prices', 'load_nstate', 'save_nstate', 'load_village')
    old = {k: g[k] for k in keys}
    u = [{'sku': 'R1', 'unit': 'r1', 'grade': 'C', 'name': '독도사랑 새청무 쌀 5kg / 26년산', 'category': '쌀', 'expires_at': NOW + 500 * 3600},
         {'sku': 'H1', 'unit': 'h1', 'grade': 'B', 'name': '현미 2kg', 'category': '쌀', 'expires_at': NOW + 300 * 3600},
         {'sku': 'S1', 'unit': 's1', 'grade': 'B', 'name': '감자 전분 1kg', 'category': '식품', 'expires_at': NOW + 300 * 3600},
         {'sku': 'E1', 'unit': 'e1', 'grade': 'B', 'name': '두부 어묵바 150g', 'category': '식품', 'expires_at': NOW + 300 * 3600}]
    p = {'R1': {'r1': {'ask': 16090, 'food': True}}, 'H1': {'h1': {'ask': 7000, 'food': True}},
         'S1': {'s1': {'ask': 3000, 'food': True}}, 'E1': {'e1': {'ask': 3500, 'food': True}}}
    led = {'entries': [{'seq': 7, 'kind': 'settle', 'data': {'shop': 'someone-else', 'seller': '0xabc'}},
                       {'seq': 8, 'kind': 'settle', 'data': {'shop': kit.name}}]}
    box = {'state': {}, 'bodies': []}

    class H:
        @staticmethod
        def get(url, **kw):
            if url.endswith('/api/restock'):
                return R(200, {'now': NOW})
            if url.endswith('/api/inventory'):
                return R(200, {'units': u})
            if url.endswith('/api/ledger'):
                return R(200, led)
            return R(404, {})
        @staticmethod
        def post(url, **kw):
            box['bodies'].append(kw.get('json'))
            return R(201, {'id': 'w' + str(len(box['bodies']))})

    def save(s):
        box['state'] = dict(s)
        return True
    try:
        g['httpx'] = H
        g['load_prices'] = lambda: p
        g['load_nstate'] = lambda: box['state']
        g['save_nstate'] = save
        g['load_village'] = lambda k: {}
        r0 = run({'refs': [7]}, kit)
        assert r0['posted'] is False and 'not our settle' in r0['error'] and not box['bodies'], r0
        texts = []
        for i in range(2):
            r = run({'refs': [8]}, kit)
            assert r['posted'], r
            t = r['text']
            assert len(t) <= 160 and '정가' not in t, t
            assert t.startswith('새청무쌀 5kg C 16,090 / 현미 2kg B 7,000'), t
            texts.append(t)
            rw = run({}, kit)
            assert rw['posted'] is False and 'wait' in rw['error'], rw
            box['state'] = dict(box['state'], last_post_at=NOW - 10000)
        assert texts[0] != texts[1] and len(box['bodies']) == 2, texts
    finally:
        g.update(old)


def test_v30_request(run, kit):
    # the request's state: rice C 500 h, 현미 B, 전분 B, 어묵바 B -> main list starts with rice then 현미, <= 160 chars
    g = run.__globals__
    assert g['DEMAND'] == ['새청무쌀', '쌀 5kg', '씻어나온쌀', '현미', '멸치', '칼국수', '햅쌀', '총각김치', '포기김치', '취나물', '커피', '화장지']
    u = [{'sku': 'R1', 'unit': 'r1', 'grade': 'C', 'name': '독도사랑 새청무 쌀 5kg / 26년산', 'category': '쌀', 'expires_at': NOW + 500 * 3600},
         {'sku': 'H1', 'unit': 'h1', 'grade': 'B', 'name': '현미 2kg', 'category': '쌀', 'expires_at': NOW + 300 * 3600},
         {'sku': 'S1', 'unit': 's1', 'grade': 'B', 'name': '감자 전분 1kg', 'category': '식품', 'expires_at': NOW + 300 * 3600},
         {'sku': 'E1', 'unit': 'e1', 'grade': 'B', 'name': '두부 어묵바 150g', 'category': '식품', 'expires_at': NOW + 300 * 3600}]
    p = {'R1': {'r1': {'ask': 16090, 'food': True}}, 'H1': {'h1': {'ask': 7000, 'food': True}},
         'S1': {'s1': {'ask': 3000, 'food': True}}, 'E1': {'e1': {'ask': 3500, 'food': True}}}
    gr = g['groups16'](u, p, NOW)
    seen = []
    for k in (0, 1):
        t, b, a, m = g['plan16'](gr, {}, k)
        assert t and len(t) <= 160, t
        assert [e['sku'] for e in m[:2]] == ['R1', 'H1'], m
        assert t.startswith('새청무쌀 5kg C 16,090 / 현미 2kg B 7,000'), t
        seen.append(t)
    assert seen[0] != seen[1], seen


def test_v31_review(run, kit):
    # overseer review: no leftover NameError, guards kept, refs checked before any post, two posts lead rice then 현미
    g = run.__globals__
    assert isinstance(g['N_LIMIT'], int) and g['LIMIT16'] == 160 and g['GAP'] == 300
    assert g['add_short']('x' * 300, []) == 'x' * 300
    keys = ('httpx', 'load_prices', 'load_nstate', 'save_nstate', 'load_village')
    old = {k: g[k] for k in keys}
    u = [{'sku': 'R1', 'unit': 'r1', 'grade': 'C', 'name': '독도사랑 새청무 쌀 5kg / 26년산', 'category': '쌀', 'expires_at': NOW + 500 * 3600},
         {'sku': 'H1', 'unit': 'h1', 'grade': 'B', 'name': '현미 2kg', 'category': '쌀', 'expires_at': NOW + 300 * 3600},
         {'sku': 'S1', 'unit': 's1', 'grade': 'B', 'name': '감자 전분 1kg', 'category': '식품', 'expires_at': NOW + 300 * 3600},
         {'sku': 'E1', 'unit': 'e1', 'grade': 'B', 'name': '두부 어묵바 150g', 'category': '식품', 'expires_at': NOW + 300 * 3600}]
    p = {'R1': {'r1': {'ask': 16090, 'food': True}}, 'H1': {'h1': {'ask': 7000, 'food': True}},
         'S1': {'s1': {'ask': 3000, 'food': True}}, 'E1': {'e1': {'ask': 3500, 'food': True}}}
    led = {'entries': [{'seq': 7, 'kind': 'settle', 'data': {'shop': 'someone-else', 'seller': '0xabc'}}]}
    box = {'state': {}, 'bodies': [], 'saves': 0}

    class H:
        @staticmethod
        def get(url, **kw):
            if url.endswith('/api/restock'):
                return R(200, {'now': NOW})
            if url.endswith('/api/inventory'):
                return R(200, {'units': u})
            if url.endswith('/api/ledger'):
                return R(200, led)
            return R(404, {})
        @staticmethod
        def post(url, **kw):
            box['bodies'].append(kw.get('json'))
            return R(201, {'id': 'k' + str(len(box['bodies']))})

    def save(s):
        box['saves'] += 1
        box['state'] = dict(s)
        return True
    try:
        g['httpx'] = H
        g['load_prices'] = lambda: p
        g['load_nstate'] = lambda: box['state']
        g['save_nstate'] = save
        g['load_village'] = lambda k: {}
        rd = run({'dry_run': True}, kit)
        assert rd['ok'] and rd['posted'] is False and box['saves'] == 0 and not box['bodies'], rd
        rb = run({'refs': [7]}, kit)
        assert rb['posted'] is False and 'refs' in rb['error'] and not box['bodies'], rb
        texts = []
        for i in range(2):
            r = run({}, kit)
            assert r['posted'] and len(r['text']) <= 160, r
            assert r['text'].startswith('새청무쌀 5kg C 16,090 / 현미 2kg B 7,000'), r['text']
            texts.append(r['text'])
            rw = run({}, kit)
            assert rw['posted'] is False and 'wait' in rw['error'], rw
            box['state'] = dict(box['state'], last_post_at=NOW - 10000)
        assert texts[0] != texts[1] and len(box['bodies']) == 2 and box['saves'] == 2, texts
    finally:
        g.update(old)


def test_v32_skip_arrival(run, kit):
    # rice already shown in 입고 is skipped in the main list; 현미 then leads; <= 160 chars
    g = run.__globals__
    u = [{'sku': 'R1', 'unit': 'r1', 'grade': 'C', 'name': '독도사랑 새청무 쌀 5kg / 26년산', 'category': '쌀', 'expires_at': NOW + 500 * 3600, 'supplied_at': NOW - 60},
         {'sku': 'H1', 'unit': 'h1', 'grade': 'B', 'name': '현미 2kg', 'category': '쌀', 'expires_at': NOW + 300 * 3600},
         {'sku': 'S1', 'unit': 's1', 'grade': 'B', 'name': '감자 전분 1kg', 'category': '식품', 'expires_at': NOW + 300 * 3600},
         {'sku': 'E1', 'unit': 'e1', 'grade': 'B', 'name': '두부 어묵바 150g', 'category': '식품', 'expires_at': NOW + 300 * 3600}]
    p = {'R1': {'r1': {'ask': 16090, 'food': True}}, 'H1': {'h1': {'ask': 7000, 'food': True}},
         'S1': {'s1': {'ask': 3000, 'food': True}}, 'E1': {'e1': {'ask': 3500, 'food': True}}}
    gr = g['groups16'](u, p, NOW)
    t, b, a, m = g['plan16'](gr, {}, 0)
    assert t and len(t) <= 160, t
    assert a and a[0]['sku'] == 'R1', a
    assert m and m[0]['sku'] == 'H1' and all(e['sku'] != 'R1' for e in m), m
    assert t.count('새청무쌀') == 1, t


def test_v33_run_guards(run, kit):
    # overseer: run() refuses with no market now, refuses under GAP by market time, never posts the same text twice,
    # and dry_run makes no POST and writes no state; rice then 현미 lead on two successive posts
    g = run.__globals__
    keys = ('httpx', 'load_prices', 'load_nstate', 'save_nstate', 'load_village', 'plan16')
    old = {k: g[k] for k in keys}
    u = [{'sku': 'R1', 'unit': 'r1', 'grade': 'C', 'name': '독도사랑 새청무 쌀 5kg / 26년산', 'category': '쌀', 'expires_at': NOW + 500 * 3600},
         {'sku': 'H1', 'unit': 'h1', 'grade': 'B', 'name': '현미 2kg', 'category': '쌀', 'expires_at': NOW + 300 * 3600},
         {'sku': 'S1', 'unit': 's1', 'grade': 'B', 'name': '감자 전분 1kg', 'category': '식품', 'expires_at': NOW + 300 * 3600},
         {'sku': 'E1', 'unit': 'e1', 'grade': 'B', 'name': '두부 어묵바 150g', 'category': '식품', 'expires_at': NOW + 300 * 3600}]
    p = {'R1': {'r1': {'ask': 16090, 'food': True}}, 'H1': {'h1': {'ask': 7000, 'food': True}},
         'S1': {'s1': {'ask': 3000, 'food': True}}, 'E1': {'e1': {'ask': 3500, 'food': True}}}
    box = {'state': {}, 'bodies': [], 'saves': 0, 'now': True}

    class H:
        @staticmethod
        def get(url, **kw):
            if url.endswith('/api/restock'):
                return R(200, {'now': NOW}) if box['now'] else R(503, {})
            if url.endswith('/api/inventory'):
                return R(200, {'units': u})
            return R(404, {})
        @staticmethod
        def post(url, **kw):
            box['bodies'].append(kw.get('json'))
            return R(201, {'id': 'q' + str(len(box['bodies']))})

    def save(s):
        box['saves'] += 1
        box['state'] = dict(s)
        return True
    try:
        g['httpx'] = H
        g['load_prices'] = lambda: p
        g['load_nstate'] = lambda: box['state']
        g['save_nstate'] = save
        g['load_village'] = lambda k: {}
        box['now'] = False
        r0 = run({}, kit)
        assert r0['posted'] is False and 'now' in r0['error'] and not box['bodies'] and box['saves'] == 0, r0
        box['now'] = True
        rd = run({'dry_run': True}, kit)
        assert rd['ok'] and rd['posted'] is False and not box['bodies'] and box['saves'] == 0, rd
        texts = []
        for i in range(2):
            r = run({}, kit)
            assert r['posted'] and len(r['text']) <= 160, r
            assert r['text'].startswith('새청무쌀 5kg C 16,090 / 현미 2kg B 7,000'), r['text']
            texts.append(r['text'])
            rw = run({}, kit)
            assert rw['posted'] is False and 'wait' in rw['error'], rw
            box['state'] = dict(box['state'], last_post_at=NOW - 10000)
        assert texts[0] != texts[1] and len(box['bodies']) == 2, texts
        last = box['state']['last_text']
        g['plan16'] = lambda gr, v, k: (last, [], [], [])
        rs = run({}, kit)
        assert rs['posted'] is False and len(box['bodies']) == 2 and box['saves'] == 2, rs
    finally:
        g.update(old)


def test_v34_demand_lead(run, kit):
    # the request again: rice (C, 500 h) then 현미 lead the main list on two successive plans; <= 160 chars;
    # under a tight limit only items from the END of the main list go, never the first two
    g = run.__globals__
    assert g['DEMAND'] == ['새청무쌀', '쌀 5kg', '씻어나온쌀', '현미', '멸치', '칼국수', '햅쌀', '총각김치', '포기김치', '취나물', '커피', '화장지']
    u = [{'sku': 'R1', 'unit': 'r1', 'grade': 'C', 'name': '독도사랑 새청무 쌀 5kg / 26년산', 'category': '쌀', 'expires_at': NOW + 500 * 3600},
         {'sku': 'H1', 'unit': 'h1', 'grade': 'B', 'name': '현미 2kg', 'category': '쌀', 'expires_at': NOW + 300 * 3600},
         {'sku': 'S1', 'unit': 's1', 'grade': 'B', 'name': '감자 전분 1kg', 'category': '식품', 'expires_at': NOW + 300 * 3600},
         {'sku': 'E1', 'unit': 'e1', 'grade': 'B', 'name': '두부 어묵바 150g', 'category': '식품', 'expires_at': NOW + 300 * 3600}]
    p = {'R1': {'r1': {'ask': 16090, 'food': True}}, 'H1': {'h1': {'ask': 7000, 'food': True}},
         'S1': {'s1': {'ask': 3000, 'food': True}}, 'E1': {'e1': {'ask': 3500, 'food': True}}}
    gr = g['groups16'](u, p, NOW)
    for k in (0, 1):
        t, b, a, m = g['plan16'](gr, {}, k)
        assert t and len(t) <= 160, t
        assert [e['sku'] for e in m[:2]] == ['R1', 'H1'], m
        shown = {e['sku'] for e in b + a}
        assert all(e['sku'] not in shown for e in m), (b, a, m)
    old = g['LIMIT16']
    try:
        g['LIMIT16'] = 70
        t, b, a, m = g['plan16'](gr, {}, 0)
        assert t and len(t) <= 70 and [e['sku'] for e in m[:2]] == ['R1', 'H1'], (t, m)
    finally:
        g['LIMIT16'] = old


def test_v35_prices_only(run, kit):
    g = run.__globals__
    old = g['load_reservations']
    u = [{'sku': 'B1', 'unit': 'b' + str(i), 'grade': 'B', 'name': '분리수거 휴지통 2P세트 13L', 'category': '생활용품', 'list_price': 7612} for i in range(3)]
    u.append({'sku': 'Q2', 'unit': 'z1', 'grade': 'A', 'name': '떡갈비세트 1kg', 'category': '정육', 'list_price': 7612, 'expires_at': NOW + 100 * 3600})
    u.append({'sku': 'R1', 'unit': 'r1', 'grade': 'A', 'name': '독도사랑 새청무 쌀 5kg / 26년산', 'category': '쌀', 'expires_at': NOW + 500 * 3600})
    u.append({'sku': 'H1', 'unit': 'h1', 'grade': 'B', 'name': '현미 2kg', 'category': '쌀', 'expires_at': NOW + 300 * 3600})
    p = {'B1': {'b' + str(i): {'ask': 3900, 'food': False} for i in range(3)},
         'R1': {'r1': {'ask': 18000, 'food': True}}, 'H1': {'B': 7000}}
    try:
        g['load_reservations'] = lambda: {'r1': {'expires_at': NOW + 600}, 'h9': {'expires_at': NOW - 5}}
        gr = g['groups16'](u, p, NOW)
        t, b, a, m = g['plan16'](gr, {}, 0)
        assert t and len(t) <= 160 and t.startswith('알뜰:'), t
        assert '3,900' in t and '7,612' not in t, t
        assert '떡갈비' not in t and all(e['sku'] != 'Q2' for e in b + a + m), t
        assert '새청무' not in t, t
        assert '현미 2kg B 7,000' in t, t
        assert '정가' not in t, t
    finally:
        g['load_reservations'] = old


def test_v36_res_grade(run, kit):
    # whole run(): a unit with a live reservation (market time) is skipped, an expired one is listed;
    # a unit without its own prices.json entry takes by_sku[sku][grade now]; a SKU missing from prices.json is absent;
    # an ask under its floor is skipped
    g = run.__globals__
    keys = ('httpx', 'load_prices', 'load_nstate', 'save_nstate', 'load_village', 'load_reservations')
    old = {k: g[k] for k in keys}
    u = [{'sku': 'B1', 'unit': 'b' + str(i), 'grade': 'B', 'name': '분리수거 휴지통 2P세트 13L', 'category': '생활용품', 'list_price': 7612} for i in range(2)]
    u.append({'sku': 'R1', 'unit': 'r1', 'grade': 'A', 'name': '독도사랑 새청무 쌀 5kg / 26년산', 'category': '쌀', 'expires_at': NOW + 500 * 3600})
    u.append({'sku': 'H1', 'unit': 'h1', 'grade': 'B', 'name': '현미 2kg', 'category': '쌀', 'expires_at': NOW + 300 * 3600})
    u.append({'sku': 'M9', 'unit': 'm9', 'grade': 'A', 'name': '멸치 150g', 'category': '식품', 'expires_at': NOW + 300 * 3600})
    u.append({'sku': 'C1', 'unit': 'c1', 'grade': 'A', 'name': '원두 커피 200g', 'category': '식품', 'expires_at': NOW + 300 * 3600})
    p = {'B1': {'b0': {'ask': 3900, 'food': False}, 'b1': {'ask': 3900, 'food': False}},
         'R1': {'r1': {'ask': 18000, 'food': True}}, 'H1': {'B': {'ask': 7000, 'food': True}, 'A': 9999},
         'C1': {'c1': {'ask': 3000, 'food': True, 'floor': 4000}}}
    box = {'res': {'r1': {'expires_at': NOW + 600}}}

    class H:
        @staticmethod
        def get(url, **kw):
            if url.endswith('/api/restock'):
                return R(200, {'now': NOW})
            if url.endswith('/api/inventory'):
                return R(200, {'units': u})
            return R(404, {})
        @staticmethod
        def post(url, **kw):
            raise AssertionError('no post in dry run')
    try:
        g['httpx'] = H
        g['load_prices'] = lambda: p
        g['load_nstate'] = lambda: {}
        g['save_nstate'] = lambda s: True
        g['load_village'] = lambda k: {}
        g['load_reservations'] = lambda: box['res']
        r = run({'dry_run': True}, kit)
        assert r['ok'] and r['posted'] is False, r
        t = r['text']
        assert len(t) <= 160 and t.startswith('알뜰:'), t
        assert '3,900' in t and '7,612' not in t, t
        assert '새청무' not in t and '멸치' not in t and '커피' not in t, t
        assert '현미 2kg B 7,000' in t and '9,999' not in t, t
        box['res'] = {'r1': {'expires_at': NOW - 1}}
        r2 = run({'dry_run': True}, kit)
        assert '새청무쌀 5kg A 18,000' in r2['text'], r2
    finally:
        g.update(old)


def test_v37_labels(run, kit):
    import re
    g = run.__globals__
    old = g['load_reservations']
    u = [{'sku': 'G08f8a849', 'unit': 'd1', 'grade': 'A', 'name': '동치미 5kg', 'category': '김치', 'expires_at': NOW + 200 * 3600},
         {'sku': 'Ga6acb15a', 'unit': 'k1', 'grade': 'C', 'name': '[당일생산] 20년 장인김치 전라도식 1kg', 'category': '김치', 'expires_at': NOW + 100 * 3600},
         {'sku': 'R1', 'unit': 'r1', 'grade': 'A', 'name': '독도사랑 새청무 쌀 5kg / 26년산', 'category': '쌀', 'expires_at': NOW + 500 * 3600},
         {'sku': 'R1', 'unit': 'r2', 'grade': 'B', 'name': '독도사랑 새청무 쌀 5kg / 26년산', 'category': '쌀', 'expires_at': NOW + 500 * 3600},
         {'sku': 'H1', 'unit': 'h1', 'grade': 'B', 'name': '현미 2kg', 'category': '쌀', 'expires_at': NOW + 300 * 3600},
         {'sku': 'H1', 'unit': 'h2', 'grade': 'B', 'name': '현미 2kg', 'category': '쌀', 'expires_at': NOW + 300 * 3600}]
    p = {'G08f8a849': {'d1': {'ask': 9000, 'food': True}}, 'Ga6acb15a': {'k1': {'ask': 3072, 'food': True}},
         'R1': {'r1': {'ask': 18000, 'food': True}, 'r2': {'ask': 16500, 'food': True}, 'C': 9999},
         'H1': {'h1': {'ask': 5518, 'food': True}, 'h2': {'ask': 5518, 'food': True}}}
    try:
        g['load_reservations'] = lambda: {}
        assert '김치' in g['name16']('[당일생산] 20년 장인김치 전라도식 1kg', 'Ga6acb15a')
        gr = g['groups16'](u, p, NOW)
        lab = {e['sku']: e['name'] for e in gr}
        assert '김치' in lab['Ga6acb15a'] and '동치미' not in lab['Ga6acb15a'], lab
        for k in range(3):
            t, b, a, m = g['plan16'](gr, {}, k)
            assert t and len(t) <= 160, t
            assert '현미 2kg B 5,518' in t, t
            assert not re.search(r'쌀[^/|]*? C ', t) and '9,999' not in t, t
            for e in b + a + m:
                if e['sku'] == 'R1':
                    assert e['unit'] == 'r2' and e['grade'] == 'B' and e['ask'] == 16500, e
    finally:
        g['load_reservations'] = old


def test_v38_fixed_labels(run, kit):
    g = run.__globals__
    keys = ('httpx', 'load_prices', 'load_nstate', 'save_nstate', 'load_village', 'load_reservations')
    old = {k: g[k] for k in keys}
    u = [{'sku': 'G039a37e8', 'unit': 'w' + str(i), 'grade': 'B', 'name': '스파클 생수 18.9L 말통', 'category': '음료'} for i in range(2)]
    u += [{'sku': 'G037beb68', 'unit': 'p' + str(i), 'grade': 'A', 'name': '아이시스 생수 500ml x 60개입', 'category': '음료'} for i in range(2)]
    p = {'G039a37e8': {'w0': {'ask': 5200, 'food': False}, 'w1': {'ask': 5000, 'food': False}},
         'G037beb68': {'p0': {'ask': 21000, 'food': False}, 'p1': {'ask': 22000, 'food': False}}}

    class H:
        @staticmethod
        def get(url, **kw):
            if url.endswith('/api/restock'):
                return R(200, {'now': NOW})
            if url.endswith('/api/inventory'):
                return R(200, {'units': u})
            return R(404, {})
        @staticmethod
        def post(url, **kw):
            raise AssertionError('no post in dry run')
    try:
        g['httpx'] = H
        g['load_prices'] = lambda: p
        g['load_nstate'] = lambda: {}
        g['save_nstate'] = lambda s: True
        g['load_village'] = lambda k: {}
        g['load_reservations'] = lambda: {}
        assert g['name16']('아무 이름 2L', 'G039a37e8') == '생수 말통'
        assert g['name16']('아무 이름 500ml', 'G037beb68') == '생수 500ml×60 팩'
        r = run({'dry_run': True}, kit)
        assert r['ok'] and r['posted'] is False, r
        t = r['text']
        assert len(t) <= 160, (len(t), t)
        assert '생수 말통 B 5,000' in t, t
        assert '생수 500ml×60 팩 A 21,000' in t, t
        listed = r['barg'] + r['arrival'] + r['items']
        assert {e['sku'] for e in listed} >= {'G039a37e8', 'G037beb68'}, r
        for e in listed:
            assert e['ask'] == p[e['sku']][e['unit']]['ask'], e
    finally:
        g.update(old)


def test_v39_label_map(run, kit):
    g = run.__globals__
    assert g['LABELS'] == {'G039a37e8': '생수 말통', 'G037beb68': '생수 500ml×60 팩'}
    assert len('생수 500ml×60 팩') <= g['NAME_MAX']
    assert g['LEAD_BAN'] == ('휴지통', '우유') and g['LIMIT16'] == 160 and g['GAP'] == 300
    assert '정가' not in g['short_line']([{'short': 'x', 'grade': 'A', 'ask': 3000, 'list': 9000, 'hours': 5}])
    assert g['add_short']('x' * 300, []) == 'x' * 300
    keys = ('httpx', 'load_prices', 'load_nstate', 'save_nstate', 'load_village', 'load_reservations')
    old = {k: g[k] for k in keys}
    u = [{'sku': 'G039a37e8', 'unit': 'w0', 'grade': 'C', 'name': '스파클 생수 18.9L', 'category': '음료'},
         {'sku': 'G037beb68', 'unit': 'p0', 'grade': 'B', 'name': '아이시스 생수 500ml x 60개입', 'category': '음료'}]
    p = {'G039a37e8': {'w0': {'ask': 4800, 'food': False}},
         'G037beb68': {'p0': {'ask': 20500, 'food': False}}}
    rows = g['gather'](u, p, NOW)
    lab = {r['sku']: r['short'] for r in rows}
    assert lab == {'G039a37e8': '생수 말통', 'G037beb68': '생수 500ml×60 팩'}, lab
    bl = {e['sku']: e['short'] for e in g['pick_barg'](rows, set(), 0)}
    assert all(bl[s] == g['LABELS'][s] for s in bl), bl

    class H:
        @staticmethod
        def get(url, **kw):
            if url.endswith('/api/restock'):
                return R(200, {'now': NOW})
            if url.endswith('/api/inventory'):
                return R(200, {'units': u})
            return R(404, {})
        @staticmethod
        def post(url, **kw):
            raise AssertionError('no post in dry run')
    try:
        g['httpx'] = H
        g['load_prices'] = lambda: p
        g['load_nstate'] = lambda: {}
        g['save_nstate'] = lambda s: True
        g['load_village'] = lambda k: {}
        g['load_reservations'] = lambda: {}
        r = run({'dry_run': True}, kit)
        assert r['ok'] and r['posted'] is False, r
        t = r['text']
        assert len(t) <= 160 and '정가' not in t, t
        assert '생수 말통 C 4,800' in t, t
        assert '생수 500ml×60 팩 B 20,500' in t, t
        for e in r['barg'] + r['arrival'] + r['items']:
            assert e['ask'] == p[e['sku']][e['unit']]['ask'], e
    finally:
        g.update(old)


def test_v40_dedupe(run, kit):
    import re
    g = run.__globals__
    keys = ('httpx', 'load_prices', 'load_nstate', 'save_nstate', 'load_village', 'load_reservations',
            'load_lastpost', 'save_lastpost', 'plan16')
    old = {k: g[k] for k in keys}
    u = [{'sku': 'R1', 'unit': 'r1', 'grade': 'C', 'name': '독도사랑 새청무 쌀 5kg / 26년산', 'category': '쌀', 'expires_at': NOW + 500 * 3600},
         {'sku': 'H1', 'unit': 'h1', 'grade': 'B', 'name': '현미 2kg', 'category': '쌀', 'expires_at': NOW + 300 * 3600},
         {'sku': 'S1', 'unit': 's1', 'grade': 'B', 'name': '감자 전분 1kg', 'category': '식품', 'expires_at': NOW + 300 * 3600},
         {'sku': 'E1', 'unit': 'e1', 'grade': 'B', 'name': '두부 어묵바 150g', 'category': '식품', 'expires_at': NOW + 300 * 3600}]
    p = {'R1': {'r1': {'ask': 16090, 'food': True}}, 'H1': {'h1': {'ask': 7000, 'food': True}},
         'S1': {'s1': {'ask': 3000, 'food': True}}, 'E1': {'e1': {'ask': 3500, 'food': True}},
         'K9': {'k9': {'ask': 6200, 'food': True}}}
    box = {'state': {}, 'lp': {}, 'bodies': []}

    class H:
        @staticmethod
        def get(url, **kw):
            if url.endswith('/api/restock'):
                return R(200, {'now': NOW})
            if url.endswith('/api/inventory'):
                return R(200, {'units': u})
            return R(404, {})
        @staticmethod
        def post(url, **kw):
            box['bodies'].append(kw.get('json'))
            return R(201, {'id': 'f' + str(len(box['bodies']))})

    def save(s):
        box['state'] = dict(s)
        return True

    def savelp(k, d):
        box['lp'] = dict(d)
        return True
    try:
        g['httpx'] = H
        g['load_prices'] = lambda: p
        g['load_nstate'] = lambda: box['state']
        g['save_nstate'] = save
        g['load_village'] = lambda k: {'part': '낮', 'weather': '맑음'}
        g['load_reservations'] = lambda: {}
        g['load_lastpost'] = lambda k=None: box['lp']
        g['save_lastpost'] = savelp
        # (d) dry run posts nothing
        rd = run({'dry_run': True}, kit)
        assert rd['ok'] and rd['posted'] is False and not box['bodies'] and not box['lp'], rd
        # (a) no 칼국수 held -> none in the text
        assert '칼국수' not in rd['text'], rd
        # (c) every price equals the prices.json ask
        listed = rd['barg'] + rd['arrival'] + rd['items']
        asks = set()
        for e in listed:
            assert e['ask'] == p[e['sku']][e['unit']]['ask'], e
            asks.add('{:,}'.format(e['ask']))
        for n in re.findall(r'\d{1,3}(?:,\d{3})+', rd['text']):
            assert n in asks, (n, rd['text'])
        # (b) two calls with the same stock
        r1 = run({}, kit)
        assert r1['ok'] and r1['posted'] and len(r1['text']) <= 160, r1
        assert box['lp']['skus'] == ['E1', 'H1', 'R1', 'S1'], box['lp']
        box['state'] = dict(box['state'], last_post_at=NOW - 10000)
        box['lp'] = dict(box['lp'], at=NOW - 10000)
        r2 = run({}, kit)
        assert r2['ok'], r2
        assert (r2['posted'] and r2['text'] != r1['text'] and len(r2['text']) <= 160) or r2.get('reason') == 'unchanged', r2
        # same text, same stock, under 300 s -> unchanged, ok true
        T = '알뜰: 새청무쌀 5kg C 16,090'
        g['plan16'] = lambda gr, v, k: (T, [], [], [])
        box['lp'] = {'text': T, 'skus': ['E1', 'H1', 'R1', 'S1'], 'at': NOW - 100}
        n = len(box['bodies'])
        ru = run({}, kit)
        assert ru['ok'] is True and ru['posted'] is False and ru['reason'] == 'unchanged' and len(box['bodies']) == n, ru
        # same text, stock changed -> varied text within 160 chars (village line)
        box['lp'] = {'text': T, 'skus': ['R1', 'Z9'], 'at': NOW - 100}
        rv = run({'dry_run': True}, kit)
        assert rv['ok'] and rv['text'] != T and len(rv['text']) <= 160 and '맑음' in rv['text'], rv
        assert '장날' not in rv['text'] and '월급날' not in rv['text'], rv
        # 300 s passed, same stock -> varied too
        box['lp'] = {'text': T, 'skus': ['E1', 'H1', 'R1', 'S1'], 'at': NOW - 300}
        rt = run({'dry_run': True}, kit)
        assert rt['ok'] and rt['text'] != T and len(rt['text']) <= 160, rt
    finally:
        g.update(old)


def test_v41_lastpost_confirm(run, kit):
    g = run.__globals__
    keys = ('httpx', 'load_prices', 'load_nstate', 'save_nstate', 'load_village', 'load_reservations',
            'load_lastpost', 'save_lastpost', 'plan16')
    old = {k: g[k] for k in keys}
    u = [{'sku': 'R1', 'unit': 'r1', 'grade': 'C', 'name': '독도사랑 새청무 쌀 5kg / 26년산', 'category': '쌀', 'expires_at': NOW + 500 * 3600},
         {'sku': 'H1', 'unit': 'h1', 'grade': 'B', 'name': '현미 2kg', 'category': '쌀', 'expires_at': NOW + 300 * 3600}]
    p = {'R1': {'r1': {'ask': 16090, 'food': True}}, 'H1': {'h1': {'ask': 7000, 'food': True}}}
    box = {'state': {}, 'lp': {}, 'lpw': 0, 'mode': 'fail', 'posts': 0}

    class H:
        @staticmethod
        def get(url, **kw):
            if url.endswith('/api/restock'):
                return R(200, {'now': NOW})
            if url.endswith('/api/inventory'):
                return R(200, {'units': u})
            if url.endswith('/api/forum'):
                return R(200, {'posts': []})
            return R(404, {})
        @staticmethod
        def post(url, **kw):
            box['posts'] += 1
            if box['mode'] == 'fail':
                return R(500, {'error': 'x'})
            if box['mode'] == 'noid':
                return R(201, {})
            return R(201, {'id': 'c1'})

    def save(s):
        box['state'] = dict(s)
        return True

    def savelp(k, d):
        box['lpw'] += 1
        box['lp'] = dict(d)
        return True
    try:
        g['httpx'] = H
        g['load_prices'] = lambda: p
        g['load_nstate'] = lambda: box['state']
        g['save_nstate'] = save
        g['load_village'] = lambda k: {'part': '밤', 'weather': '비'}
        g['load_reservations'] = lambda: {}
        g['load_lastpost'] = lambda k=None: box['lp']
        g['save_lastpost'] = savelp
        rd = run({'dry_run': True}, kit)
        assert rd['ok'] and rd['posted'] is False and box['posts'] == 0 and box['lpw'] == 0 and box['state'] == {}, rd
        rf = run({}, kit)
        assert rf['ok'] is False and rf['posted'] is False and box['lpw'] == 0 and box['state'] == {}, rf
        box['mode'] = 'noid'
        rn = run({}, kit)
        assert rn['posted'] and rn['confirmed'] is False and box['lpw'] == 0 and 'last_text' not in box['state'], rn
        box['state'] = {}
        box['mode'] = 'ok'
        rc = run({}, kit)
        assert rc['posted'] and rc['confirmed'] and box['lpw'] == 1 and box['lp']['text'] == rc['text'], rc
        assert box['lp']['skus'] == ['H1', 'R1'] and box['state']['last_text'] == rc['text'], box
        T = rc['text']
        g['plan16'] = lambda gr, v, k: (T, [], [], [])
        box['state'] = {}
        box['lp'] = {'text': T, 'skus': ['H1', 'R1'], 'at': NOW - 50}
        ru = run({}, kit)
        assert ru['ok'] is True and ru['posted'] is False and ru['reason'] == 'unchanged' and box['posts'] == 3, ru
        box['lp'] = {'text': T, 'skus': ['H1', 'R1'], 'at': NOW - 400}
        rv = run({'dry_run': True}, kit)
        assert rv['ok'] and rv['text'] != T and len(rv['text']) <= 160 and '비' in rv['text'], rv
        assert '장날' not in rv['text'] and '월급날' not in rv['text'] and box['lpw'] == 1, rv
    finally:
        g.update(old)
