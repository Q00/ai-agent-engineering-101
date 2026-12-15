def test(run, kit):
    """Offline: the market and the lost-deal log are fakes; nothing is written."""
    g = run.__globals__
    now = g['_clock']()
    CAT = [
        {'sku': 'G-ramen', 'kind': 'food', 'name': '농심 신라면 120g 5개입', 'category': '식품>면>라면', 'list_price': 4500, 'shelf_hours': 400},
        {'sku': 'G-ramen2', 'kind': 'food', 'name': '오뚜기 진라면 매운맛 멀티팩 120g 5개', 'category': '식품>면>라면', 'list_price': 4200, 'shelf_hours': 400},
        {'sku': 'G-mack', 'kind': 'food', 'name': '손질 고등어 1손 600g', 'category': '식품>수산', 'list_price': 9900, 'shelf_hours': 48},
        {'sku': 'G-flat', 'kind': 'food', 'name': '국내산 손질 두절 가자미 4미 1팩', 'category': '식품>수산', 'list_price': 15000, 'shelf_hours': 48},
        {'sku': 'G-egg', 'kind': 'food', 'name': '무항생제 계란 20구', 'category': '식품>계란', 'list_price': 12000, 'shelf_hours': 168},
        {'sku': 'N-phone', 'kind': 'goods', 'name': '스마트폰 본체', 'category': '디지털', 'list_price': 900000},
    ]
    INV = {'balance': 4600000, 'restock': {'open': True}, 'units': [
        {'unit': 'u1', 'sku': 'G-egg'},                                     # eggs in stock: an egg ask is not a fetch
        {'unit': 'u2', 'sku': 'G-mack', 'expires_at': now - 60}]}           # spoiled mackerel is not stock
    LOST = [
        {'ts': now - 600, 'customer': 'a', 'item': '라면', 'sku': '라면', 'reason': '재고없음', 'grade_stock': '재고 0'},
        {'ts': now - 500, 'customer': 'b', 'item': '봉지라면', 'reason': '재고없음', 'grade_stock': '재고 0'},
        {'ts': now - 400, 'customer': 'c', 'item': '라면', 'reason': '재고없음', 'grade_stock': '재고 0'},
        {'ts': now - 300, 'customer': 'd', 'item': '손질 고등어', 'reason': '재고없음', 'grade_stock': '재고 0'},
        {'ts': now - 200, 'customer': 'e', 'item': '국내산 손질 두절 가자미 4미 1팩', 'sku': 'G-flat', 'reason': '재고없음', 'grade_stock': '재고 0'},
        {'ts': now - 100, 'customer': 'f', 'item': '계란 20구', 'reason': '재고없음', 'grade_stock': '재고 0'},
        {'ts': now - 100, 'customer': 'g', 'item': '스마트폰 본체', 'reason': '재고없음', 'grade_stock': '재고 0'},
        {'ts': now - 50, 'customer': 'h', 'item': '두부', 'reason': '다른 손님 결제서 예약으로 발급 거절', 'grade_stock': 'A등급 재고 확인'},
        {'ts': now - 30 * 3600, 'customer': 'i', 'item': '커피', 'reason': '재고없음', 'grade_stock': '재고 0'},
        {'ts': float('nan'), 'customer': 'j', 'item': '커피', 'reason': '재고없음', 'grade_stock': '재고 0'},   # bad row: skipped
        {'ts': now - 20, 'customer': '', 'item': '두절 가자미 4미', 'reason': '재고없음', 'grade_stock': '재고 0'},  # same SKU as G-flat
    ]
    saved = {k: g[k] for k in ('fetch', 'read_lost', 'market_sold')}
    try:
        g['fetch'] = lambda base, token: (CAT, {'surge': [{'sku': 'G-ramen2'}]}, INV)
        g['read_lost'] = lambda path=None: LOST
        g['market_sold'] = lambda path=None: {'G-ramen2': 5}          # the market sells this one: it ranks first

        class K:
            market, testing = 'https://market.example', True
            def token(self, role): return 'offline'
        r = run({}, K())
        cands = r['candidates']
        assert r['balance'] == 4600000 and all(x['list_price'] > 3000 for x in cands), cands
        assert [x['surge'] for x in cands] == sorted(x['surge'] for x in cands), cands   # surge last
        asked = r['customer_asked_out_of_stock']
        assert isinstance(asked, list), asked
        names = {x['asked'][0]: x for x in asked}
        # asks in other words for the same SKU are one entry (라면 a,c + 봉지라면 b); ranked by market sales
        ramen = names['라면']
        assert ramen['asked'] == ['라면', '봉지라면'] and ramen['customers'] == 3 and ramen['asks'] == 3, ramen
        assert ramen['buy_options'][0]['sku'] == 'G-ramen2' and ramen['buy_options'][0]['market_sold'] == 5
        assert ramen['buy_options'][1]['sku'] == 'G-ramen' and '_who' not in ramen
        # spoiled units are not stock, so the mackerel ask stays; a catalog SKU in the log is taken as is
        assert names['손질 고등어']['buy_options'][0]['sku'] == 'G-mack'
        flat_e = [x for x in asked if x['buy_options'][0]['sku'] == 'G-flat'][0]
        assert flat_e['asks'] == 2 and flat_e['customers'] == 1, flat_e        # blank customer not counted
        # food we hold now, non-food, asks that were not about stock and asks older than LOOKBACK_H are left out
        flat = [o['sku'] for x in asked for o in x['buy_options']]
        assert 'G-egg' not in flat and 'N-phone' not in flat, flat
        assert not any('두부' in x['asked'] or '커피' in x['asked'] for x in asked)
        assert all(x['buy_options'][0]['we_hold'] == 0 for x in asked)
        assert r['inventory_ok'] is True
        # one SKU is listed once even when it is asked for in different words
        tops = [x['buy_options'][0]['sku'] for x in asked]
        assert len(tops) == len(set(tops)) and tops.count('G-flat') == 1, tops
        # merged entries keep the latest ask time; odd rows are skipped one by one; long text stays fast
        import time as _t
        assert ramen['last_asked'] == _t.strftime('%m-%d %H:%M', _t.localtime(now - 400)), ramen
        many = LOST + [{'ts': 10 ** 400, 'customer': 'x', 'item': '라면', 'reason': '재고없음'}] + [
            {'ts': now - 5, 'customer': 'c%d' % i, 'item': '가나다라마바사아자차카타파하' * 40 + str(i), 'reason': '재고없음'} for i in range(40)] + [
            {'ts': now - 5, 'customer': 'w%d' % i, 'item': '가나다라' + ' ' * (i + 1) + '마바사아' + '파' * i, 'reason': '재고없음'} for i in range(2500)]
        g['read_lost'] = lambda path=None: many
        CAT.extend({'sku': 'G-x%d' % i, 'kind': 'food', 'name': '상품 이름 가나다 %d 번째 포장' % i, 'list_price': 5000} for i in range(4000))
        t0 = _t.time()
        r = run({}, K())
        assert isinstance(r['customer_asked_out_of_stock'], list) and _t.time() - t0 < 8, _t.time() - t0
        del CAT[6:]
        # a broken log reader does not hide the catalog
        g['read_lost'] = lambda path=None: (_ for _ in ()).throw(ValueError('bad'))
        r = run({}, K())
        assert 'error' in r['customer_asked_out_of_stock'] and r['candidates']
        # no log file yet: an empty list
        g['read_lost'] = saved['read_lost']
        assert g['read_lost']('logs/no-such-file.jsonl') == []
        assert saved['market_sold']('ops/no-such-file.json') == {}
    finally:
        g.update(saved)
    return 'ok'
