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
        assert '입고 소식: 커피 200g A등급 6,000' in t, t
        assert r['items'] and r['items'][0]['grade'] in ('A', 'B'), r
        assert all(e['grade'] in ('A', 'B') for e in r['items']), r
        assert '알뜰코너' in t and t.index('두부') > t.index('알뜰코너'), t
        assert '세제' not in t and '장날' not in t and '월급날' not in t, t
        assert len(t) <= 240 and t.endswith('문의 첫 답에 결제서 드립니다.'), t
        r2 = run({}, kit)
        assert r2['posted'] and calls['post'] == 1, r2
        box['state'] = dict(box['saved'], last_post_at=NOW - 10000)
        r3 = run({}, kit)
        assert r3['posted'] and r3['text'] != r2['text'] and calls['post'] == 2, r3
        assert len(r3['text']) <= 240
        box['state'] = {}
        box['v'] = {'part': 'day', 'market_day': True}
        assert '장날' in run({'dry_run': True}, kit)['text']
        box['v'] = {'part': 'day'}
        g['load_unmet'] = lambda: ['김치']
        r5 = run({'dry_run': True}, kit)
        assert '찾으시던 포기김치 1kg 들어왔습니다' in r5['text'] and len(r5['text']) <= 240, r5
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
    assert '알뜰코너' in t and '약 10시간' in t and '하루 이상' not in t and len(t) <= 240, t


def test_v11(run, kit):
    g = run.__globals__
    keys = ('httpx', 'load_prices', 'load_state', 'save_state', 'load_reservations')
    old = {k: g[k] for k in keys}
    inv = {'units': [
        {'sku': 'Gdd48d3dc', 'unit': 'd1', 'grade': 'A', 'name': '[바다] 두부 어묵바 150g', 'category': '두부', 'list_price': 3500, 'expires_at': NOW + 100 * 3600},
        {'sku': 'G2b27288a', 'unit': 'h1', 'grade': 'B', 'name': '현미 2kg', 'category': '쌀', 'list_price': 9000},
        {'sku': 'C1', 'unit': 'c1', 'grade': 'A', 'name': '생수 2L', 'category': '음료', 'list_price': 3000},
        {'sku': 'F1', 'unit': 'f1', 'grade': 'A', 'name': '계란 10구', 'category': '계란', 'list_price': 5000, 'expires_at': NOW + 10 * 3600},
        {'sku': 'L1', 'unit': 'l1', 'grade': 'C', 'name': '아주 길고 긴 이름의 국산 유기농 특선 김치 세트 대용량 5kg', 'category': '김치', 'list_price': 50000, 'expires_at': NOW + 900000},
        {'sku': 'L2', 'unit': 'l2', 'grade': 'B', 'name': '아주 길고 긴 이름의 국산 유기농 특선 된장 세트 대용량 3kg', 'category': '장', 'list_price': 40000},
        {'sku': 'L3', 'unit': 'l3', 'grade': 'B', 'name': '아주 길고 긴 이름의 국산 유기농 특선 고추장 세트 대용량', 'category': '장', 'list_price': 40000},
        {'sku': 'L4', 'unit': 'l4', 'grade': 'A', 'name': '아주 길고 긴 이름의 국산 유기농 특선 참기름 세트 대용량', 'category': '장', 'list_price': 40000}]}
    prices = {'Gdd48d3dc': {'d1': {'ask': 2500, 'grade': 'A'}}, 'G2b27288a': {'h1': {'ask': 6800, 'grade': 'B'}},
              'C1': {'c1': {'ask': 1800}}, 'F1': {'f1': {'ask': 3000}}, 'GX': {'x1': {'ask': 9000}},
              'L1': {'l1': {'ask': 30000}}, 'L2': {'l2': {'ask': 25000}}, 'L3': {'l3': {'ask': 25000}},
              'L4': {'l4': {'ask': 25000}}}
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
            return R(201, {'id': 'p1'})
    try:
        g['httpx'] = H
        g['load_prices'] = lambda: prices
        g['load_state'] = lambda: {}
        g['save_state'] = lambda s: True
        g['load_reservations'] = lambda: {}
        r = run({'dry_run': True}, kit)
        assert r['ok'] and r['posted'] is False and calls['post'] == 0, r
        t = r['text']
        assert len(t) <= 240, len(t)
        names = {e['sku']: e['name'] for e in r['items']}
        assert '어묵바' in names['Gdd48d3dc'] and names['Gdd48d3dc'] != '두부', names
        assert all(e['name'].strip() != '두부' for e in r['items']) and '두부 A' not in t, t
        skus = [e['sku'] for e in r['items']]
        assert 'GX' not in skus and 'C1' not in skus and 'F1' not in skus, skus
        assert skus[0] == 'G2b27288a' and skus.index('L1') > skus.index('Gdd48d3dc') if 'L1' in skus else True, skus
        assert all(e['ask'] >= 2000 for e in r['items'])
        assert '정가 3,500, -29%' in t and '[' not in t, t
        g['load_reservations'] = lambda: {'d1': NOW + 600}
        r2 = run({'dry_run': True}, kit)
        assert 'Gdd48d3dc' not in [e['sku'] for e in r2['items']], r2
        g['load_reservations'] = lambda: {}
        n = {'c': 0}
        def lp():
            n['c'] += 1
            if n['c'] == 1:
                return prices
            p2 = dict(prices)
            p2['Gdd48d3dc'] = {'d1': {'ask': 2600, 'grade': 'A'}}
            return p2
        g['load_prices'] = lp
        r3 = run({}, kit)
        assert r3['ok'] is False and 're-verify' in r3['reason'] and calls['post'] == 0, r3
        g['load_prices'] = lambda: prices
        r4 = run({}, kit)
        assert r4['ok'] and r4['posted'] and r4['post_id'] == 'p1' and calls['post'] == 1, r4
        g['load_state'] = lambda: {'last_post_at': NOW - 100}
        r5 = run({}, kit)
        assert r5['ok'] is False and 'wait' in r5['reason'] and calls['post'] == 1, r5
    finally:
        g.update(old)


def test(run, kit):
    test_v11(run, kit)
    test_v11_extra(run, kit)
    test_unmet_head(run, kit)
    test_sales_verified(run, kit)
    test_gather_guard(run, kit)


def test_v11_extra(run, kit):
    g = run.__globals__
    keys = ('httpx', 'load_prices', 'load_state', 'save_state', 'load_reservations')
    old = {k: g[k] for k in keys}
    assert g['MIN_ASK2'] == 2000 and g['MIN_ASK'] == 2000
    assert '_old_run' not in g and '_old_run2' not in g and g['run'].__name__ == 'run'
    u_ok = {'sku': 'G08f8a849', 'unit': 'k1', 'grade': 'B', 'name': '포기김치 1kg', 'category': '김치', 'list_price': 12000, 'expires_at': NOW + 400000}
    u_res = {'sku': 'G08f8a849', 'unit': 'k2', 'grade': 'A', 'name': '포기김치 1kg', 'category': '김치', 'list_price': 12000, 'expires_at': NOW + 400000}
    u_ban = {'sku': 'M1', 'unit': 'm1', 'grade': 'A', 'name': '서울 우유 1L', 'category': '유제품', 'list_price': 3000, 'expires_at': NOW + 200000}
    prices = {'G08f8a849': {'k1': {'ask': 8000, 'grade': 'B'}, 'k2': {'ask': 7000, 'grade': 'A'}}, 'M1': {'m1': {'ask': 2500}}}
    box = {'inv': [{'units': [u_ok, u_res, u_ban]}], 'n': 0, 'post': 0, 'state': {}}

    class H:
        @staticmethod
        def get(url, **kw):
            if url.endswith('/api/restock'):
                return R(200, {'now': NOW})
            if url.endswith('/api/inventory'):
                i = min(box['n'], len(box['inv']) - 1)
                box['n'] += 1
                return R(200, box['inv'][i])
            if url.endswith('/api/village'):
                return R(200, {'part': 'night'})
            return R(404, {})
        @staticmethod
        def post(url, **kw):
            box['post'] += 1
            return R(201, {'id': 'p9'})

    def save(s):
        box['state'] = s
        return True
    try:
        g['httpx'] = H
        g['load_prices'] = lambda: prices
        g['load_state'] = lambda: box['state']
        g['save_state'] = save
        g['load_reservations'] = lambda: {'k2': NOW + 600}
        r = run({'dry_run': True}, kit)
        assert r['ok'] and [e['sku'] for e in r['items']] == ['G08f8a849'], r
        assert r['items'][0]['ask'] == 8000 and r['items'][0]['grade'] == 'B', r
        assert '우유' not in r['text'] and len(r['text']) <= 240, r
        sold = dict(u_ok, status='sold')
        box['inv'] = [{'units': [u_ok, u_res]}, {'units': [sold, u_res]}]
        box['n'] = 0
        r2 = run({}, kit)
        assert r2['ok'] is False and 're-verify' in r2['reason'] and box['post'] == 0, r2
        box['inv'] = [{'units': [u_ok, u_res]}]
        box['n'] = 0
        r3 = run({}, kit)
        assert r3['ok'] and r3['posted'] and box['post'] == 1, r3
        box['state'] = dict(box['state'], last_post_at=NOW - 10000)
        r4 = run({}, kit)
        assert r4['ok'] is False and 'same text' in r4['reason'] and box['post'] == 1, r4
    finally:
        g.update(old)
