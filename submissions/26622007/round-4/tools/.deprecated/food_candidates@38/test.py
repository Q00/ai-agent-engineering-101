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
    saved = {k: g[k] for k in ('fetch', 'read_lost', 'market_sold', 'own_sold')}
    saved['margin_data'], saved['pc_quote'] = g.get('margin_data'), g.get('pc_quote')
    g['margin_data'] = lambda: ({}, {})              # offline: no goods_pick unless a test says so (nonfood2-1202)
    g['own_sold'] = lambda path=None, now=None: {}
    saved['served'] = g.get('served', g.get('_served_real'))   # put back after the test: the live tool reads sales
    g['served'] = lambda now=None, **k: {}                # offline: no sale meets an ask unless a test says so
    saved['ours'] = g.get('ours', g.get('_ours_real'))         # the same for our buy/sale/expiry history
    g['ours'] = lambda now=None, **k: {}
    try:
        g['fetch'] = lambda base, token: (CAT, {'surge': [{'sku': 'G-ramen2'}]}, INV)
        g['read_lost'] = lambda path=None: LOST
        g['market_sold'] = lambda path=None: {'G-ramen2': 5}          # the market sells this one: it ranks first

        class K:
            market, testing = 'https://market.example', True
            def token(self, role): return 'offline'
        r = run({}, K())
        cands = r['candidates']
        # 11/27 (purchase-gate-audit D-4): every food is a candidate, not only six words above 3,000; essentials first
        skus = [x['sku'] for x in cands]
        assert r['balance'] == 4600000 and {'G-mack', 'G-flat', 'G-egg', 'G-ramen'} <= set(skus) and 'N-phone' not in skus, cands
        assert skus.index('G-egg') < skus.index('G-flat'), skus
        CAT.append({'sku': 'G-tofu-cheap', 'kind': 'food', 'name': '국산콩 두부 300g', 'category': '식품>두부', 'list_price': 2500, 'shelf_hours': 120})
        assert 'G-tofu-cheap' in [x['sku'] for x in run({}, K())['candidates']]
        CAT.pop()
        # with far more essentials than fit, other foods still show: every third row, market best sellers first
        many = [{'sku': 'G-milk%d' % i, 'kind': 'food', 'name': '우유 1L %d' % i, 'category': '식품', 'list_price': 9000 + i} for i in range(200)]
        CAT.extend(many)
        g['market_sold'] = lambda path=None: {'G-flat': 9, 'G-ramen2': 5}
        top = [x['sku'] for x in run({}, K())['candidates']]
        assert top[:3] == ['G-egg', 'G-milk199', 'G-flat'] and 'G-mack' in top[:9], top[:9]
        del CAT[-200:]
        g['market_sold'] = lambda path=None: {'G-ramen2': 5}
        assert [x['surge'] for x in cands] == sorted(x['surge'] for x in cands), cands   # surge last
        asked = r['customer_asked_out_of_stock']
        assert isinstance(asked, list), asked
        names = {x['asked'][0]: x for x in asked}
        # asks in other words for the same SKU are one entry (라면 a,c + 봉지라면 b); the name with fewer words the
        # customer did not write (매운맛, 멀티팩 ...) ranks before the one the market sells more
        ramen = names['라면']
        assert ramen['asked'] == ['라면', '봉지라면'] and ramen['customers'] == 3 and ramen['asks'] == 3, ramen
        assert ramen['buy_options'][0]['sku'] == 'G-ramen' and ramen['buy_options'][1]['sku'] == 'G-ramen2', ramen
        assert ramen['buy_options'][1]['market_sold'] == 5 and '_who' not in ramen
        assert ramen['buy_options'][0]['pack'] == '5개입' and ramen['buy_options'][0]['pack_size'] == 5, ramen
        # spoiled units are not stock, so the mackerel ask stays; a catalog SKU in the log is taken as is
        assert names['손질 고등어']['buy_options'][0]['sku'] == 'G-mack'
        flat_e = [x for x in asked if x['buy_options'][0]['sku'] == 'G-flat'][0]
        assert flat_e['asks'] == 2 and flat_e['customers'] == 1, flat_e        # blank customer not counted
        # non-food, asks that were not about stock and asks older than LOOKBACK_H are left out; food we hold now stays
        # listed, marked held (it was dropped before 11/27: a wrong match then was a buy not made)
        flat = [o['sku'] for x in asked for o in x['buy_options']]
        assert 'N-phone' not in flat, flat
        assert not any('두부' in x['asked'] or '커피' in x['asked'] for x in asked)
        egg = [x for x in asked if x['buy_options'][0]['sku'] == 'G-egg']
        assert len(egg) == 1 and egg[0]['held'] == [{'sku': 'G-egg', 'pack': '20구', 'we_hold': 1}], egg
        assert all(x['buy_options'][0]['we_hold'] == 0 for x in asked if x is not egg[0])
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
        # the kit cuts at 6,000 characters and messages that came meanwhile go after the result (11/26 10:01, 11:24)
        n = len(g['json'].dumps(r, ensure_ascii=False, default=str))
        assert n <= 5900 and r['note'] and r['customer_asked_out_of_stock'], n
        assert list(r).index('note') < list(r).index('customer_asked_out_of_stock'), list(r)   # the note is never the cut part
        big = {'note': 'n', 'customer_asked_out_of_stock': [{'asked': ['쌀%d' % i], 'buy_options': [{'name': '가' * 300}]}
                                                            for i in range(20)],
               'candidates': [{'name': '나' * 100} for _ in range(80)]}
        f = g['fit'](big)
        assert len(g['json'].dumps(f, ensure_ascii=False)) <= 5900 and f['more_candidates'] and f['more_asked'] > 0, f.keys()
        assert f['customer_asked_out_of_stock'][0]['asked'] == ['쌀0']                         # the most asked stay
        del CAT[6:]
        # a broken log reader does not hide the catalog
        g['read_lost'] = lambda path=None: (_ for _ in ()).throw(ValueError('bad'))
        r = run({}, K())
        assert 'error' in r['customer_asked_out_of_stock'] and r['candidates']
        # no log file yet: an empty list
        g['read_lost'] = saved['read_lost']
        assert g['read_lost']('logs/no-such-file.jsonl') == []
        assert saved['market_sold']('ops/no-such-file.json') == {}
        _test_match_refuse_pack(g, K, now)
        _test_held(g, K, now)
        _test_plain_tofu(g, K, now)
        _test_tofu_unit_1202(g, K, now)
        _test_ours(g, K, now)
        _test_margin_picks(g, K, now)
        _test_goods_pick(g, K, now)
        _test_goods_fast_pick(g, K, now)
        _test_missed_demand(g, K, now)
    finally:
        g.update(saved)
        if saved['served'] is None:
            g.pop('served', None)
        if saved['ours'] is None:
            g.pop('ours', None)
    assert g.get('served') is g.get('_served_real'), 'served() not put back'
    assert g.get('ours') is g.get('_ours_real'), 'ours() not put back'
    return 'ok'


def _test_match_refuse_pack(g, K, now):
    """Name match before sales, refused substitutes, pack sizes and small-pack asks (11/26 생깻잎 → 생깻잎김치)."""
    f = lambda sku, name: {'sku': sku, 'kind': 'food', 'name': name, 'category': '식품', 'list_price': 9900, 'shelf_hours': 48}
    CAT = [f('G-kkimchi', '생깻잎김치 1kg'), f('G351493cf', '셰프애찬 마늘밤깻잎김치600g/팩'),
           f('G4a5dfb19', '[마녀바스켓] 밥도둑 깻잎무침 1kg'),
           f('G-zuk1', '국내산 애호박 1개'), f('G-zuk2', '[산지직송] 애호박 2kg'), f('G-zukjeon', '애호박전 반찬 300g'),
           f('G-mack', '손질 고등어 1손 600g'), f('G-mackstew', '고등어김치찌개 밀키트 800g'),
           f('G0dc76743', '2026년 햅쌀 국산 백미 쌀 5kg 상등급'), f('G281176ec', '2026년 햅쌀 국산 백미 쌀 10kg (5kgX2봉) 상등급'),
           f('G3c4127d8', '2026년 햅쌀 국산 백미 쌀 2kg 소포장 상등급'), f('G0c699766', '26년산 새청무 특등급 단일품종 20kg 쌀 백미'),
           f('G-ricens', '햅쌀 국산 백미 상등급'),
           f('G-tofu1', '풀무원 두부 300g'), f('G-tofu2', '종가집 두부 300g'),
           f('G476cc094', '외갓집 송탄 서정리 부대찌개 1kg x 2팩 (라면사리 2개)'), f('G18c3a609', '삼양 라면 120g X 20봉')]
    SOLD = {'G-kkimchi': 0, 'G-zukjeon': 9, 'G-mackstew': 9, 'G281176ec': 7, 'G0c699766': 8, 'G-ricens': 9, 'G-tofu2': 3}
    row = lambda who, item, msg, wanted='1개': {'ts': now - 60, 'customer': who, 'item': item, 'sku': item, 'wanted': wanted,
                                                'grade_stock': '재고 0', 'last_message': msg, 'reason': '재고없음', 'by': 'restock_shoutout'}
    g['fetch'] = lambda base, token: (CAT, {'surge': []}, {'balance': 1, 'units': []})
    g['market_sold'] = lambda path=None: SOLD

    def ask(rows):
        g['read_lost'] = lambda path=None: rows
        return g['run']({}, K())

    # 1) the 11/26 case: two customers refuse anything but 생깻잎, one does not. The refusing asks are their own entry with
    #    no buy_options (no catalog name is only 생깻잎), so they are never the reason to buy 생깻잎김치.
    r = ask([row('김소심-58cb', '생깻잎', '깻잎지 담글 생깻잎을 찾습니다. 생깻잎 외 품목은 원치 않음.'),
             row('박단호-11aa', '생깻잎', '양념 깻잎지나 다른 채소는 대신 사지 않겠습니다.'),
             row('이보통-22bb', '생깻잎', '생깻잎 있나요?')])
    asked = r['customer_asked_out_of_stock']
    refused = [e for e in asked if e.get('substitutes_refused')]
    assert len(refused) == 1 and refused[0]['buy_options'] == [] and refused[0]['customers'] == 2, asked
    assert 'substitutes_refused' in refused[0]['note'] and refused[0]['asked'] == ['생깻잎'], refused
    plain = [e for e in asked if not e.get('substitutes_refused')]
    assert len(plain) == 1 and plain[0]['customers'] == 1 and plain[0]['buy_options'], asked
    assert all(e['customers'] == 1 for e in asked if any(o['sku'] == 'G-kkimchi' for o in e['buy_options'])), asked
    note = r['note']
    assert 'buy_options' in note and 'small_pack_asked' in note and 'substitutes_refused' in note, note

    # 2) a refusing ask gets no name with something glued onto the customer's word ('애호박전'),
    #    even when a longer name sells more
    for msg in ('애호박 말고는 안 사요', '대체품 사절입니다', '대체품은 싫어요', '대체 안 됩니다',
                '애호박 외 품목은 원치 않음', '다른 반찬은 사지 않겠습니다'):
        e = ask([row('최애호', '애호박', msg)])['customer_asked_out_of_stock']
        assert len(e) == 1 and e[0].get('substitutes_refused') is True, (msg, e)
        assert [o['sku'] for o in e[0]['buy_options']] == ['G-zuk1', 'G-zuk2'], (msg, e)
    for msg in ('애호박 있나요? 차량용은 원치 않음.', '컵라면 말고 봉지라면을 찾아요', '대체 가능하면 알려주세요',
                '신선 애호박만 원함.', '애호박만 찾아요', '계란 한 판만 원해요', '두부 한 모만 찾아요', '백미 조금만 찾아요'):   # amounts (r1 C1)
        e = ask([row('최애호', '애호박', msg)])['customer_asked_out_of_stock']
        assert len(e) == 1 and not e[0].get('substitutes_refused'), (msg, e)
        assert 'G-zukjeon' in [o['sku'] for o in e[0]['buy_options']], (msg, e)       # a near match is still offered

    # 2b) refused, but the exact item carries an origin or brand: it is still bought (review r1 I2)
    CAT.append(f('G-kkae', '충남 금산 생깻잎 200g'))
    e = ask([row('김소심-58cb', '생깻잎', '생깻잎 외 품목은 원치 않음.')])['customer_asked_out_of_stock']
    assert e[0].get('substitutes_refused') and [o['sku'] for o in e[0]['buy_options']] == ['G-kkae'], e
    CAT.pop()
    CAT.extend([f('G-milk', '[서울우유] 흰우유 1L'), f('G-garlic', '깐마늘 1kg'), f('G-garjang', '마늘장아찌 500g')])
    e = ask([row('k', '우유', '우유만요, 다른 건 원치 않아요')])['customer_asked_out_of_stock']
    assert [o['sku'] for o in e[0]['buy_options']] == ['G-milk'], e               # r2 I-2: 흰우유 is milk
    e = ask([row('k', '마늘', '대체품 사절')])['customer_asked_out_of_stock']
    assert [o['sku'] for o in e[0]['buy_options']] == ['G-garlic'], e             # 깐마늘 yes, 마늘장아찌 no
    del CAT[-3:]
    # r4 I1: real names that end in descriptors stay for a refusing ask (best_sellers_data.json names)
    CAT.extend([f('G-soy', '1.맛있는 두유 GT 담백한맛/검은콩 190ml x 24개'), f('G-ban', '델몬트 바나나 2송이 2.6kg내외'),
                f('G-yog', '그릭요거트 플레인 400g'), f('G-egg30', '계란 30구 특란')])
    for item, sku in (('두유', 'G-soy'), ('바나나', 'G-ban'), ('요거트', 'G-yog'), ('계란', 'G-egg30')):
        e = ask([row('k', item, '대체품 사절')])['customer_asked_out_of_stock']
        assert sku in [o['sku'] for o in e[0]['buy_options']], (item, e)
    del CAT[-4:]
    # r5 I1: part of the customer's word is not the item (양념깻잎 for 생깻잎, 돼지고기 for 소고기)
    CAT.extend([f('G-yang', '온밀담 양념깻잎 1kg+1kg 국내제조 HACCP/ GS단독'), f('G-pork', '찌개용 돼지고기 500g'),
                f('G-beef', '국내산 소고기 국거리 300g'), f('G-gtmilk', '1.맛있는우유GT 고소한저지방 190ml x 24개')])
    e = ask([row('김소심-58cb', '생깻잎', '생깻잎 외 품목은 원치 않음.')])['customer_asked_out_of_stock']
    assert 'G-yang' not in [o['sku'] for o in e[0]['buy_options']], e
    e = ask([row('k', '소고기', '대체품 사절')])['customer_asked_out_of_stock']
    assert [o['sku'] for o in e[0]['buy_options']] == ['G-beef'], e
    e = ask([row('k', '우유', '대체품 사절')])['customer_asked_out_of_stock']
    assert 'G-gtmilk' in [o['sku'] for o in e[0]['buy_options']], e              # r5 M1: Latin glued on is not a food
    del CAT[-4:]
    # r5 I2: a small amount asked: the single pack before the multi-pack of the same thing
    amount = g['amount']
    assert amount('풀무원 두부 300g×5팩') == (0, 1500) and amount('CJ 햇반 210g x12개') == (0, 2520), amount('CJ 햇반 210g x12개')
    assert amount('2026년 햅쌀 국산 백미 쌀 10kg (5kgX2봉) 상등급') == (0, 10000) and amount('계란 30구')[0] == 1
    CAT.extend([f('G-tofu5', '풀무원 두부 300g×5팩'), f('G-bean10', '무농약 콩나물 300g 10봉'), f('G-bean1k', '무농약 콩나물 1kg')])
    e = ask([row('k', '두부', '혼자라 조금만')])['customer_asked_out_of_stock']
    o = [x['sku'] for x in e[0]['buy_options']]
    assert o.index('G-tofu1') < o.index('G-tofu5'), o
    e = ask([row('k', '콩나물', '소량만')])['customer_asked_out_of_stock']
    o = [x['sku'] for x in e[0]['buy_options']]
    assert o.index('G-bean1k') < o.index('G-bean10'), o
    del CAT[-3:]
    assert amount('[씨제이] 햇반 찰기가득 쌀밥 210g x 12 (1박스)') == (0, 2520), amount('[씨제이] 햇반 찰기가득 쌀밥 210g x 12 (1박스)')
    # r6 I1: one-letter staples get options: 쌀 → 햅쌀·백미쌀 names, never 쌀국수 for a refusing ask
    CAT.extend([f('G-rnood', '쌀국수 밀키트 2인분'), f('G-radish', '제주 무 1개'), f('G-mu', '무말랭이 무침 200g')])
    e = ask([row('d', '쌀 5kg', '쌀 5kg 한 포대 찾습니다')])['customer_asked_out_of_stock']
    o = [x['sku'] for x in e[0]['buy_options']]
    assert o and o[0] == 'G0dc76743' and 'G-rnood' not in o, e                   # the 5kg rice first; 쌀국수 starts with 쌀
    e = ask([row('d', '무', '무 하나요, 다른 건 원치 않음')])['customer_asked_out_of_stock']
    o = [x['sku'] for x in e[0]['buy_options']]
    assert o[0] == 'G-radish' and 'G-mu' not in o, e                             # the word itself first; 무말랭이 never
    # r15: a one-letter item next to a longer word is its own item, bought by its own name, refused on its own
    e = ask([row('a', '유기농 쌀 10kg', '유기농 쌀 10kg'), row('b', '유기농 무', '유기농 무 있나요'), row('c', '유기농 무', '무')])
    e = {x['asked'][0]: x for x in e['customer_asked_out_of_stock']}
    assert set(e) == {'유기농 쌀 10kg', '유기농 무'} and e['유기농 무']['buy_options'][0]['sku'] == 'G-radish', e
    e = ask([row('a', '유기농 쌀', '유기농 쌀. 다른 건 사지 않겠습니다'), row('a', '유기농 무', '유기농 무도')])
    e = {x['asked'][0]: x for x in e['customer_asked_out_of_stock']}
    assert e['유기농 쌀'].get('substitutes_refused') and not e['유기농 무'].get('substitutes_refused'), e
    # r16: a refused one-letter item next to a longer word buys the item itself, never 찹쌀 / 쌀국수 / 단무지
    CAT.extend([f('X-rice4', '유기농 쌀 4kg'), f('X-chap', '유기농 찹쌀 4kg'), f('X-noodle', '유기농 쌀국수 500g'),
                f('X-mu', '유기농 무 1개'), f('X-danmu', '유기농 단무지')])
    for item, want in (('유기농 쌀', 'X-rice4'), ('유기농 무', 'X-mu')):
        e = ask([row('a', item, item + '. 다른 건 안 사요')])['customer_asked_out_of_stock']
        assert [x['sku'] for x in e[0]['buy_options']] == [want], (item, e)
    e = ask([row('a', '유기농 무 좀', '유기농 무 좀')])['customer_asked_out_of_stock']
    assert e[0]['buy_options'][0]['sku'] == 'X-mu', e
    del CAT[-5:]
    # r17: a refused ask finds its item spaced otherwise ('깐마늘' / '깐 마늘', '유기농 쌀' / '유기농쌀'), not 찹쌀 / 쌀국수
    CAT.extend([f('Y-garlic', '깐 마늘 1kg'), f('Y-rice', '유기농쌀 4kg'), f('Y-chap', '유기농찹쌀 4kg'), f('Y-noodle', '유기농쌀국수')])
    for item, want in (('깐마늘', 'Y-garlic'), ('유기농 쌀', 'Y-rice')):
        e = ask([row('a', item, item + '. 다른 건 안 사요')])['customer_asked_out_of_stock']
        assert [x['sku'] for x in e[0]['buy_options']] == [want], (item, e)
    del CAT[-4:]
    # r18: a refused ask is never offered a name its word only straddles, nor a rice noodle
    CAT.extend([f('Z-pear', '나주 배 추석 선물세트 7.5kg'), f('Z-tur', '국산 생 강황 300g'), f('Z-nood', '유기농쌀 국수 500g')])
    for item in ('배추', '생강', '유기농 쌀'):
        e = ask([row('a', item, item + '. 다른 건 안 사요')])['customer_asked_out_of_stock']
        assert not {'Z-pear', 'Z-tur', 'Z-nood'} & {x['sku'] for x in e[0]['buy_options']}, (item, e)
    del CAT[-3:]
    # 14:21 live: '라면' with a small amount asked bought '맛있는라면 115g x 20개' first; the 8-pack goes first now,
    # brand words ('오뚜기') no longer beat the pack size. Same for coffee: 200g before '1L x12'
    CAT.extend([f('L-20', '맛있는라면 115g x 20개'), f('L-40', '[농심] 신라면 120g 1박스 40봉 (멀티팩 5입X8팩)'),
                f('L-8', '오뚜기 마열라면 120g 8개'), f('C-12', '[이디야] 믹스커피 1L x12'),
                f('C-100', '비나카페 아메리카노 블랙커피 100입 200g'), f('C-200', '코델리/헤이즐넛향 원두커피 200g (홀빈 or 분쇄)')])
    e = ask([row('a', '라면', '혼자 먹을 라면 조금만요')])['customer_asked_out_of_stock']
    assert e[0]['small_pack_asked'] and e[0]['buy_options'][0]['sku'] == 'L-8', e
    e = ask([row('a', '커피', '아침에 마실 커피 소포장으로요')])['customer_asked_out_of_stock']
    assert e[0]['buy_options'][0]['sku'] in ('C-100', 'C-200'), e
    # 15:02 live (q5): a name full of other words ('보리차 … 보리 커피') is not bought first for a small 커피 ask,
    # nor a cup noodle soup for 라면
    CAT.extend([f('C-barley', '크라스탄 오르조 유기농 보리차 디카페인 보리 커피 125g 카페인없는 차 임산부'),
                f('L-cup', '컵라면 소컵 농심 사리곰탕 61g 12개')])
    e = ask([row('a', '커피', '아침에 마실 커피 소포장으로요')])['customer_asked_out_of_stock']
    assert e[0]['buy_options'][0]['sku'] in ('C-100', 'C-200'), e
    e = ask([row('a', '라면', '혼자 먹을 라면 조금만요')])['customer_asked_out_of_stock']
    assert e[0]['buy_options'][0]['sku'] == 'L-8', e
    del CAT[-2:]
    # q5 r1 I1: the one-letter path counts extra words like the main path ('2026년 햅쌀 국산 백미 쌀 2kg 소포장' is small)
    CAT.extend([f('S-20', '쌀 20kg'), f('S-10', '백미 쌀 10kg')])
    e = ask([row('a', '쌀', '쌀 조금만 주세요')])['customer_asked_out_of_stock']
    assert e[0]['buy_options'][0]['sku'] == 'G3c4127d8', e
    del CAT[-2:]
    e = ask([row('a', '라면', '라면 있어요?')])['customer_asked_out_of_stock']
    assert not e[0].get('small_pack_asked') and [x['sku'] for x in e[0]['buy_options']][:2] == ['L-40', 'L-20'], e   # as before
    del CAT[-6:]
    # q4 r1 I1: small first never picks another food ('우유 식빵', '쌀 튀밥') over the item itself
    CAT.extend([f('M-1', '서울우유 1L'), f('M-bread', '우유 식빵 400g'), f('M-900', '매일 우유 900ml'),
                f('M-pud', '우유 푸딩 100g x 4개'), f('R-1', '쌀 1kg'), f('R-puff', '현미 쌀 튀밥 50g')])
    e = ask([row('a', '우유', '우유 조금만요')])['customer_asked_out_of_stock']
    assert e[0]['buy_options'][0]['sku'] == 'M-900', e
    e = ask([row('a', '쌀', '쌀 조금만')])['customer_asked_out_of_stock']
    assert e[0]['buy_options'][0]['sku'] != 'R-puff', e
    del CAT[-6:]
    # q4 r2 I1: a use word ('제빵용', '떡국용') is the item itself, also for a refused ask
    CAT.extend([f('U-flour', '곰표 밀가루 강력분 제빵용 1kg'), f('U-beef', '한우 양지 떡국용 300g')])
    for item, want in (('밀가루', 'U-flour'), ('한우 양지', 'U-beef')):
        e = ask([row('a', item, item + '. 다른 건 안 사요')])['customer_asked_out_of_stock']
        assert [x['sku'] for x in e[0]['buy_options']][:1] == [want], (item, e)
    del CAT[-2:]
    del CAT[-3:]
    # r7: '쌀 20kg' (kg is not a word to match) and one-letter asks: the word itself, '양파' only as near for 파
    CAT.extend([f('G-spin', '시금치 1kg'), f('G-onion', '햇양파 3kg'), f('G-saecheong', '독도사랑 새청무 쌀 5kg')])
    for msg in ('쌀 20kg 있어요?', '대체품 사절'):
        e = ask([row('d', '쌀 20kg', msg)])['customer_asked_out_of_stock']
        o = [x['sku'] for x in e[0]['buy_options']]
        assert o and 'G-spin' not in o and 'G-onion' not in o and o[0] == 'G0c699766', (msg, e)   # the 20kg rice
    e = ask([row('d', '파', '대체품은 안 사요')])['customer_asked_out_of_stock']
    assert e[0]['buy_options'] == [] and e[0]['substitutes_refused'], e            # 양파 is not 파
    e = ask([row('d', '파', '파 있어요?')])['customer_asked_out_of_stock']
    assert [x['sku'] for x in e[0]['buy_options']] == ['G-onion'] and e[0]['buy_options'][0]['near'] is True, e
    e = ask([row('d', '무', '무 있어요?')])['customer_asked_out_of_stock']
    assert all(x['near'] for x in e[0]['buy_options']), e                        # 새청무 only as near, named so
    del CAT[-3:]
    # r8: quantity and packaging words ('한 포대', '10키로', '한 박스') are not the item
    CAT.extend([f('G-hb', '[씨제이] 햇반 찰기가득 쌀밥 210g x 12 (1박스)'), f('G-pear', '신고배 5kg'), f('G-salad', '신선한 샐러드채소 1kg')])
    for item, msg in (('쌀 5kg 한 포대', '쌀 5kg 한 포대를 찾습니다'), ('쌀 5kg 한 포대', '대체품 사절'), ('쌀 10키로', '쌀 10키로요')):
        e = ask([row('d', item, msg)])['customer_asked_out_of_stock']
        o = [x['sku'] for x in e[0]['buy_options']]
        assert o and o[0] in ('G0dc76743', 'G281176ec') and 'G-hb' not in o, (item, msg, e)
    e = ask([row('d', '쌀 10키로', '쌀 10키로요')])['customer_asked_out_of_stock']
    assert e[0]['buy_options'][0]['sku'] == 'G281176ec', e                       # 10키로 is 10kg
    e = ask([row('d', '배 한 박스', '배 한 박스')])['customer_asked_out_of_stock']
    o = [x['sku'] for x in e[0]['buy_options']]
    assert 'G-hb' not in o and o[0] == 'G-pear' and e[0]['buy_options'][0].get('near'), e   # 신고배: near, 햇반 never
    e = ask([row('d', '무 한 개', '무 한 개')])['customer_asked_out_of_stock']
    assert 'G-salad' not in [x['sku'] for x in e[0]['buy_options']], e          # '신선한' is not 무
    del CAT[-3:]
    # r10 I2: letters before the customer's word (자반고등어) are not another food; the size asked (1손) decides
    CAT.extend([f('G-mack10', '순천만수산 국내산 고등어 140-160g x 10팩'), f('G-jaban', 'Fresh 노르웨이산 자반고등어 /1손 (2미) / 대 / 800g 내외')])
    e = ask([row('a', '고등어 1손', '고등어 1손 있어요?')])['customer_asked_out_of_stock']
    assert e[0]['buy_options'][0]['sku'] in ('G-mack', 'G-jaban') and 'list_price' not in e[0]['buy_options'][1], e
    e = ask([row('a', '고등어 1손', '고등어 1손'), row('b', '손질 고등어 한 마리', '혼자 먹을 손질 고등어 한 마리')])
    e = e['customer_asked_out_of_stock']
    assert len(e) == 1 and e[0]['customers'] == 2 and e[0]['buy_options'][0]['sku'] != 'G-mack10', e   # one item (r11)
    # r12 I-1: different sizes of the same item stay apart, each buying its own size; no size joins the one sized ask
    e = ask([row('a', '백미 20kg', '백미 20kg 있나요'), row('b', '백미 2kg', '혼자라 조금만, 백미 2kg 원함'),
             row('c', '백미', '백미 있어요?')])['customer_asked_out_of_stock']
    first = {x['asked'][0]: x['buy_options'][0]['sku'] for x in e}
    assert len(e) == 3 and first['백미 20kg'] == 'G0c699766' and first['백미 2kg'] == 'G3c4127d8', e   # two sizes: 'c' apart
    e = ask([row('a', '백미 2kg', '백미 2kg 있나요'), row('c', '백미', '백미 있어요?')])['customer_asked_out_of_stock']
    assert len(e) == 1 and e[0]['customers'] == 2 and e[0]['buy_options'][0]['sku'] == 'G3c4127d8', e
    # r13: a refusal covers that customer's ask of every size; how many ('2마리') does not split an item
    e = ask([row('a', '백미 20kg', '백미 20kg 있나요'), row('a', '백미 2kg', '없으면 2kg. 다른 건 안 사요')])
    e = e['customer_asked_out_of_stock']
    assert e and all(x.get('substitutes_refused') for x in e), e
    e = ask([row('a', '고등어 1손', '고등어 1손'), row('b', '고등어 2마리', '고등어 2마리요'),
             row('c', '손질 고등어 한 마리', '손질 고등어 한 마리')])['customer_asked_out_of_stock']
    assert len(e) == 1 and e[0]['customers'] == 3, e
    # r14: one-letter staples group and refuse by their letters too
    e = ask([row('b', '쌀 20kg', '쌀 20kg 주세요'), row('c', '쌀', '쌀 있어요?')])['customer_asked_out_of_stock']
    assert len(e) == 1 and e[0]['customers'] == 2 and e[0]['buy_options'][0]['sku'] == 'G0c699766', e
    e = ask([row('a', '쌀 20kg', '쌀 20kg. 다른 건 안 사요'), row('a', '쌀', '쌀 있나요')])['customer_asked_out_of_stock']
    assert e and all(x.get('substitutes_refused') for x in e), e
    del CAT[-2:]
    # r9 I1: one plain and one refusing customer of the same item: one entry with both, the exact item first
    CAT.append(f('G-kimchi', '비비고 포기배추김치 1kg'))
    e = ask([row('a', '일반 배추김치', '일반 배추김치 있어요?'), row('b', '일반 배추김치', '총각김치로 대체하진 말아 주세요')])
    e = [x for x in e['customer_asked_out_of_stock'] if x['buy_options'] and x['buy_options'][0]['sku'] == 'G-kimchi']
    assert len(e) == 1 and e[0]['customers'] == 2 and e[0]['substitutes_refused_customers'] == 1, e
    e = ask([row('k', '파', '다른 건 안 삽니다')])['customer_asked_out_of_stock']
    assert e[0].get('substitutes_refused'), e                                    # r9 M2: 안 삽니다
    CAT.pop()
    # r3 I1: the substitute written as a separate word after the item; a keep-word after it is fine
    CAT.extend([f('G-kjang', '생깻잎 장아찌 1kg'), f('G-zukbok', '애호박 볶음 반찬 300g'), f('G-kcold', '생깻잎 200g 냉장')])
    e = ask([row('k', '생깻잎', '생깻잎 외 품목은 원치 않음')])['customer_asked_out_of_stock']
    assert [o['sku'] for o in e[0]['buy_options']] == ['G-kcold'], e
    e = ask([row('k', '애호박', '대체품 사절')])['customer_asked_out_of_stock']
    assert 'G-zukbok' not in [o['sku'] for o in e[0]['buy_options']] and e[0]['buy_options'], e
    del CAT[-3:]
    # r2 I-3: the refusal came in a later row of the same customer: the earlier ask is not a plain one
    e = ask([row('김씨', '생깻잎', '생깻잎 있어요?'), row('김씨', '생깻잎', '깻잎김치 말고 다른 건 사지 않겠습니다')])['customer_asked_out_of_stock']
    assert len(e) == 1 and e[0]['substitutes_refused'] and e[0]['buy_options'] == [] and e[0]['asks'] == 2, e
    # r2 M-3: restock_shoutout's wanted '3개' is a count, not a pack size
    e = ask([row('d', '두부', '두부 있나요', wanted='3개')])['customer_asked_out_of_stock']
    assert [o['sku'] for o in e[0]['buy_options']] == ['G-tofu2', 'G-tofu1'], e

    # 3) extra words in the name ('김치찌개') rank below a plain match even when the market sells them more;
    #    a size the customer wrote ('5kg') wins over market sales; with the same match, market sales decide
    e = ask([row('d', '고등어', '고등어 한 손')])['customer_asked_out_of_stock']
    assert e[0]['buy_options'][0]['sku'] == 'G-mack', e
    e = ask([row('d', '백미 5kg', '백미 5kg 있나요')])['customer_asked_out_of_stock']
    assert e[0]['buy_options'][0]['sku'] == 'G0dc76743' and 'small_pack_asked' not in e[0], e
    e = ask([row('d', '두부', '두부 한 모')])['customer_asked_out_of_stock']
    assert [o['sku'] for o in e[0]['buy_options']] == ['G-tofu2', 'G-tofu1'], e

    # 4) small amount asked: smaller known pack first, unknown size after the known ones
    for msg in ('혼자 먹을 거라 소포장 있으면 좋겠어요', '조금만 필요해요', '1인 가구예요', '한 봉지면 됩니다', '적당한 양으로'):
        e = ask([row('s', '백미', msg)])['customer_asked_out_of_stock']
        assert e[0].get('small_pack_asked') is True, (msg, e)
        assert [o['sku'] for o in e[0]['buy_options']] == ['G3c4127d8', 'G0dc76743', 'G281176ec'], (msg, e)
    e = ask([row('s', '라면', '혼자 먹을 작은 묶음')])['customer_asked_out_of_stock']      # a small pack of another food does not jump ahead
    assert e[0]['buy_options'][0]['sku'] == 'G18c3a609', e
    e = ask([row('s', '백미', '백미 있나요')])['customer_asked_out_of_stock']
    assert 'small_pack_asked' not in e[0] and e[0]['buy_options'][0]['sku'] == 'G-ricens', e

    # 5) every option carries pack and pack_size parsed from the name (real catalog names); options stay small
    PACKS = [('26년산 새청무 특등급 단일품종 20kg 쌀 백미', '20kg', 20000),
             ('HACCP인증 무항생제 농장직송 달걀 생계란 대란 30구 2판', '30구 2판', 60),
             ('핸드드립커피 드립백커피 6개국 모듬 8g x 36개입', '36개입', 36),
             ('국내산 손질 두절 가자미 4미*1팩 (팩당 400g 내외)', '4미', 4),
             ('국내산 손질 두절 가자미 4미 1팩', '4미', 4),
             ('손질 고등어 1손 600g', '1손', 1),
             ('농심 신라면 120g 5개입', '5개입', 5),
             ('[제주어멍] 손질 간고등어 특대 200g X 10팩', '10팩', 10),
             ('2026년 햅쌀 국산 백미 쌀 10kg (5kgX2봉) 상등급', '10kg', 10000),
             ('온밀담 양념깻잎 1kg+1kg 국내제조 HACCP/ GS단독', '1kg+1kg', 2000),
             ('[무라벨 빈병회수] 스파클 생수 2리터×48병', '48병', 48),
             ('[본사공식] 몽베스트 무라벨 생수 2Lx6병(1팩)', '6병', 6),
             ('손질 가자미 특대 4~6미 1.4kg내외', '1.4kg', 1400),
             ('[매일유업] 소화가 잘되는 우유 미니 125ml 48팩(24팩 2박스)', '48팩', 48),
             ('셰프애찬 마늘밤깻잎김치600g/팩', '600g', 600),
             ('[이디야] 카페라떼 30T x2', '30T x2', 60),
             ('롯데칠성 펩시 콜라 제로슈거 라임향(업소용) 245ml x 60캔', '60캔', 60),
             ('칠성사이다 제로 355ml 12캔(업소용)', '12캔', 12),
             ('[이디야] 스페셜 골드블렌드 커피믹스 120T', '120T', 120),
             ('G7커피 퓨어블랙 라이트 110개입 x 2개 (총 220T)', '110개입 x 2개', 220),
             ('[스파클 빈통 회수] 스파클 생수 말통 (대용량 18.9L)×1통', '18.9L', 18900),
             ('오늘담란 난각번호1번 계란 20구 무항생제 신선한 유정란', '20구', 20),
             ('카누 미니 디카페인 아메리카노100T+20T', '100T+20T', 120),
             ('[코카콜라]캐나다드라이 진저에일토닉 250mlx(10캔)', '10캔', 10),
             ('[순천만수산] 국내산 고등어 140-160g x 10팩', '10팩', 10),
             ('아이들 생일 케이크', None, None)]
    for name, pack, size in PACKS:
        CAT[:] = [f('G-p', name)]
        e = ask([row('p', name, '있나요')])['customer_asked_out_of_stock']
        o = e[0]['buy_options'][0]
        assert (o['pack'], o['pack_size']) == (pack, size), (name, o)
        assert set(o) == {'sku', 'name', 'list_price', 'shelf_hours', 'market_sold', 'we_hold', 'pack', 'pack_size'}, o

    # 6) the 11/27 07:43 case: '보통 두부' matched '떡볶이(보통맛)' by the word 보통 as much as 연두부 by 두부, the tie
    #    went to the shorter 떡볶이 names, and no 두부 SKU was offered. A size word (보통, 작은, 중간 ...) does not put a name
    #    before one with the item itself; among those it still picks the size asked. Order only: nothing is left out.
    CAT[:] = [f('G54a4944b', '3초떡볶이(230g) 4팩 (보통맛)'), f('G-tb2', '3초 떡볶이 230g 4팩+4팩 (총1,840g) (보통맛/매운맛)'),
              f('G-tb3', '3초 떡볶이 230g 2팩+2팩 (총920g) (보통맛/매운맛)'), f('G-chili', '2026년 햇 태양초 영양 고추가루 김치용(보통맛) 3kg'),
              f('G-yeon', '[농협] 안동생명콩 국산콩 연두부 300g×5팩'),
              f('G-silk', '정식수입 사토노유키 실큰두부 300g 1팩 상온보관 멸균두부 연두부 순두부 단백질 식단관리'),
              f('G-snack', '[더싱싱]아몬드땅콩 두부과자 55gx5팩')]
    e = ask([row('김옥자-aa68', '보통 두부', '보통 두부 문의.'),
             row('송진철-224b', '보통 두부 한 팩', '찌개에 넣을 보통 두부 한 팩을 찾습니다.')])['customer_asked_out_of_stock']
    tofu = [x for x in e if '보통 두부' in x['asked']]
    assert len(tofu) == 1 and tofu[0]['customers'] == 2, e
    opts = [o['sku'] for o in tofu[0]['buy_options']]
    assert sorted(opts[:2]) == ['G-silk', 'G-yeon'], tofu
    assert opts[0] == 'G-silk', tofu                                  # '한 팩' asked: the 1팩 before the 5팩 (owner-1202-0910)
    assert tofu[0]['buy_options'][1].get('multi_pack'), tofu
    assert len(opts) == 3 and opts[2] in ('G54a4944b', 'G-chili'), tofu   # another food still offered, after the 두부 names
    e = ask([row('김옥자-aa68', '보통 두부', '보통 두부 문의.')])['customer_asked_out_of_stock']
    assert [o['sku'] for o in e[0]['buy_options']][:1] == ['G-yeon'], e   # no one-package word: fewer other words first
    e = ask([row('a', '작은 두부', '작은 두부 있나요')])['customer_asked_out_of_stock']
    assert e[0]['buy_options'][0]['sku'] in ('G-yeon', 'G-silk'), e
    e = ask([row('a', '보통맛 떡볶이', '보통맛 떡볶이 있나요')])['customer_asked_out_of_stock']   # 떡볶이 asked: 떡볶이 first
    assert e[0]['buy_options'][0]['sku'] in ('G54a4944b', 'G-tb2', 'G-tb3'), e
    e = ask([row('a', '보통', '보통 있나요')])['customer_asked_out_of_stock']             # only a size word: still offered
    assert e and len(e[0]['buy_options']) == 3, e
    CAT[:] = [f('G-egg-xl', '무항생제 왕란 계란 30구'), f('G-egg-m', '무항생제 중간 크기 계란 30구'), f('G-shrimp', '칵테일새우 500g'),
              f('G-shrimp-m', '흰다리새우 중형 500g')]
    e = ask([row('a', '중간 계란', '중간 계란 있나요')])['customer_asked_out_of_stock']       # the size asked, among eggs
    assert e[0]['buy_options'][0]['sku'] == 'G-egg-m', e
    e = ask([row('a', '중형 새우', '중형 새우 있나요')])['customer_asked_out_of_stock']
    assert e[0]['buy_options'][0]['sku'] == 'G-shrimp-m', e
    CAT[:] = [f('G-wm', '꿀수박 1통'), f('G-wm-l', '고당도 수박 대형급 8kg'), f('G-rm', '신라면 5개'), f('G-rm-n', '보통맛 라면 5개')]
    e = ask([row('a', '대형 수박', '대형 수박 있나요')])['customer_asked_out_of_stock']       # size word glued: 대형급
    assert e[0]['buy_options'][0]['sku'] == 'G-wm-l', e
    e = ask([row('a', '보통 라면', '보통 라면 있나요')])['customer_asked_out_of_stock']
    assert e[0]['buy_options'][0]['sku'] == 'G-rm-n', e


def _test_plain_tofu(g, K, now):
    """11/27 check-1510 6-3: '일반 두부', '찌개용 두부 300g 한 팩', '두부' (19 asks, 16 customers) got only 연두부 / 실큰두부
    options because the market catalog (11/27 15:xx, 5,629 SKUs) has no plain tofu. Every food name is matched, so a
    plain (부침 / 찌개용) tofu SKU, once the catalog has one, is the first option for those asks; 연두부 / 순두부 /
    실큰두부 asks keep their own SKU first. The tofu names below are the live catalog's; G-pl1 / G-pl2 are not in it."""
    f = lambda sku, name: {'sku': sku, 'kind': 'food', 'name': name, 'category': '식품', 'list_price': 9900, 'shelf_hours': 96}
    LIVE = [f('Gd0204ca5', '[농협] 안동생명콩 국산콩 연두부 300g×5팩'),
            f('G5c96ee78', '정식수입 사토노유키 실큰두부 300g 1팩 상온보관 멸균두부 연두부 순두부 단백질 식단관리'),
            f('G013cad55', '정식수입 사토노유키 실큰두부 300g 8팩 상온보관 멸균두부 연두부 순두부 단백질 식단관리'),
            f('Gfcbd5403', '[풀무원] 지구식단 한식교자400g 8개(표고야채6개+두부김치2개)'),
            f('G146f9a0d', '[더싱싱]아몬드땅콩 두부과자 55gx5팩'), f('G1c9505dd', '다담 바지락순두부 찌개 양념 130g x10개')]
    PLAIN = [f('G-pl1', '풀무원 국산콩 부침두부 300g'), f('G-pl2', '종가집 찌개두부 300g')]
    row = lambda who, item: {'ts': now - 60, 'customer': who, 'item': item, 'sku': item, 'wanted': '1개', 'grade_stock': '재고 0',
                             'last_message': item + ' 있나요', 'reason': '재고없음', 'by': 'restock_shoutout'}
    ask = lambda rows, cat: g['asked_out_of_stock'](rows, cat, {}, now, {})
    plain = [row('a', '일반 두부'), row('b', '찌개용 두부 300g 한 팩'), row('c', '두부')]
    e = ask(plain, LIVE + PLAIN)
    assert len(e) == 1 and e[0]['customers'] == 3, e
    assert e[0]['buy_options'][0]['sku'] in ('G-pl1', 'G-pl2'), e
    assert {'G-pl1', 'G-pl2'} & {o['sku'] for o in e[0]['buy_options'][1:]}, e    # the other plain tofu still offered
    e = ask([row('d', '부침두부')], LIVE + PLAIN)
    assert e[0]['buy_options'][0]['sku'] == 'G-pl1', e
    e = ask(plain, LIVE)                                                  # one '한 팩' of three: not a one-package
    assert e[0]['buy_options'][0]['sku'] == 'Gd0204ca5' and not any(x.get('multi_pack') for x in e[0]['buy_options']), e  # (r4 I2)
    e = ask(plain[:2] + [row('c', '두부 한 모')], LIVE)                   # today's catalog, most said one block / pack:
    o = e[0]['buy_options']                                               # the 1팩 first, the 5팩 marked (owner-1202-0910)
    assert o[0]['sku'] == 'G5c96ee78' and 'multi_pack' not in o[0], e
    assert any(x['sku'] == 'Gd0204ca5' and x.get('multi_pack') for x in o), e
    e = ask([row('a', '일반 두부'), row('c', '두부')], LIVE)                # no size, no one-piece word: as before
    assert e[0]['buy_options'][0]['sku'] == 'Gd0204ca5', e
    for item, first in (('연두부', 'Gd0204ca5'), ('실큰두부 300g', 'G5c96ee78')):
        e = ask([row('y', item)], LIVE + PLAIN)                           # the soft tofu asks keep their own SKU first
        assert e[0]['buy_options'][0]['sku'] == first, (item, e)
    e = ask([row('y', '순두부')], LIVE + PLAIN)
    assert e[0]['buy_options'][0]['sku'] in ('G5c96ee78', 'G013cad55'), e
    assert not any(o['sku'].startswith('G-pl') for o in e[0]['buy_options'][:1]), e


def _test_tofu_unit_1202(g, K, now):
    """owner-1202-0910: '찌개용 일반 두부 한 모' (13-15 customers) and one '연두부 300g×5팩' ask were one entry because
    their first option was the same 연두부 5팩 (the one-piece asks were not small asks, and the 1팩 name has more other
    words), so 4 more 5팩 were bought at 08:06 while 8 were unsold; the customers had written '멸균두부나 연두부는 필요
    없고', '연두부 말고'. Now: a one-package ask ranks a single pack first, a 2+ pack one is marked
    multi_pack, the same first SKU joins an entry only for the same item, and an option with a word the customer ruled
    out says how many did (not_wanted). Marks only: nothing is dropped."""
    f = lambda sku, name: {'sku': sku, 'kind': 'food', 'name': name, 'category': '식품', 'list_price': 9900, 'shelf_hours': 96}
    LIVE = [f('Gd0204ca5', '[농협] 안동생명콩 국산콩 연두부 300g×5팩'),
            f('G5c96ee78', '정식수입 사토노유키 실큰두부 300g 1팩 상온보관 멸균두부 연두부 순두부 단백질 식단관리'),
            f('G7fb5d292', '정식수입 사토노유키 실큰두부 300g 4팩 상온보관 멸균두부 연두부 순두부 단백질 식단관리')]
    row = lambda who, item, said, t=60: {'ts': now - t, 'customer': who, 'item': item, 'wanted': '1개', 'grade_stock': '재고 0',
                                         'last_message': said, 'reason': '재고없음'}
    rows = [row('a', '일반 찌개용 두부 한 모', '일반 찌개용 두부 한 모 찾습니다. 멸균두부나 연두부는 필요 없고예'),
            row('b', '찌개용 일반 두부 한 모', '실큰두부나 연두부, 두부면은 찾지 않습니다'),
            row('c', '두부 300g 1팩', '집에서 먹을 두부 300g 한 팩 찾습니다'),
            row('d', '연두부 300g×5팩', '연두부 300g 5팩 있나요?'),
            row('e', '실큰두부 300g 한 팩', '실큰두부 300g 한 팩 있나요')]
    es = g['asked_out_of_stock'](rows, LIVE, {'Gd0204ca5': 8}, now, {})
    by = {tuple(sorted(e['asked'])): e for e in es}
    plain = next(e for k, e in by.items() if '일반 찌개용 두부 한 모' in k)
    assert '연두부 300g×5팩' not in plain['asked'] and not any('실큰두부' in a for a in plain['asked']), es   # own items only
    o = {x['sku']: x for x in plain['buy_options']}
    assert plain['buy_options'][0]['sku'] == 'G5c96ee78', plain
    assert o['Gd0204ca5'].get('multi_pack') and 'multi_pack' not in o['G5c96ee78'], o
    assert o['G5c96ee78']['not_wanted'] == 2 and o['Gd0204ca5']['not_wanted'] == 2, o          # a, b; c said none
    assert plain['held_not_fit'][0]['sku'] == 'Gd0204ca5', plain                                 # held 5팩: another size
    silk = next(e for k, e in by.items() if any('실큰두부' in a for a in k))
    assert silk['buy_options'][0]['sku'] == 'G5c96ee78' and 'not_wanted' not in silk['buy_options'][0], silk
    # the words: particles off, the ask's own word kept out, function words out
    nw = g['not_wanted']
    assert nw('멸균두부나 연두부는 필요 없고예', {'두부'}) == {'멸균두부', '연두부'}
    assert nw('상온 멸균 제품 제외', {'두부'}) == {'상온', '멸균'}
    assert nw('두부는 필요 없어요', {'두부'}) == set() and nw('재고 없으면 다른 건 원치 않아요', {'두부'}) == set()
    # review r1 C1: only the words right before the negation, never what the customer asked for
    assert nw('한돈 냉장 삼겹살 찾아요 냉동 제외', {'삼겹살'}) == {'냉동'}
    assert nw('흰우유 1L 있나요 저지방 말고', {'우유'}) == {'저지방'}
    assert nw('실큰두부나 연두부, 두부면은 찾지 않습니다', {'두부'}) == {'실큰두부', '연두부', '두부면'}
    # review r2 I1: 'X 말고는 / X 말고 다른 건' is only X: nothing ruled out
    assert nw('한돈 냉장 삼겹살 말고는 필요 없어요', {'삼겹살'}) == set() and nw('연두부 말고 다른 건 안 사요', {'두부'}) == set()
    assert nw('한돈 외에는 원치 않아요', {'삼겹살'}) == set() and nw('연두부 말고 다른 두부', {'두부'}) == {'연두부'}
    # review r2 I2: a plain one-block ask alone, the 5팩 held: held_not_fit (multi_pack), never held
    e = g['asked_out_of_stock']([row('p', '두부 한 모', '두부 한 모 있나요? 연두부는 필요 없고요')], LIVE, {'Gd0204ca5': 8}, now, {})
    assert len(e) == 1 and not any(h['sku'] == 'Gd0204ca5' for h in e[0].get('held', [])), e
    assert [(h['sku'], h['why']) for h in e[0]['held_not_fit']] == [('Gd0204ca5', 'multi_pack')], e
    # review r3 I2: 'X 말고 다른 X는 필요 없어요' is only X
    assert nw('국산콩 두부 말고 다른 두부는 필요 없어요', {'두부'}) == set() and nw('연두부 말고 다른 두부 주세요', {'두부'}) == {'연두부'}
    # review r3 I3 / I1: an ask naming the 5팩 keeps it held; a ruled-out word alone does not unfit a held option
    e = g['asked_out_of_stock']([row('q', '연두부 300g×5팩', '연두부 300g×5팩 한 팩 주세요')], LIVE, {'Gd0204ca5': 8}, now, {})
    assert any(h['sku'] == 'Gd0204ca5' for h in e[0].get('held', [])) and not e[0].get('held_not_fit'), e
    e = g['asked_out_of_stock']([row('r', '연두부', '연두부 있나요'), row('s', '연두부', '연두부요, 멸균두부는 필요 없어요')],
                                LIVE, {'Gd0204ca5': 8}, now, {})
    assert any(h['sku'] == 'Gd0204ca5' for h in e[0].get('held', [])), e
    # review r4 I2: one '한 팩' customer among plain asks does not unfit a held multi-pack
    MILK2 = [f('G-m2', '매일우유 900ml 2팩'), f('G-m1', '매일우유 900ml 1팩')]
    e = g['asked_out_of_stock']([row('u', '우유', '우유 주세요'), row('v', '우유', '흰우유 한 팩'), row('w', '우유', '우유 있나요')],
                                MILK2, {'G-m2': 2}, now, {})
    assert len(e) == 1 and any(h['sku'] == 'G-m2' for h in e[0].get('held', [])) and not e[0].get('held_not_fit'), e
    assert not any(o.get('multi_pack') for o in e[0]['buy_options']), e
    e = g['asked_out_of_stock']([row('a1', '찌개용 두부', '찌개용 두부 1모요'), row('a2', '두부', '두부한모 주세요')], LIVE, {'Gd0204ca5': 8}, now, {})
    assert e[0]['buy_options'][0]['sku'] == 'G5c96ee78' and [h['sku'] for h in e[0]['held_not_fit']] == ['Gd0204ca5'], e
    # review r5 I2: served customers do not count; the 한 모 askers met, a plain asker left: the 5팩 is held again
    plain_left = [row('m1', '두부', '두부 한 모 주세요'), row('m2', '두부', '두부 한모요'), row('m3', '두부', '두부 있나요')]
    e = g['asked_out_of_stock'](plain_left, LIVE, {'Gd0204ca5': 8}, now, {}, served_to={'m1': [(now, 'G5c96ee78')], 'm2': [(now, 'G5c96ee78')]})
    assert e and not any(o.get('multi_pack') for o in e[0]['buy_options']) and not e[0].get('held_not_fit'), e
    # review r1 I1: other words for the same first SKU stay one entry
    RICE = [f('G-rice', 'CJ 햇반 즉석밥 210g 1개')]
    es = g['asked_out_of_stock']([row('x', '햇반', '햇반 있나요'), row('y', '즉석밥', '즉석밥 있나요')], RICE, {}, now, {})
    assert len(es) == 1 and es[0]['customers'] == 2, es
    for t, one in (('두부 한 모', True), ('한두 모', False), ('낱개포장 두부', False), ('두부 한 팩이나 계란', True), ('낱개로', True),
                   ('21팩', False), ('30구 한 판', False), ('한 팩씩 4개', False), ('두부', False), ('한 모금', False), ('찌개용 두부 1모요', True), ('두부 1팩만', True), ('두부한모 주세요', True), ('21팩', False), ('두부 한 모양', False), ('찌개용 두부 1모짜리 주세요', True), ('간단한 모임용 두부', False), ('신선한 모짜렐라', False), ('확실한 팩트', False), ('두부 한모요', True), ('1+1팩', False)):
        assert bool(g['ONE'].search(t)) == one, t
    for name, multi in (('[농협] 안동생명콩 국산콩 연두부 300g×5팩', True), ('실큰두부 300g 4팩 상온보관', True),
                        ('실큰두부 300g 1팩', False), ('몽베스트 생수 2Lx6병(1팩)', False), ('두부 2모', True), ('콩 12팩입', False)):
        assert g['multi_pack'](name) == multi, name
    # 1210-0910 Cand 2: '냉장 찌개용 두부' (must={'냉장','찌개용'}, missing on G5c96ee78) must NOT merge into
    # '사토노유키 실큰두부 300g 1팩' / '정식수입 사토노유키 실큰두부 300g 1팩' and pollute G5c96ee78 with spec_miss;
    # meanwhile SYN ('국내산'/'국산') asks still merge without regression.
    mix_rows = [
        row('st1', '냉장 찌개용 두부', '찌개에 넣을 냉장 찌개용 두부 1모 있나요'),
        row('sk1', '사토노유키 실큰두부 300g 1팩', '사토노유키 실큰두부 300g 1팩 재고 있나요'),
        row('sk2', '사토노유키 실큰두부 300g 1팩', '실큰두부 300g 1팩 구매 원합니다'),
        row('sk3', '정식수입 사토노유키 실큰두부 300g 1팩', '정식수입 사토노유키 실큰두부 300g 1팩 찾습니다'),
        row('sk4', '사토노유키 실큰두부 300g 1팩', '사토노유키 실큰두부 1팩 주세요'),
    ]
    es_mix = g['asked_out_of_stock'](mix_rows, LIVE, {}, now, {})
    silk_entries = [x for x in es_mix if any('실큰두부' in a for a in x['asked'])]
    stew_entries = [x for x in es_mix if any('냉장 찌개용' in a for a in x['asked'])]
    assert len(silk_entries) == 1 and silk_entries[0]['customers'] == 4, es_mix
    assert silk_entries[0]['buy_options'][0]['sku'] == 'G5c96ee78' and 'spec_miss' not in silk_entries[0]['buy_options'][0], silk_entries
    assert len(stew_entries) == 1 and stew_entries[0]['customers'] == 1, es_mix
    assert stew_entries[0]['buy_options'][0]['sku'] == 'G5c96ee78' and stew_entries[0]['buy_options'][0].get('spec_miss') == ['냉장', '찌개용'], stew_entries
    syn_rows = [
        row('kr1', '국내산 두부 300g 1팩', '국내산 두부 1팩 있나요'),
        row('kr2', '국산 두부 300g 1팩', '국산 두부 1팩 찾아요'),
    ]
    es_syn = g['asked_out_of_stock'](syn_rows, LIVE[1:], {}, now, {})
    assert len(es_syn) == 1 and es_syn[0]['customers'] == 2 and es_syn[0]['buy_options'][0].get('spec_miss') == ['국내산', '국산'], es_syn
    assert '_canon_must' in g and g['_canon_must']({'국산', '냉장'}) == g['_canon_must']({'국내산', '냉장'})


def _test_held(g, K, now):
    """11/27: an ask stayed in customer_asked_out_of_stock ("재고 0") while we held its 3rd buy_options SKU (흰우유 ->
    G22fcdb90, bought 3 times, sold 0, no mark). Now every held option is marked on the ask and the ask always stays
    listed (reviews 1-4: a dropped ask is a buy not made): held = the first option named and sized as asked;
    held_maybe = may be another food; held_not_fit = another size / not a small pack. buy_options unchanged."""
    f = lambda sku, name: {'sku': sku, 'kind': 'food', 'name': name, 'category': '식품', 'list_price': 16980, 'shelf_hours': 96}
    MILK = [f('Ge0830546', '1.맛있는 우유 GT 흰우유 200mL x 24개'), f('G4c5ff4b9', '상하목장 유기농 우유 125ML 24팩'),
            f('G22fcdb90', '서울우유 한끼식사 190ml X 18개')]
    CHICK = [f('Gc15c53f9', '풀무원 저당소스 5종 3개 골라담기(스테이크,스위트칠리,머스타드,양념치킨,돈까스소스)'),
             f('Gafd47283', '코스트코 CJ 고메 소바바 양념 순살 치킨 1.1kg 양념치킨'), f('Gb55ae7dc', '백설매콤한닭볶음탕양념290g')]
    TOFU = [f('G-tofu', '풀무원 두부 300g'), f('G-yeon', '[농협] 안동생명콩 국산콩 연두부 300g×5팩'),
            f('G-silk', '정식수입 사토노유키 실큰두부 300g 1팩')]
    FLAT = [f('G-flat', '국내산 손질 두절 가자미 4미 1팩')]
    CAT = MILK + CHICK + TOFU + FLAT
    row = lambda who, item, msg, sku='': {'ts': now - 60, 'customer': who, 'item': item, 'sku': sku or item, 'wanted': '1개',
                                          'grade_stock': '재고 0', 'last_message': msg, 'reason': '재고없음', 'by': 'restock_shoutout'}
    units = lambda *pairs: [{'unit': '%s-%d' % (s, i), 'sku': s, **({'expires_at': now - 60} if old else {})}
                            for s, n, old in pairs for i in range(n)]

    def ask(rows, inv_units, cat=None):
        c = cat or CAT
        g['fetch'] = lambda base, tk: (c, {'surge': []}, {'balance': 1, 'units': inv_units})
        g['read_lost'] = lambda path=None: rows
        g['market_sold'] = lambda path=None: {}
        g['own_sold'] = lambda path=None, now=None: {}
        return g['run']({}, K())

    def find(lst, sku):
        return [e for e in (lst or []) if any(o['sku'] == sku for o in e['buy_options'])]

    def held_e(r, sku):                                  # the ask is listed and marked held by that SKU
        return [e for e in find(r['customer_asked_out_of_stock'], sku) if any(h['sku'] == sku for h in e.get('held', []))]

    def no_held(r):
        return 'asked_but_held' not in r and not any(e.get('held') for e in r['customer_asked_out_of_stock'])

    MILK_ASK = row('769915ef', '흰우유 한 통 또는 소량 포장', '흰우유 한 통 또는 소량 포장 있나요? 18개입은 많을 것 같아서요')
    # 1) the 11/27 case first (a real regression test on the old code: it dropped nothing and marked nothing)
    r = ask([MILK_ASK], units(('G22fcdb90', 4, False)))
    e = find(r['customer_asked_out_of_stock'], 'G22fcdb90')
    assert len(e) == 1 and e[0].get('held_not_fit') == [{'sku': 'G22fcdb90', 'pack': '18개', 'we_hold': 4,
                                                         'why': 'not_small_pack'}], e
    assert no_held(r), r
    opts_held = [o['sku'] for o in e[0]['buy_options']]
    #    not held: listed, no marks, the same options
    r = ask([MILK_ASK], [])
    e = find(r['customer_asked_out_of_stock'], 'G22fcdb90')
    assert len(e) == 1 and e[0]['small_pack_asked'] and 'held_not_fit' not in e[0] and 'held_maybe' not in e[0], e
    assert [o['sku'] for o in e[0]['buy_options']] == opts_held and no_held(r), r
    # 2) 양념치킨: a held 2nd / 3rd option may be another food (닭볶음탕양념 is a sauce): listed, held_maybe
    CH = row('c1', '양념치킨', '양념치킨 있나요')
    r = ask([CH], [])
    chk = [o['sku'] for o in find(r['customer_asked_out_of_stock'], 'Gafd47283')[0]['buy_options']]
    # v3 (11/28): the chicken itself first; the sauce has 양념치킨 only inside (..) (was first before v3)
    assert chk == ['Gafd47283', 'Gc15c53f9', 'Gb55ae7dc'], chk
    for sku in ('Gc15c53f9', 'Gb55ae7dc'):
        r = ask([CH], units((sku, 4, False)))
        e = find(r['customer_asked_out_of_stock'], sku)
        assert len(e) == 1 and e[0]['held_maybe'] == [{'sku': sku, 'pack': e[0]['held_maybe'][0]['pack'], 'we_hold': 4}], (sku, r)
        assert [o['sku'] for o in e[0]['buy_options']] == chk and no_held(r), (sku, r)
    #    the sauce (양념치킨 only inside (..)) held: listed, held_maybe, never held (review 2 I1)
    r = ask([CH], units(('Gc15c53f9', 2, False)))
    e = find(r['customer_asked_out_of_stock'], 'Gc15c53f9')
    assert len(e) == 1 and e[0]['held_maybe'] == [{'sku': 'Gc15c53f9', 'pack': '3개', 'we_hold': 2}], r
    assert [o['sku'] for o in e[0]['buy_options']] == chk and no_held(r), r
    #    v3: the chicken itself (now first) held: marked held
    r = ask([CH], units(('Gafd47283', 2, False)))
    assert held_e(r, 'Gafd47283'), r
    #    the first option held and named as asked: marked held, listed, options kept
    TOFU_ASK = row('t0', '두부', '두부 있나요')
    first_t = find(ask([TOFU_ASK], [])['customer_asked_out_of_stock'], 'G-tofu')[0]['buy_options']
    r = ask([TOFU_ASK], units((first_t[0]['sku'], 2, False)))
    h = held_e(r, first_t[0]['sku'])
    assert len(h) == 1 and h[0]['held'][0]['we_hold'] == 2 and h[0]['asks'] == 1 and h[0]['last_asked'], r
    assert [o['sku'] for o in h[0]['buy_options']] == [o['sku'] for o in first_t], h
    assert 'held_maybe' not in h[0] and 'held_not_fit' not in h[0], h
    #    spoiled units are not stock: listed
    r = ask([TOFU_ASK], units((first_t[0]['sku'], 4, True)))
    assert find(r['customer_asked_out_of_stock'], first_t[0]['sku']) and no_held(r), r
    #    an item we do not hold stays listed next to a held one
    r = ask([TOFU_ASK, MILK_ASK], units((first_t[0]['sku'], 1, False)))
    assert find(r['customer_asked_out_of_stock'], 'G22fcdb90') and held_e(r, first_t[0]['sku']), r
    # 3) a 'near' first option held (파 -> 양파): listed with held_maybe
    ONION = [f('G-onion', '국내산 양파 1kg')]
    r = ask([row('p1', '파', '파 있나요')], [], ONION)
    e = find(r['customer_asked_out_of_stock'], 'G-onion')
    assert len(e) == 1 and e[0]['buy_options'][0].get('near'), r
    r = ask([row('p1', '파', '파 있나요')], units(('G-onion', 2, False)), ONION)
    e = find(r['customer_asked_out_of_stock'], 'G-onion')
    assert len(e) == 1 and e[0]['held_maybe'] and no_held(r), r
    # 4) small pack asked and the first option (300 g) held: moved
    r = ask([row('t1', '두부 소량', '두부 소량만 주세요')], [])
    assert find(r['customer_asked_out_of_stock'], 'G-tofu')[0]['buy_options'][0]['sku'] == 'G-tofu', r
    r = ask([row('t1', '두부 소량', '두부 소량만 주세요')], units(('G-tofu', 2, False)))
    assert held_e(r, 'G-tofu'), r
    # 5) a size written: '실큰두부 300g' asked, only the 500 g pack held -> other size: listed and marked
    SILK = [f('G-silk', '정식수입 사토노유키 실큰두부 300g 1팩'), f('G-silk5', '정식수입 사토노유키 실큰두부 500g')]
    S300 = row('t2', '실큰두부 300g', '실큰두부 300g 있나요')
    r = ask([S300], [], SILK)
    assert [o['sku'] for o in find(r['customer_asked_out_of_stock'], 'G-silk')[0]['buy_options']] == ['G-silk', 'G-silk5'], r
    r = ask([S300], units(('G-silk5', 2, False)), SILK)
    e = find(r['customer_asked_out_of_stock'], 'G-silk5')
    assert len(e) == 1 and no_held(r), r
    assert e[0]['held_not_fit'] == [{'sku': 'G-silk5', 'pack': '500g', 'we_hold': 2, 'why': 'other_size'}], e
    #    the size held as the first option: moved
    r = ask([S300], units(('G-silk', 1, False)), SILK)
    assert held_e(r, 'G-silk'), r
    #    '1팩' asked, only '300g×5팩' held as the first option: other size, listed (review 2 M1)
    YEON = [f('G-yeon', '[농협] 안동생명콩 국산콩 연두부 300g×5팩')]
    r = ask([row('y1', '연두부 300g 1팩', '연두부 300g 1팩 있나요')], units(('G-yeon', 2, False)), YEON)
    e = find(r['customer_asked_out_of_stock'], 'G-yeon')
    assert len(e) == 1 and e[0]['held_not_fit'][0]['why'] == 'other_size' and no_held(r), r
    #    how many is not a size ('2개' with no count on the name): the first option held -> moved (review 1 M3)
    T3 = row('t3', '실큰두부 2개', '실큰두부 2개 주세요')
    first3 = find(ask([T3], [], SILK)['customer_asked_out_of_stock'], 'G-silk')[0]['buy_options'][0]['sku']
    r = ask([T3], units((first3, 1, False)), SILK)
    assert held_e(r, first3), r
    #    two asks of other sizes with the same first SKU merge into one entry: every size counts (300 g held, 500 g
    #    asked too -> listed, other_size)
    ONE = [f('G-silk', '정식수입 사토노유키 실큰두부 300g 1팩')]
    M = [row('m1', '실큰두부 300g', '실큰두부 300g 있나요'), row('m2', '실큰두부 500g', '실큰두부 500g 있나요')]
    merged = find(ask(M, [], ONE)['customer_asked_out_of_stock'], 'G-silk')
    assert len(merged) == 1 and merged[0]['asks'] == 2, merged
    r = ask(M, units(('G-silk', 1, False)), ONE)
    e = find(r['customer_asked_out_of_stock'], 'G-silk')
    assert len(e) == 1 and e[0]['held_not_fit'][0]['why'] == 'other_size' and no_held(r), r
    r = ask(M[:1], units(('G-silk', 1, False)), ONE)                  # the 300 g ask alone: moved
    assert held_e(r, 'G-silk'), r
    # 5b) review 3 I1: a brand / modifier / part of a name word is not the item: listed, held_maybe
    for ask_item, held_name in (('유기농 쌀', '유기농 현미 4kg'), ('서울우유 체다치즈', '서울우유 흰우유 1L'),
                                ('국산콩 두부', '국산콩 두유 190ml 16팩'), ('매운 라면', '청양 매운 고추 500g'), ('우유', '우유식빵 400g')):
        one = [f('G-h', held_name)]
        r = ask([row('h1', ask_item, ask_item + ' 있나요')], [], one)
        assert find(r['customer_asked_out_of_stock'], 'G-h'), (ask_item, r)
        r = ask([row('h1', ask_item, ask_item + ' 있나요')], units(('G-h', 1, False)), one)
        e = find(r['customer_asked_out_of_stock'], 'G-h')
        assert len(e) == 1 and e[0]['held_maybe'] and no_held(r), (ask_item, r)
    #    the item word last in a name word, a one-letter staple too: moved (review 3 M1)
    #    (a one-letter staple whose name only ends with it is 'near' and stays held_maybe: 햅쌀 for 쌀)
    for ask_item, held_name in (('쌀', '2026년 백미 쌀 5kg'), ('파', '국내산 손질 파 1kg'), ('우유', '서울우유 흰우유 1L'),
                                ('흰우유', '서울우유 흰우유 1L')):
        one = [f('G-h', held_name)]
        r = ask([row('h2', ask_item, ask_item + ' 있나요')], units(('G-h', 1, False)), one)
        assert held_e(r, 'G-h'), (ask_item, r)
    #    '계란 10개' asked, '계란 30구' held: one count family, other size (review 3 M2)
    one = [f('G-egg', '무항생제 계란 30구')]
    r = ask([row('h3', '계란 10개', '계란 10개 있나요')], units(('G-egg', 1, False)), one)
    e = find(r['customer_asked_out_of_stock'], 'G-egg')
    assert len(e) == 1 and e[0]['held_not_fit'][0]['why'] == 'other_size' and no_held(r), r
    r = ask([row('h3', '계란 30개', '계란 30개 있나요')], units(('G-egg', 1, False)), one)
    assert held_e(r, 'G-egg'), r
    #    a catalog SKU asked in other words ('생선' for G-flat): the SKU itself, moved (review 3 M3)
    r = ask([row('h4', '생선', '생선 있나요', sku='G-flat')], units(('G-flat', 1, False)))
    assert held_e(r, 'G-flat'), r
    # 6) a catalog SKU asked and held (the old first-option case): moved, was dropped before
    r = ask([row('e', '국내산 손질 두절 가자미 4미 1팩', '있나요', sku='G-flat')], units(('G-flat', 1, False)))
    assert held_e(r, 'G-flat'), r
    # 7) the amount by asks, inside the operator's 2~4 (buy_food_lot keeps its own 1~4)
    #    11/27 17:30 (대표님 #13855 "제대로 해 파산하겠다"): one customer who asked once is one unit, not 2~4;
    #    the max 3 items x 4 is a ceiling, not a target; the catalog is not a reason to buy
    assert 'customers 1명 1개, 2명 2개, 3명+ 3~4개' in r['note'] and '표시는 매입을 막지 않는다' in r['note'], r['note']
    assert 'asks 1→2개' not in r['note'] and 'qty 2~4' not in r['note'], r['note']
    assert '채울 목표가 아니다' in r['note'] and 'refill' in r['note'], r['note']
    assert '같은 SKU 재매입 근거 아님' in r['note'] and len(r['note']) <= 900, len(r['note'])
    #    every mark says to buy when the held one is not what was asked; '사지 않' only for refused substitutes (review 7)
    nt = r['note']
    for mark, tail in (('held:', '다르면 산다'), ('held_maybe:', '다르면 산다'), ('held_not_fit:', '맞는 규격 SKU를 산다')):
        k = nt.index(mark)
        assert tail in nt[k:nt.index(')', k) + 1], (mark, nt[k:k + 80])
    assert nt.count('사지 않') == 1 and '대체품 거부)은 사지 않는다' in nt and '사지 마' not in nt, nt
    # check-0610 7-1 (11/30 05:03:59): 사과 asked by 4; the 1st option was a drink (과수원 사과 190ml x 24개) and we held
    # 3 of the 2nd, [장길영사과] 사과 중과 5kg, shown held_maybe ("may be another food, buy if so") -> 4 more bought
    # (79,880, sold 0 in the window). A held option whose own name is the asked item is held, at any place; one that
    # is not (사과즙) stays held_maybe. Marks only: options, rank and the cut are as before.
    APPLE = [f('Ge89c058f', '1.과수원 사과 190ml x 24개'), f('Gab2c6917', '[장길영사과] 사과 중과 5kg(17~19과)'),
             f('G-ajuice', '사과즙 100ml 30포')]
    AP = [row('a%d' % k, '사과', '사과 있나요') for k in range(4)]
    r = ask(AP, [], APPLE)
    ap = [o['sku'] for o in find(r['customer_asked_out_of_stock'], 'Gab2c6917')[0]['buy_options']]
    assert ap[0] == 'Ge89c058f' and 'Gab2c6917' in ap[1:] and 'G-ajuice' in ap, ap
    r = ask(AP, units(('Gab2c6917', 3, False)), APPLE)
    e = find(r['customer_asked_out_of_stock'], 'Gab2c6917')
    assert len(e) == 1 and e[0].get('held') == [{'sku': 'Gab2c6917', 'pack': '5kg', 'we_hold': 3}] and 'held_maybe' not in e[0], e
    assert [o['sku'] for o in e[0]['buy_options']] == ap and e[0]['customers'] == 4, e
    r = ask(AP, units(('G-ajuice', 2, False)), APPLE)
    e = find(r['customer_asked_out_of_stock'], 'G-ajuice')
    assert len(e) == 1 and e[0].get('held_maybe') == [{'sku': 'G-ajuice', 'pack': e[0]['held_maybe'][0]['pack'], 'we_hold': 2}], e
    assert no_held(r) and [o['sku'] for o in e[0]['buy_options']] == ap, r
    # owner-0020 (12/1): '생선' asked by 2 (11/30 16:58, 17:31); we bought 2 반건조 볼락 for them at 19:03, but its name
    # carries 생선 only inside [바다생선가게], so it stayed held_maybe ("may be another food, buy if so") and 2 more were
    # bought at 23:05 (18,162, the SKU sold 0 all round). A held option we bought after the last ask of the item is held
    # (bought_after_ask); bought before it, or asked again since, it stays as it was. Marks only: options, rank, customers.
    FISH = [f('G2423f55b', '[생선숙편] 75%연육 어묵꼬치 8개입 X4팩(32개+가쓰오소스4팩)'),
            f('G65152ab6', '[바다생선가게] 쫄깃 고소한 반건조 두절열기 볼락 10미 (900g내외)'),
            f('G5375cc94', '통살 그대로 흰살 생선까스 20장(총 1.2kg)')]
    FI = [dict(row('fish%d' % k, '생선', '생선 있나요'), ts=now - (6 - k) * 3600) for k in range(2)]   # last ask now-5h
    saved_ours = g.get('ours')
    try:
        g['ours'] = lambda now=None, **k: {}
        r0 = ask(FI, units(('G65152ab6', 2, False)), FISH)
        e0 = find(r0['customer_asked_out_of_stock'], 'G65152ab6')
        assert len(e0) == 1 and [h['sku'] for h in e0[0].get('held_maybe', [])] == ['G65152ab6'] and no_held(r0), e0
        hist = {'G65152ab6': {'bought': 2, 'sold': 0, 'expired': 0, 'last': now - 4 * 3600}}
        g['ours'] = lambda now=None, **k: hist
        r1 = ask(FI, units(('G65152ab6', 2, False)), FISH)
        e1 = find(r1['customer_asked_out_of_stock'], 'G65152ab6')
        assert len(e1) == 1 and e1[0].get('held') == [{'sku': 'G65152ab6', 'pack': '10미', 'we_hold': 2,
                                                       'bought_after_ask': True}] and 'held_maybe' not in e1[0], e1
        strip_o = lambda e: [{a: b for a, b in o.items() if a != 'ours_7d'} for o in e['buy_options']]
        assert strip_o(e1[0]) == strip_o(e0[0]) and e1[0]['customers'] == e0[0]['customers'] == 2, (e0, e1)
        assert [x['asked'] for x in r1['customer_asked_out_of_stock']] == [x['asked'] for x in r0['customer_asked_out_of_stock']]
        #    bought before the last ask: as before (held_maybe)
        hist['G65152ab6']['last'] = now - 5.5 * 3600
        e2 = find(ask(FI, units(('G65152ab6', 2, False)), FISH)['customer_asked_out_of_stock'], 'G65152ab6')
        assert [h['sku'] for h in e2[0].get('held_maybe', [])] == ['G65152ab6'] and 'held' not in e2[0], e2
        #    asked again after our buy: as before (held_maybe)
        hist['G65152ab6']['last'] = now - 4 * 3600
        e3 = find(ask(FI + [row('fish9', '생선', '생선 다시 있나요')], units(('G65152ab6', 2, False)), FISH)
                  ['customer_asked_out_of_stock'], 'G65152ab6')
        assert [h['sku'] for h in e3[0].get('held_maybe', [])] == ['G65152ab6'] and 'held' not in e3[0], e3
        #    not held now (sold or expired): no mark from the history alone
        e4 = find(ask(FI, [], FISH)['customer_asked_out_of_stock'], 'G65152ab6')
        assert e4 and 'held' not in e4[0] and 'held_maybe' not in e4[0], e4
        #    a bad history value is skipped, never an error
        hist['G65152ab6']['last'] = 'x'
        e5 = find(ask(FI, units(('G65152ab6', 2, False)), FISH)['customer_asked_out_of_stock'], 'G65152ab6')
        assert [h['sku'] for h in e5[0].get('held_maybe', [])] == ['G65152ab6'], e5
        assert 'bought_after_ask' in r1['note'], r1['note']
        #    review r1 I2: only a buy within BOUGHT_FOR_H of the last ask is taken as bought for it
        hist['G65152ab6']['last'] = now - 5 * 3600 + g['BOUGHT_FOR_H'] * 3600 + 60
        e6 = find(ask(FI, units(('G65152ab6', 2, False)), FISH)['customer_asked_out_of_stock'], 'G65152ab6')
        assert [h['sku'] for h in e6[0].get('held_maybe', [])] == ['G65152ab6'] and 'held' not in e6[0], e6
        #    review r1 M1: a customer served since does not hold the time back (the third asked at now-4.5h and bought it)
        hist['G65152ab6']['last'] = now - 4 * 3600
        late = dict(row('fish7', '생선', '생선 있나요'), ts=now - 3.5 * 3600)
        g['served'] = lambda now=None, **k: {'fish7': [(now - 3 * 3600, 'G65152ab6')]}
        try:
            e7 = find(ask(FI + [late], units(('G65152ab6', 2, False)), FISH)['customer_asked_out_of_stock'], 'G65152ab6')
        finally:
            g['served'] = lambda now=None, **k: {}
        assert e7 and e7[0].get('met_customers') == 1 and [h['sku'] for h in e7[0].get('held', [])] == ['G65152ab6'], e7
        assert e7[0]['last_asked'] == g['time'].strftime('%m-%d %H:%M', g['time'].localtime(now - 3.5 * 3600)), e7  # shown as before
        #    review r1 I1: a first option held only by this mark never moves the ask or its cut; a 'near' option is not marked
        FISH1 = FISH[1:]                                 # the 볼락 is the first option now (its name lacks 생선: not named)
        g['ours'] = lambda now=None, **k: {}
        base = ask(FI + [MILK_ASK], units(('G65152ab6', 2, False)), FISH1 + MILK)
        fe = find(base['customer_asked_out_of_stock'], 'G65152ab6')
        assert fe and fe[0]['buy_options'][0]['sku'] == 'G65152ab6' and fe[0].get('held_maybe'), fe
        g['ours'] = lambda now=None, **k: hist
        marked = ask(FI + [MILK_ASK], units(('G65152ab6', 2, False)), FISH1 + MILK)
        fm = find(marked['customer_asked_out_of_stock'], 'G65152ab6')
        assert fm[0].get('held') and fm[0]['held'][0].get('bought_after_ask') and not g['held_first'](fm[0]), fm
        assert [x['asked'] for x in marked['customer_asked_out_of_stock']] == [x['asked'] for x in base['customer_asked_out_of_stock']]
        PA = [f('G-onion', '국내산 양파 1kg'), f('G-garlic', '국내산 깐마늘 1kg')]
        PAS = [dict(row('pa%d' % k, '파', '파 있나요'), ts=now - 5 * 3600) for k in range(2)]
        g['ours'] = lambda now=None, **k: {'G-onion': {'bought': 1, 'sold': 0, 'expired': 0, 'last': now - 4 * 3600}}
        pe = find(ask(PAS, units(('G-onion', 1, False)), PA)['customer_asked_out_of_stock'], 'G-onion')
        assert pe and pe[0]['buy_options'][0]['sku'] == 'G-onion' and pe[0]['buy_options'][0].get('near'), pe
        assert pe and not any(h.get('bought_after_ask') for h in pe[0].get('held', []) + pe[0].get('held_maybe', [])), pe
        #    review r1 M2: an ours() that is not a dict hides nothing and marks nothing
        for odd in (None, [], 'x', {'G65152ab6': None}, {'G65152ab6': {'last': None}}):
            g['ours'] = lambda now=None, odd=odd, **k: odd
            eo = find(ask(FI, units(('G65152ab6', 2, False)), FISH)['customer_asked_out_of_stock'], 'G65152ab6')
            assert eo and 'held' not in eo[0] and eo[0].get('held_maybe'), (odd, eo)
    finally:
        g['ours'] = saved_ours
    #    held by a later option, the ask keeps its rank (it is not moved behind the stock-0 asks)
    r0 = ask(AP + [MILK_ASK], [], APPLE + MILK)
    r1 = ask(AP + [MILK_ASK], units(('Gab2c6917', 3, False)), APPLE + MILK)
    assert [x['asked'] for x in r1['customer_asked_out_of_stock']] == [x['asked'] for x in r0['customer_asked_out_of_stock']], r1
    #    held_maybe asks keep their rank: a held 2nd option ahead of a stock-0 ask asked less (review 7 M2)
    CH2 = [dict(CH, customer='c%d' % k) for k in range(3)]
    r = ask(CH2 + [MILK_ASK], units(('Gc15c53f9', 1, False)))     # v3: the sauce is the 2nd option now
    order = [x['asked'][0] for x in r['customer_asked_out_of_stock']]
    assert order.index('양념치킨') < order.index(MILK_ASK['item']), order
    assert find(r['customer_asked_out_of_stock'], 'Gc15c53f9')[0]['held_maybe'], r
    # 7b) held asks stay listed: the most asked first, MAX_GROUPS as before, the same entries as with nothing held
    names = ['품목' + chr(0xAC00 + i * 600) + chr(0xAC00 + i * 7) for i in range(40)]
    cat = [f('G-q%d' % i, n + ' 1kg') for i, n in enumerate(names)]
    lost = [{'ts': now - 60, 'customer': 'y%d' % i, 'item': n, 'sku': 'G-q%d' % i, 'reason': '재고없음'} for i, n in enumerate(names)]
    a0 = g['asked_out_of_stock'](lost, cat, {}, now, {})
    a2 = g['asked_out_of_stock'](lost, cat, {'G-q%d' % i: 1 for i in range(40)}, now, {})
    assert len(a2) == g['MAX_GROUPS'] and all(x.get('held') for x in a2), len(a2)
    assert [x['asked'] for x in a2] == [x['asked'] for x in a0], (a0, a2)
    #    review 5 I1: 25 asks, the 5 most asked held -> the 15 shown are the 20 stock-0 asks' first 15 (as prod showed),
    #    held ones after them; fit() cuts from the end, so held go first there too
    lost25 = [dict(x, customer='z%d' % i) for i, x in enumerate(lost[:25])]
    for i in range(5):                                   # more asks for the first five: they rank first
        lost25 += [dict(lost25[i], customer='w%d-%d' % (i, k)) for k in range(3)]
    a5 = g['asked_out_of_stock'](lost25, cat, {'G-q%d' % i: 1 for i in range(5)}, now, {})
    shown = [x['buy_options'][0]['sku'] for x in a5]
    assert shown == ['G-q%d' % i for i in range(5, 20)] and not any(x.get('held') for x in a5), shown
    a5 = g['asked_out_of_stock'](lost25[:8] + lost25[25:], cat, {'G-q%d' % i: 1 for i in range(5)}, now, {})
    shown = [(x['buy_options'][0]['sku'], bool(x.get('held'))) for x in a5]
    assert shown == [('G-q%d' % i, False) for i in range(5, 8)] + [('G-q%d' % i, True) for i in range(5)], shown
    res = g['fit']({'note': 'n', 'customer_asked_out_of_stock': [dict(x, buy_options=[dict(x['buy_options'][0], name='가' * 900)])
                                                                for x in a5], 'candidates': []})
    left = [(x['buy_options'][0]['sku'], bool(x.get('held'))) for x in res['customer_asked_out_of_stock']]
    assert res['more_asked'] > 0 and left == shown[:len(left)] and all(not h for _, h in left[:3]), left
    #    held_not_fit / held_maybe are stock 0 of the size asked: they keep their rank (review 6 M2)
    cat2 = [f('G-q%d' % i, n + ' 1kg') for i, n in enumerate(names)]
    lost2 = [dict(x, item=x['item'] + ' 2kg', sku='') if i < 5 else x for i, x in enumerate(lost25)]
    lost2 = [dict(x, sku='') if x['sku'] in ('G-q%d' % k for k in range(5)) else x for x in lost2]
    lost2 = [dict(x, item=names[int(x['customer'][1])] + ' 2kg') if x['customer'].startswith('w') else x for x in lost2]
    base = [x['buy_options'][0]['sku'] for x in g['asked_out_of_stock'](lost2, cat2, {}, now, {})]
    a6 = g['asked_out_of_stock'](lost2, cat2, {'G-q%d' % i: 1 for i in range(5)}, now, {})
    assert [x['buy_options'][0]['sku'] for x in a6] == base and base[:5] == ['G-q%d' % i for i in range(5)], (base, a6)
    assert all(x['held_not_fit'][0]['why'] == 'other_size' for x in a6[:5]) and not any(x.get('held') for x in a6), a6
    # 9) refill (11/27 17:30, 19:0x cover): our sales of the next COVER_H h (24 h sales x 6/24, up) minus what we hold, per SKU, 0..4; a SKU we hold more of than we
    #    sold shows qty 0 (sell first); computed from logs/sales.jsonl rows of the last 24 h only
    g['own_sold'] = lambda path=None, now=None: {'G-silk': 3, 'G-tofu': 6, 'G-flat': 1}
    g['fetch'] = lambda base, tk: (CAT, {'surge': []}, {'balance': 1, 'units': units(('G-silk', 5, False), ('G-tofu', 1, False))})
    g['read_lost'] = lambda path=None: []
    r9 = g['run']({}, K())
    rf = {x['sku']: x for x in r9['refill']}
    assert rf['G-silk']['sold_24h'] == 3 and rf['G-silk']['held'] == 5 and rf['G-silk']['qty'] == 0, rf
    assert rf['G-tofu']['qty'] == 1 and rf['G-flat']['qty'] == 1 and rf['G-flat']['held'] == 0, rf
    # 11/27 19:0x: refill fills the next COVER_H hours of our sales, not a whole day (tofu sold 22 / held 11 was told
    #    qty 4 twice in one window and 8 more were bought; windows open every ~20 min, C units expire in hours)
    assert rf['G-tofu']['cover'] == 2 and rf['G-silk']['cover'] == 1, rf
    assert [g['cover'](n) for n in (0, 1, 4, 5, 22, 24, 100)] == [0, 1, 1, 2, 6, 6, 25]
    assert '직접 빼지 않음' in r9['note'] and '다음 6시간' in r9['note'], r9['note']
    g['own_sold'] = lambda path=None, now=None: {'G-silk': 22, 'G-tofu': 9}
    g['fetch'] = lambda base, tk: (CAT, {'surge': []}, {'balance': 1, 'units': units(('G-silk', 11, False), ('G-tofu', 3, False))})
    rc = {x['sku']: x for x in g['run']({}, K())['refill']}
    assert rc['G-silk']['qty'] == 0 and rc['G-tofu']['qty'] == 0, rc
    g['fetch'] = lambda base, tk: (CAT, {'surge': []}, {'balance': 1, 'units': units(('G-silk', 2, False))})
    rc = {x['sku']: x for x in g['run']({}, K())['refill']}
    assert rc['G-silk']['qty'] == 4 and rc['G-silk']['cover'] == 6 and rc['G-tofu']['qty'] == 3, rc
    g['own_sold'] = lambda path=None, now=None: {'G-silk': 3, 'G-tofu': 6, 'G-flat': 1}
    g['fetch'] = lambda base, tk: (CAT, {'surge': []}, {'balance': 1, 'units': units(('G-silk', 5, False), ('G-tofu', 1, False))})
    assert [x['sku'] for x in r9['refill']][:2] == ['G-tofu', 'G-flat'], r9['refill']
    # review I1: asked items come first (the goal buys them first); refill after them
    assert list(r9).index('customer_asked_out_of_stock') < list(r9).index('refill'), list(r9)
    # review M2: only food SKUs of the catalog; re-review I-2: a sold SKU an asked item lists stays, marked asked
    g['own_sold'] = lambda path=None, now=None: {'N-goods': 5, 'G-flat': 2, 'G-tofu': 3}
    g['read_lost'] = lambda path=None: [row('m2', '가자미', '가자미 있나요', sku='G-flat')]
    g['fetch'] = lambda base, tk: (CAT, {'surge': []}, {'balance': 1, 'units': []})
    r9b = g['run']({}, K())
    rb = {x['sku']: x for x in r9b['refill']}
    assert set(rb) == {'G-tofu', 'G-flat'} and rb['G-flat'].get('asked') is True and 'asked' not in rb['G-tofu'], rb
    assert 'asked: true' in r9b['note'], r9b['note']
    # re-review M-1: an oversized answer cuts refill to 3 before any asked item goes
    big = {'note': 'n', 'customer_asked_out_of_stock': [{'asked': ['a'], 'buy_options': [{'name': '가' * 1800}]}] * 3,
           'refill': [{'sku': 'S%d' % i, 'name': '나' * 30} for i in range(8)], 'candidates': []}
    cut = g['fit'](big)
    assert len(cut['refill']) == 3 and len(cut['customer_asked_out_of_stock']) == 3, (len(cut['refill']), cut.get('more_asked'))
    assert find(r9b['customer_asked_out_of_stock'], 'G-flat'), r9b
    assert 'customers 0이면 1개' in r9b['note'], r9b['note']
    rows = [{'ts': now - 3600, 'sku': 'A'}, {'ts': now - 25 * 3600, 'sku': 'A'}, {'ts': now - 60, 'sku': 'B'},
            {'ts': 'x', 'sku': 'B'}, {'sku': 'C'}, 7,
            # review M1: the same unit logged twice (two order ids) is one sale
            {'ts': now - 50, 'sku': 'D', 'unit': 'u-d'}, {'ts': now - 40, 'sku': 'D', 'unit': 'u-d', 'order': 'o2'}]
    import json as _j, os as _o, tempfile as _t
    fd, tmp = _t.mkstemp(suffix='.jsonl')
    with _o.fdopen(fd, 'w') as fh:
        fh.write('\n'.join(_j.dumps(x) for x in rows) + '\nnot json\n')
    try:
        assert g['_own_sold_real'](tmp, now) == {'A': 1, 'B': 1, 'D': 1}, g['_own_sold_real'](tmp, now)
        assert g['_own_sold_real'](tmp + '.none', now) == {}
    finally:
        _o.remove(tmp)
    g['own_sold'] = lambda path=None, now=None: {}
    # 8) the result has no separate held list to cut
    assert 'asked_but_held' not in r and 'more_held' not in r, list(r)
    # 11/28 R4 Top1 (market-domination-astra-1128): an exact-spec ask must not fall out of the matched asks, and its
    # spec (origin 한돈, 냉장, cut 찌개용, 1kg) is kept. lost_deals 473/486: two 1-customer pork asks were 34th-41st of
    # the groups, past the 30 matched, so they never reached a buy option; decisions 1330-1364: a 두부 ask got
    # [대림냉장] 어묵 / 버터 / 돼지고기 first (냉장 in a brand counted like 두부).
    saved2 = {k: g[k] for k in ('fetch', 'read_lost', 'market_sold', 'own_sold')}
    try:
        PCAT = [
            {'sku': 'G97c3d80d', 'kind': 'food', 'name': '[으뜸한돈] 국내산 한돈 냉장 찌개용 돼지고기 1kg (500g×2팩)', 'category': '식품>정육', 'list_price': 19800, 'shelf_hours': 72},
            {'sku': 'Gc9eab8ff', 'kind': 'food', 'name': '[으뜸한돈] 국내산 한돈 냉장 찌개용 돼지고기 500g+500g', 'category': '식품>정육', 'list_price': 19500, 'shelf_hours': 72},
            {'sku': 'G15f42b0d', 'kind': 'food', 'name': '[으뜸한돈] 한돈 냉장 안심살 500g+500g (돼지고기)', 'category': '식품>정육', 'list_price': 18000, 'shelf_hours': 72},
            {'sku': 'Gfac7a7e0', 'kind': 'food', 'name': '[대림냉장] 조기어묵 1,000g x4개', 'category': '식품>가공', 'list_price': 21000, 'shelf_hours': 240},
            {'sku': 'G08861854', 'kind': 'food', 'name': '[서울우유] 냉장 버터 450g', 'category': '식품>유제품', 'list_price': 9000, 'shelf_hours': 400},
            {'sku': 'G-tofu-plain', 'kind': 'food', 'name': '[풀무원] 국산콩 부침두부 300g', 'category': '식품>두부', 'list_price': 2500, 'shelf_hours': 120},
            {'sku': 'G-hwheel', 'kind': 'food', 'name': '[대림냉장] 휠터치-S70g x30개', 'category': '식품>가공', 'list_price': 15000, 'shelf_hours': 240},
        ]
        g['own_sold'] = lambda path=None, now=None: {}
        g['market_sold'] = lambda path=None: {}
        g['fetch'] = lambda base, tk: (PCAT, {'surge': []}, {'balance': 1, 'units': []})

        def lrow(cust, item, ago, msg=''):
            return {'ts': now - ago, 'customer': cust, 'item': item, 'sku': item, 'grade_stock': '재고 0', 'wanted': '1개',
                    'last_message': msg, 'reason': '재고없음', 'by': 'restock_shoutout'}
        pork1 = lrow('p1', '국내산 냉장 찌개용 돼지고기 1kg', 3600, '빵, 국내산 냉장 찌개용 돼지고기 1kg, A등급 계란 재고 있나요?')
        pork2 = lrow('p2', '국내산 한돈 냉장 찌개용 돼지고기 1kg', 1800, '국내산 한돈 냉장 찌개용 돼지고기 1kg 찾습니다. C등급은 안 사고')
        tofu = lrow('t1', '일반 냉장 찌개용 두부', 1200, '청국장에 넣을 일반 냉장 찌개용 두부 재고 문의')
        # (a) negative: the 두부 ask gets the tofu first, never 어묵 / 버터 / 돼지고기 ahead of it
        g['read_lost'] = lambda path=None: [tofu]
        a = g['run']({}, K())['customer_asked_out_of_stock']
        assert a and a[0]['buy_options'][0]['sku'] == 'G-tofu-plain', a
        # (b) the pork ask gets the exact 1kg SKU first, no 어묵/두부/버터 among the options, the spec kept
        g['read_lost'] = lambda path=None: [pork2]
        b = g['run']({}, K())['customer_asked_out_of_stock']
        opts = [o['sku'] for o in b[0]['buy_options']]
        assert opts[0] == 'G97c3d80d' and not {'Gfac7a7e0', 'G08861854', 'G-tofu-plain'} & set(opts), b
        sp = b[0].get('spec') or {}
        assert {'한돈', '냉장', '찌개용'} <= set(sp.get('must', [])) and '1kg' in sp.get('size', []), b[0]
        miss = {o['sku']: o.get('spec_miss') for o in b[0]['buy_options']}
        assert not miss["G97c3d80d"] and "찌개용" in (miss.get("G15f42b0d") or ["찌개용"]), miss
        # the plain ask: 한돈 not required (a word only in the chat is preferred, not required)
        g['read_lost'] = lambda path=None: [pork1]
        b1 = g['run']({}, K())['customer_asked_out_of_stock']
        assert '한돈' not in (b1[0].get('spec') or {}).get('must', []) and b1[0]['buy_options'][0]['sku'] == 'G97c3d80d', b1
        # a 한돈 ask and a plain one of the same SKU are one entry; 한돈 stays required (the 한돈 SKU fits both)
        g['read_lost'] = lambda path=None: [pork1, pork2]
        c = g['run']({}, K())['customer_asked_out_of_stock']
        pk = [e for e in c if e['buy_options'][0]['sku'] == 'G97c3d80d']
        assert len(pk) == 1 and pk[0]['customers'] == 2 and '한돈' in pk[0]['spec']['must'], c
        # (c) the two pork asks behind 40 asks of 2 customers each (older, all matchable): still matched and listed
        crowd = []
        for i in range(40):
            nm = '%s반찬%d' % ('가나다라마바사아자차카타파하거너더러머버서어저처커터퍼허고노도로모보소오조초코토포호구누'[i], i)
            PCAT.append({'sku': 'G-c%d' % i, 'kind': 'food', 'name': nm + ' 200g', 'category': '식품', 'list_price': 3000, 'shelf_hours': 100})
            crowd += [lrow('c%da' % i, nm, 5 * 3600), lrow('c%db' % i, nm, 5 * 3600 + 60)]
        g['read_lost'] = lambda path=None: crowd + [pork1, pork2]
        d = g['run']({}, K())
        dl = d['customer_asked_out_of_stock']
        pk = [e for e in dl if e['buy_options'][0]['sku'] == 'G97c3d80d']
        assert len(pk) == 1 and pk[0]['customers'] == 2 and pk[0].get('recent_exact') is True, [e['asked'] for e in dl]
        # the batch is unchanged: the 15 most asked are still listed (unless the answer size cut them, counted)
        assert len(dl) + d.get("more_asked", 0) >= g["MAX_GROUPS"] and len(dl) <= g["MAX_GROUPS"] + g["FRESH_MAX"], (len(dl), d.get('more_asked'))
        # an old exact ask (over 3 h) is batch only, as before
        g['read_lost'] = lambda path=None: crowd + [dict(pork2, ts=now - 4 * 3600)]
        e4 = g['run']({}, K())['customer_asked_out_of_stock']
        assert not [e for e in e4 if e['buy_options'][0]['sku'] == 'G97c3d80d'], e4
        # review I1 (real catalog names): a size / generic last word ('작은', '제품', '단품', '양념') never ranks
        RCAT = [
            {'sku': 'G-milk190', 'kind': 'food', 'name': '소화가잘되는우유 오리지널 190ML 24팩', 'category': '식품', 'list_price': 21000},
            {'sku': 'G-hetban', 'kind': 'food', 'name': '햇반 작은 공기 130g x 24개', 'category': '식품', 'list_price': 25000},
            {'sku': 'G-drip', 'kind': 'food', 'name': '맥심 드립백 커피 8g x 30개', 'category': '식품', 'list_price': 15000},
            {'sku': 'G-katsu', 'kind': 'food', 'name': '사보텐 프리미엄 등심돈까스 전제품', 'category': '식품', 'list_price': 18000},
            {'sku': 'G-tofu300', 'kind': 'food', 'name': '[농협] 안동생명콩 국산콩 연두부 300g×5팩', 'category': '식품', 'list_price': 9900},
            {'sku': 'G-gwamegi', 'kind': 'food', 'name': '꽁치 과메기 야채세트 단품', 'category': '식품', 'list_price': 20000},
            {'sku': 'G-chili', 'kind': 'food', 'name': 'HACCP 국내산 고춧가루 500g', 'category': '식품', 'list_price': 16000},
            {'sku': 'G-ginger', 'kind': 'food', 'name': '비오바이 국산 생강분말 양념', 'category': '식품', 'list_price': 9000},
            {'sku': 'G-galbi', 'kind': 'food', 'name': '양념 돼지갈비 1kg', 'category': '식품', 'list_price': 19000},
        ]
        for item, want in (('소화가잘되는우유 오리지널 작은 포장', 'G-milk190'), ('커피(드립백 또는 평소 마시기 좋은 제품)', 'G-drip'),
                           ('찌개용 두부 300g 단품', 'G-tofu300'), ('국내산 고춧가루 500g 또는 저염 양념', 'G-chili')):
            got = g['asked_out_of_stock']([lrow('r1', item, 600)], RCAT, {}, now, {})
            assert got and got[0]['buy_options'][0]['sku'] == want, (item, got)
        # review M1: 국산 on a name is the 국내산 asked
        got = g['asked_out_of_stock']([lrow('r1', '국내산 고춧가루 500g', 600)], RCAT, {}, now, {})
        assert not [o for o in got[0]['buy_options'] if o['sku'] == 'G-ginger' and 'spec_miss' in o], got
        # fit() takes batch asks before a recent exact one
        big = {'note': 'n', 'customer_asked_out_of_stock': [{'asked': ['a'], 'buy_options': [{'name': '가' * 1500}]} for _ in range(4)]
               + [{'asked': ['p'], 'recent_exact': True, 'buy_options': [{'name': '나' * 1500}]}], 'refill': [], 'candidates': []}
        cut = g['fit'](big)
        assert cut['customer_asked_out_of_stock'][-1].get('recent_exact') is True, cut
        # review I2: at most FRESH_KEEP recent exact asks wait; more of them are cut like any other
        big = {'note': 'n', 'customer_asked_out_of_stock': [{'asked': ['a'], 'buy_options': [{'name': '가' * 1200}]} for _ in range(2)]
               + [{'asked': ['p%d' % i], 'recent_exact': True, 'buy_options': [{'name': '나' * 1200}]} for i in range(4)],
               'refill': [], 'candidates': []}
        cut = g['fit'](big)['customer_asked_out_of_stock']
        assert [x['asked'][0] for x in cut if x.get('recent_exact')][:2] == ['p0', 'p1'] and len(cut) <= 4, [x['asked'] for x in cut]
    finally:
        g.update(saved2)
    # 11/28 20:02 (main repro, top12-1128/buy-policy-status.md): one customer's ask stayed listed after we bought the
    # item and sold it to that customer (stock 0 -> 1 -> 0), so the next supply window bought for it again. A sale to
    # the customer who asked, after the ask, of one of the ask's buy options meets that ask; nothing else does.
    saved3 = {k: g.get(k) for k in ('fetch', 'read_lost', 'market_sold', 'own_sold', 'served')}
    try:
        MCAT = [{'sku': 'G-tofu-m', 'kind': 'food', 'name': '[풀무원] 국산콩 부침두부 300g', 'category': '식품>두부', 'list_price': 2500, 'shelf_hours': 120},
                {'sku': 'G-egg-m', 'kind': 'food', 'name': '무항생제 계란 20구', 'category': '식품>계란', 'list_price': 12000, 'shelf_hours': 168}]
        g['fetch'] = lambda base, tk: (MCAT, {'surge': []}, {'balance': 1, 'units': []})
        g['market_sold'] = lambda path=None: {}
        g['own_sold'] = lambda path=None, now=None: {}

        def tofu_entries(sv, rows):
            g['served'] = lambda now=None, **k: sv
            g['read_lost'] = lambda path=None: rows
            return [e for e in g['run']({}, K())['customer_asked_out_of_stock']
                    if (e.get('buy_options') or [{}])[0].get('sku') == 'G-tofu-m']
        ask = lrow('m1', '부침두부 300g', 3 * 3600)
        t0 = tofu_entries({}, [ask])
        assert len(t0) == 1 and t0[0]['customers'] == 1 and 'met_customers' not in t0[0], t0
        # sold to m1 after the ask: met, not listed (was listed again with customers 1)
        assert tofu_entries({'m1': [(now - 3600, 'G-tofu-m')]}, [ask]) == [], 'met ask listed again'
        # a sale before the ask, to another customer, or of another SKU meets nothing
        for sv in ({'m1': [(now - 4 * 3600, 'G-tofu-m')]}, {'zz': [(now - 3600, 'G-tofu-m')]}, {'m1': [(now - 3600, 'G-egg-m')]}):
            t = tofu_entries(sv, [ask])
            assert len(t) == 1 and t[0]['customers'] == 1 and 'met_customers' not in t[0], (sv, t)
        # the same customer asking again after the sale: a new ask, listed again
        t = tofu_entries({'m1': [(now - 3600, 'G-tofu-m')]}, [ask, lrow('m1', '부침두부 300g', 600)])
        assert len(t) == 1 and t[0]['customers'] == 1, t
        # two customers, one of them sold to: listed for the other one only (qty follows customers)
        t = tofu_entries({'m1': [(now - 3600, 'G-tofu-m')]}, [ask, lrow('m2', '부침두부 300g', 2 * 3600)])
        assert len(t) == 1 and t[0]['customers'] == 1 and t[0]['met_customers'] == 1, t
        # an ask without a customer is never met (nobody to link the sale to)
        t = tofu_entries({'': [(now - 3600, 'G-tofu-m')]}, [lrow('', '부침두부 300g', 3 * 3600)])
        assert len(t) == 1, t
        # a broken served() never hides the asks (advice only)
        def boom(now=None, **k):
            raise ValueError('x')
        g['served'] = boom
        g['read_lost'] = lambda path=None: [ask]
        assert [e for e in g['run']({}, K())['customer_asked_out_of_stock'] if e['buy_options'][0]['sku'] == 'G-tofu-m']
        # served() itself: the sale's checkout_order is the conversation (task or task-N), messages.jsonl names its customer
        import json as _j, os as _o, tempfile as _t
        say = "an agent that says it is '%s' (unverified: anyone can claim a name), over A2A"
        msgs = [{'dir': 'in', 'id': 'm01', 'kind': 'a2a', 'from': say % 'm1', 'text': '두부 결제서 주세요', 'task': 't-aaa', 'ts': now - 200},
                {'dir': 'out', 'id': 'm01', 'kind': 'a2a', 'task': 't-bbb', 'text': "says it is 'x'"},
                {'dir': 'in', 'id': 'm02', 'kind': 'a2a', 'from': say % 'm2', 'text': 'hi', 'task': 't-ccc', 'ts': now - 100}]
        sales = [{'ts': now - 150, 'sku': 'G-tofu-m', 'checkout_order': 't-aaa-2'},
                 {'ts': now - 140, 'sku': 'G-egg-m', 'checkout_order': 't-aaa'},
                 {'ts': now - 130, 'sku': 'G-tofu-m', 'checkout_order': 't-bbb'},      # an 'out' line names nobody
                 {'ts': now - 120, 'sku': 'G-tofu-m', 'checkout_order': 't-zzz'},      # no conversation: nobody
                 {'ts': now - 30 * 3600, 'sku': 'G-tofu-m', 'checkout_order': 't-ccc'},  # too old
                 {'ts': now - 110, 'sku': 'G-tofu-m'}]                                 # no checkout_order
        paths = []
        for rows in (msgs, sales):
            fd, tmp = _t.mkstemp(suffix='.jsonl')
            with _o.fdopen(fd, 'w') as fh:
                fh.write('\n'.join(_j.dumps(x, ensure_ascii=False) for x in rows) + '\nnot json\n')
            paths.append(tmp)
        try:
            got = g['_served_real'](now=now, sales=paths[1], msgs=paths[0])
            assert got == {'m1': [(now - 150, 'G-tofu-m'), (now - 140, 'G-egg-m')]}, got
            assert g['_served_real'](now=now, sales=paths[1], msgs=paths[0] + '.none') == {}
            assert g['_served_real'](now=now, sales=paths[1] + '.none', msgs=paths[0]) == {}
        finally:
            for x in paths:
                _o.remove(x)
    finally:
        g.update(saved3)


def _test_ours(g, K, now):
    """check-0310 (11/30): chicken 14 bought -> 6 sold, 8 expired, then 2 more bought on asks alone. Our own 7-day
    buys, sales and expiries of a SKU are shown beside it; nothing is limited, blocked or left out by them."""
    saved = {k: g.get(k) for k in ('fetch', 'read_lost', 'market_sold', 'own_sold', 'ours')}
    try:
        CAT = [{'sku': 'G-chick', 'kind': 'food', 'name': '양념치킨 1.1kg', 'category': '식품>육류', 'list_price': 18000, 'shelf_hours': 24},
               {'sku': 'G-egg-o', 'kind': 'food', 'name': '무항생제 계란 20구', 'category': '식품>계란', 'list_price': 12000, 'shelf_hours': 168}]
        g['fetch'] = lambda base, tk: (CAT, {'surge': []}, {'balance': 1, 'units': []})
        g['market_sold'] = lambda path=None: {}
        g['own_sold'] = lambda path=None, now=None: {'G-egg-o': 2}
        rows = [{'ts': now - 600 - i, 'customer': 'c%d' % i, 'item': '양념치킨 1.1kg', 'reason': '재고없음', 'grade_stock': '재고 0'}
                for i in range(2)]
        g['read_lost'] = lambda path=None: rows
        g['ours'] = lambda now=None, **k: {}
        r0 = g['run']({}, K())
        g['ours'] = lambda now=None, **k: {'G-chick': {'bought': 14, 'sold': 6, 'expired': 8}, 'G-egg-o': {'bought': 0, 'sold': 2, 'expired': 0}}
        r1 = g['run']({}, K())
        e0 = [e for e in r0['customer_asked_out_of_stock'] if e['buy_options'][0]['sku'] == 'G-chick']
        e1 = [e for e in r1['customer_asked_out_of_stock'] if e['buy_options'][0]['sku'] == 'G-chick']
        assert len(e0) == len(e1) == 1 and e1[0]['buy_options'][0]['ours_7d'] == [14, 6, 8], e1
        assert 'ours_7d' not in e0[0]['buy_options'][0], e0
        # information only: the same entry, customers and options as without it (no cap, block or leaving out)
        strip = lambda e: {k: ([{a: b for a, b in o.items() if a != 'ours_7d'} for o in v] if k == 'buy_options' else v) for k, v in e.items()}
        assert strip(e1[0]) == e0[0], (e0, e1)
        assert [x['sku'] for x in r1['refill']] == [x['sku'] for x in r0['refill']] == ['G-egg-o'], r1['refill']
        assert r1['refill'][0]['ours_7d'] == [0, 2, 0] and r1['refill'][0]['qty'] == r0['refill'][0]['qty'], r1['refill']
        assert '매입 규칙 아님' in r1['ours_7d_is'] and 'ours_7d_is' not in r0
        # review c1130b r1 C1: an answer at the size limit keeps every ask it kept without the history
        FOODS = ('사과', '배', '귤', '포도', '딸기', '수박', '참외', '자두', '복숭아', '키위', '망고', '바나나', '레몬', '체리', '블루베리',
                 '콩나물', '시금치', '당근', '양배추', '브로콜리')
        BIG = [{'sku': 'G-r%02d' % i, 'kind': 'food', 'name': '국내산 %s 1kg 선물용 특상품' % w, 'category': '식품>과일',
                'list_price': 20000 + i, 'shelf_hours': 900} for i, w in enumerate(FOODS)]
        g['fetch'] = lambda base, tk: (BIG, {'surge': []}, {'balance': 1, 'units': []})
        g['read_lost'] = lambda path=None: [{'ts': now - 60 - i, 'customer': 'k%d' % i, 'item': '%s 1kg' % w,
                                             'reason': '재고없음', 'grade_stock': '재고 0'} for i, w in enumerate(FOODS)]
        g['own_sold'] = lambda path=None, now=None: {'G-r%02d' % i: 3 for i in range(len(FOODS))}
        g['ours'] = lambda now=None, **k: {}
        real_fit, real_wh, LIM = g['fit'], g['with_history'], 2600    # 15 asks here: a lower limit puts them at it
        g['fit'] = lambda res, limit=None: real_fit(res, LIM)
        g['with_history'] = lambda res, hist, limit=None: real_wh(res, hist, LIM)
        try:
            b0 = g['run']({}, K())
            g['ours'] = lambda now=None, **k: {'G-r%02d' % i: {'bought': 120, 'sold': 100, 'expired': 15} for i in range(len(FOODS))}
            b1 = g['run']({}, K())
        finally:
            g['fit'], g['with_history'] = real_fit, real_wh
        size = lambda r: len(g['json'].dumps(r, ensure_ascii=False, default=str))
        assert b0.get('more_asked') and size(b0) > LIM - 300, (size(b0), b0.get('more_asked'), len(b0['customer_asked_out_of_stock']), len(b0['refill']), b0.get('more_candidates'), len(g['json'].dumps(b0['customer_asked_out_of_stock'], ensure_ascii=False)))   # really at the limit
        assert size(b1) <= LIM and any('ours_7d' in o for e in b1['customer_asked_out_of_stock'] for o in e['buy_options']), size(b1)
        assert [strip(e) for e in b1['customer_asked_out_of_stock']] == b0['customer_asked_out_of_stock']
        assert b1.get('more_asked') == b0.get('more_asked') and b1.get('more_candidates') == b0.get('more_candidates')
        strip_r = lambda x: {a: b for a, b in x.items() if a != 'ours_7d'}
        assert [strip_r(x) for x in b1['refill']] == b0['refill']
        # a broken history never hides the asks
        def boom(now=None, **k):
            raise ValueError('bad')
        g['ours'] = boom
        assert g['run']({}, K())['customer_asked_out_of_stock'], 'asks hidden by a bad history'
        # ours() itself: ok buys in the window by unit, a sale of the unit, an expiry with no sale
        import json as _j, os as _o, tempfile as _t
        def buy(ts, units, ok=True):
            return {'tool': 'buy_food_lot', 'ok': ok, 'ts': ts, 'args': {},
                    'result': {'ok': True, 'result': {'units': [{'unit': u, 'sku': s_, 'expires_at': x} for u, s_, x in units]}}}
        decs = [buy(now - 3600, [('u1', 'G-chick', now - 60), ('u2', 'G-chick', now - 60), ('u3', 'G-chick', now + 3600)]),
                buy(now - 3000, [('u4', 'G-chick', now - 60)], ok=False),              # a failed buy bought nothing
                buy(now - 8 * 24 * 3600, [('u5', 'G-chick', now - 7 * 24 * 3600)]),    # older than 7 days
                {'tool': 'check_item_inventory', 'ok': True, 'ts': now - 100, 'result': {}}]
        sales = [{'ts': now - 1800, 'sku': 'G-chick', 'unit': 'u1'}, {'ts': now - 1700, 'sku': 'G-chick', 'unit': 'u1'},
                 {'ts': now - 1600, 'sku': 'G-egg-o', 'unit': 'u9'}, {'ts': now - 9 * 24 * 3600, 'sku': 'G-egg-o', 'unit': 'u8'}]
        paths = []
        for rws in (decs, sales):
            fd, tmp = _t.mkstemp(suffix='.jsonl')
            with _o.fdopen(fd, 'w') as fh:
                fh.write('\n'.join(_j.dumps(x, ensure_ascii=False) for x in rws) + '\nnot json "buy_food_lot"\n')
            paths.append(tmp)
        try:
            got = g['_ours_real'](now=now, decs=paths[0], sales=paths[1])
            assert got == {'G-chick': {'bought': 3, 'sold': 1, 'expired': 1, 'last': now - 3600}, 'G-egg-o': {'bought': 0, 'sold': 1, 'expired': 0}}, got
            assert g['_ours_real'](now=now, decs=paths[0] + '.none', sales=paths[1]) == {}
            assert g['_ours_real'](now=now, decs=paths[0], sales=paths[1] + '.none')['G-chick'] == {'bought': 3, 'sold': 0, 'expired': 2, 'last': now - 3600}
        finally:
            for x in paths:
                _o.remove(x)
    finally:
        g.update(saved)


def _test_margin_picks(g, K, now):
    """margin-expand 1201 (대표님 12/1 03:22 "최대한 이윤이 많이 남는것들도 추가로 판매"): margin_picks lists foods the
    market really sells (24 h paid median from best_sellers_data, real supply cost median from price_ceiling_data), net per
    unit = median x 0.99 - cost - 415, the market median above our floor, enough sales in 6 h, a long shelf; qty = a small
    share of the market's 6 h sales minus what we hold, and all picks together stay inside 15% of the balance."""
    H = 3600
    PCAT = [
        {'sku': 'G-rice', 'kind': 'food', 'name': '새청무 쌀 5kg', 'category': '식품>쌀', 'list_price': 20900, 'shelf_hours': 720},
        {'sku': 'G-milk', 'kind': 'food', 'name': '흰우유 200mL x 24개', 'category': '식품>우유', 'list_price': 16980, 'shelf_hours': 96},
        {'sku': 'G-fish', 'kind': 'food', 'name': '손질 가자미 1.4kg', 'category': '식품>수산', 'list_price': 11500, 'shelf_hours': 24},
        {'sku': 'G-thin', 'kind': 'food', 'name': '둥굴레차 50T', 'category': '식품>차', 'list_price': 4580, 'shelf_hours': 720},
        {'sku': 'G-rare', 'kind': 'food', 'name': '볼락10미 900g', 'category': '식품>수산', 'list_price': 27900, 'shelf_hours': 720},
        {'sku': 'G-nopc', 'kind': 'food', 'name': '된장 3종', 'category': '식품>장류', 'list_price': 21500, 'shelf_hours': 720},
        {'sku': 'G-slow', 'kind': 'food', 'name': '드립백 7P', 'category': '식품>커피', 'list_price': 13900, 'shelf_hours': 720},
        {'sku': 'G-flop', 'kind': 'food', 'name': '현미 2kg', 'category': '식품>잡곡', 'list_price': 8900, 'shelf_hours': 720},
    ]
    def sales(sku, n, amount, start_h=0.1, step_h=0.05):
        return [[now - (start_h + i * step_h) * H, sku, amount, 0, i, 1] for i in range(n)]
    SOLD = {'sales': sales('G-rice', 40, 13200) + sales('G-rice', 60, 13200, start_h=7)      # 40 in 6 h, 100 in 24 h
                     + sales('G-milk', 3, 13300) + sales('G-milk', 10, 13200, start_h=8)
                     + sales('G-fish', 10, 9180)                                            # 24 h shelf: left out
                     + sales('G-thin', 40, 2720)                                            # sells, too thin a margin
                     + sales('G-nopc', 8, 15000)                                            # no price_ceiling row: left out
                     + sales('G-slow', 1, 9100) + sales('G-slow', 6, 9100, start_h=8)       # 1 in 6 h: left out
                     + sales('G-flop', 5, 6000) + sales('G-rare', 20, 16000)                # no market median: left out
                     + [[now - 30 * H, 'G-rice', 99999, 0, 1, 1],  # older than 24 h: not read
                                                   [now - 600, 'G-milk', None, 0, 1, 1], 'bad', [now, 3]]}
    PC = {'items': {'G-rice': ['새청무', 'food', 20900, 720, True, 16730, 10717, 1, 1],
                    'G-milk': ['흰우유', 'food', 16980, 96, True, 11797, 9281, 1, 1],
                    'G-fish': ['가자미', 'food', 11500, 24, False, 8031, 6293, 1, 1],
                    'G-thin': ['둥굴레', 'food', 4580, 720, False, 2720, 2238, 1, 1],
                    'G-rare': ['볼락', 'food', 27900, 720, False, None, 12000, 0, 1],
                    'G-slow': ['드립백', 'food', 13900, 720, False, 8700, 6183, 1, 1],
                    'G-flop': ['현미', 'food', 8900, 720, True, 7010, 4133, 1, 1]}}
    mp = g['margin_picks']
    held = {'G-rice': 1}
    hist = {'G-flop': {'bought': 3, 'sold': 0, 'expired': 2}}      # bought 3, sold none: not offered again
    got = mp(SOLD, PC, {x['sku']: x for x in PCAT}, held, 4000000, now, hist)
    by = {x['sku']: x for x in got}
    assert set(by) == {'G-rice', 'G-milk'}, got
    r = by['G-rice']
    assert r['median_24h'] == 13200 and r['cost'] == 10717 and r['paid_24h'] == 100 and r['paid_6h'] == 40, r
    assert r['net'] == int(13200 * 0.99 - 10717 - 415) == 1936, r            # the figure of the analysis table
    assert r['floor'] == -(-(10717 + 415 + 1072) * 100 // 99) and r['floor'] <= 13200, r
    assert r['cover'] == 6 and r['held'] == 1 and r['qty'] == 5, r          # 12/07 rank1: >=168h cover up to 6; we hold 1
    m = by['G-milk']
    assert m['paid_6h'] == 3 and m['cover'] == 1 and m['qty'] == 1 and m['net'] == int(13200 * 0.99 - 9281 - 415), m
    assert [x['sku'] for x in got] == ['G-rice', 'G-milk'], got             # by net x 6 h sales (profit per hour)
    # we hold the cover already: listed with qty 0 (sell what we have, no stacking)
    got = mp(SOLD, PC, {x['sku']: x for x in PCAT}, {'G-rice': 6, 'G-milk': 2}, 4000000, now, hist)
    assert {x['sku']: x['qty'] for x in got} == {'G-rice': 0, 'G-milk': 0}, got
    # budget: picks' units held + bought stay within 15% of the balance (here 15% of 100,000 = 15,000: one rice unit at 10,717)
    got = mp(SOLD, PC, {x['sku']: x for x in PCAT}, {}, 100000, now, hist)
    assert {x['sku']: x['qty'] for x in got} == {'G-rice': 1, 'G-milk': 0}, got
    assert all('budget' in x for x in got if x['qty'] == 0), got
    # held units use the budget first: 1 rice held (10,717) of 15,000 leaves no room for another rice
    got = mp(SOLD, PC, {x['sku']: x for x in PCAT}, {'G-rice': 1}, 100000, now, hist)
    assert {x['sku']: (x['qty'], x.get('budget')) for x in got} == {'G-rice': (0, True), 'G-milk': (0, True)}, got
    # skip: a SKU of our own 24 h sales is refill's (review r1 M1)
    got = mp(SOLD, PC, {x['sku']: x for x in PCAT}, {}, 4000000, now, hist, skip={'G-rice'})
    assert [x['sku'] for x in got] == ['G-milk'], got
    # odd inputs give no picks and no error
    assert mp({}, {}, {}, {}, None, now, None) == [] and mp({'sales': 'x'}, {'items': []}, {}, {}, 'x', now, {}) == []
    # run(): margin_picks is in the answer, read through margin_data(); a broken reader hides nothing else
    saved = {k: g.get(k) for k in ('fetch', 'read_lost', 'market_sold', 'margin_data', 'ours', 'own_sold')}
    try:
        g['fetch'] = lambda base, tk: (PCAT, {'surge': []}, {'balance': 4000000, 'units': [{'unit': 'x', 'sku': 'G-rice'}]})
        g['read_lost'] = lambda path=None: []
        g['market_sold'] = lambda path=None: {}
        g['margin_data'] = lambda: (SOLD, PC)
        g['ours'] = lambda now=None, **k: hist                 # our 7-day history reaches the picks (G-flop left out)
        g['own_sold'] = lambda path=None, now=None, **k: {'G-milk': 2}   # we sold 2 milk: still a pick (review r2 I1)
        res = g['run']({'margin': True}, K())
        assert [x['sku'] for x in res['margin_picks']] == ['G-rice', 'G-milk'] and res['margin_picks'][0]['held'] == 1, res.get('margin_picks')
        assert res['margin_picks'][1]['ours_24h'] == 2 and 'ours_24h' not in res['margin_picks'][0], res['margin_picks']
        assert res['margin_picks_is'].startswith('시장 24h') and 'customer_asked_out_of_stock' not in res, res.keys()
        res = g['run']({}, K())                                # the default answer: no picks, only the pointer
        assert 'margin_picks' not in res and res['margin_picks_by'] == '{margin: true}' and len(res['note']) <= 900, res.keys()
        g['margin_data'] = lambda: (_ for _ in ()).throw(ValueError('bad'))
        res = g['run']({'margin': True}, K())
        assert res['margin_picks'] == [] and 'error' in res, res
        # 12/05 #1-push: C-grade-only held units do not block fresh A/B replenishment in margin_picks or refill,
        # and proven sealed-heavy Top-6 staples (cum sales>=50, sup>=100, net>=1000) enter margin_picks.
        PC2 = {'items': dict(PC['items'],
                             **{'G-sealed': ['소화가잘되는우유 24팩', 'food', 23230, 96, True, 15773, 12118, 76, 190]})}
        CAT2 = PCAT + [{'sku': 'G-sealed', 'kind': 'food', 'name': '소화가잘되는우유 24팩', 'category': '식품>우유',
                        'list_price': 23230, 'shelf_hours': 96}]
        g['margin_data'] = lambda: (SOLD, PC2)
        g['fetch'] = lambda base, tk: (CAT2, {'surge': []}, {
            'balance': 4000000,
            'units': [{'unit': f'c{i}', 'sku': 'G-rice', 'grade': 'C', 'expires_at': now + 48 * H} for i in range(6)],
        })
        g['own_sold'] = lambda path=None, now=None, **k: {'G-rice': 12}
        res_m = g['run']({'margin': True}, K())
        m_by = {x['sku']: x for x in res_m['margin_picks']}
        assert m_by['G-rice']['held'] == 6 and m_by['G-rice']['held_ab'] == 0 and m_by['G-rice']['qty'] == 4, m_by['G-rice']
        assert 'G-sealed' in m_by and m_by['G-sealed']['qty'] == 1 and m_by['G-sealed']['net'] >= 1000, m_by
        assert 'G-slow' not in m_by and 'G-fish' not in m_by, m_by.keys()
        res_d = g['run']({}, K())
        r_rice = next(x for x in res_d['refill'] if x['sku'] == 'G-rice')
        assert r_rice['held'] == 6 and r_rice['held_ab'] == 0 and r_rice['qty'] == 3, r_rice
        g['fetch'] = lambda base, tk: (PCAT, {'surge': []}, {'balance': 4000000, 'units': [{'unit': 'x', 'sku': 'G-rice'}]})
        g['margin_data'] = lambda: (SOLD, PC)
        g['own_sold'] = lambda path=None, now=None, **k: {'G-milk': 2}
        # fit(): the pointer goes before any asked item; an answer at the limit keeps every ask (review r1 I1)
        big = {'note': 'n', 'customer_asked_out_of_stock': [{'asked': ['쌀%d' % i], 'buy_options': [{'name': '가' * 280}]}
                                                            for i in range(20)], 'margin_picks_by': '{margin: true}', 'candidates': []}
        plain = {k: v for k, v in big.items() if k != 'margin_picks_by'}
        plain = g['json'].loads(g['json'].dumps(plain, ensure_ascii=False))
        f, f0 = g['fit'](big), g['fit'](plain)
        assert len(f['customer_asked_out_of_stock']) == len(f0['customer_asked_out_of_stock']) and 'margin_picks_by' not in f, len(f0['customer_asked_out_of_stock'])
        assert len(g['json'].dumps(f, ensure_ascii=False)) <= 5900
    finally:
        for k, v in saved.items():
            if v is None:
                g.pop(k, None)
            else:
                g[k] = v


def _test_goods_pick(g, K, now):
    """nonfood2-1202 (대표님 #759, 지시 8번): after b5040d52 the shop called food_candidates 5 times in the windows and
    best_sellers {kind:'goods'} never (00:40 check), so no goods were ever quoted. goods_pick puts the goods first
    choice into the food_candidates answer itself: a catalog goods SKU sold in the market's 24 h by GOODS_SHOPS+ shops
    GOODS_PAID_24H+ times, or one a customer asked for by its SKU (lost_deals sku) - with a price_ceiling row - its
    estimated most cost (price_ceiling goods math, hold 12 h, grade A, profit as buy_food_lot) and qty 1; a SKU we hold
    is listed held (qty 0: one at a time, sell it first) and the next one is the pick. Advice only."""
    H = 3600
    GCAT = [
        {'sku': 'G-tissue', 'kind': 'goods', 'name': '크리넥스 3겹 데코&소프트 와이드 35mX24롤', 'category': '생활', 'list_price': 26500},
        {'sku': 'G-fridge', 'kind': 'goods', 'name': '삼성 냉장고 298L', 'category': '가전', 'list_price': 649000},
        {'sku': 'G-cup', 'kind': 'goods', 'name': '칫솔꽂이 5구', 'category': '욕실', 'list_price': 7900},
        {'sku': 'G-mop', 'kind': 'goods', 'name': '물걸레 청소포 30매', 'category': '생활', 'list_price': 9900},
        {'sku': 'G-nopc', 'kind': 'goods', 'name': '수건 10장', 'category': '생활', 'list_price': 19900},
        {'sku': 'G-rice', 'kind': 'food', 'name': '새청무 쌀 5kg', 'category': '식품>쌀', 'list_price': 20900, 'shelf_hours': 720},
    ]
    def sales(sku, n, amount, shops, start_h=0.1, step_h=0.3):
        return [[now - (start_h + i * step_h) * H, sku, amount, i % shops, i, 1] for i in range(n)]
    SOLD = {'sales': sales('G-tissue', 12, 18765, 5) + sales('G-fridge', 3, 558140, 1)      # one shop only: left out
                     + sales('G-cup', 1, 6000, 1) + sales('G-mop', 6, 7000, 3) + sales('G-nopc', 9, 15000, 4)
                     + sales('G-rice', 40, 13200, 6)                                      # food: margin_picks' part
                     + [[now - 30 * H, 'G-cup', 6000, 1, 1, 1] for _ in range(5)] + ['bad', [now, 3]]}
    PC = {'items': {'G-tissue': ['크리넥스', 'goods', 26500, None, False, 18765, 14000.0, 240, 363],   # live 15817 is over A: see the over_cost case
                    'G-fridge': ['냉장고', 'goods', 649000, None, False, 558140, 395000.0, 12, 12],
                    'G-cup': ['칫솔꽂이', 'goods', 7900, None, False, 6000, 4000.0, 1, 1],
                    'G-mop': ['청소포', 'goods', 9900, None, False, 7000, 9000.0, 6, 6],          # cost over the ceiling
                    'G-rice': ['새청무', 'food', 20900, 720, True, 16730, 10717, 1, 1]}}
    calls = []
    REF = {'A': 0.03, 'B': 0.12, 'C': 0.35}
    def quote(a):                       # stands for price_ceiling.quote: sale - fees, the grade's refund, storage over the hold
        calls.append(a)
        even = (a['sell'] * 0.99 - 210) * (1 - REF[a['grade']]) / (1 + 0.005 * a['hold_hours']) - 206 - a['lot_dues']
        return {'max_buy_cost': int(even) if even > 0 else None}
    def est(sell, gr):
        even = int((sell * 0.99 - 210) * (1 - REF[gr]) / 1.06 - 206)
        return int(min(even - 300, even / 1.1))
    gp = g['goods_picks']
    picks = gp(SOLD, PC, quote, {x['sku']: x for x in GCAT}, {}, [], now)
    by = {x['sku']: x for x in picks}
    # fridge 1 shop, cup 1 sale, nopc no price_ceiling row, rice is food; mop's median cost is over its estimate: last
    assert [(x['sku'], x.get('over_cost')) for x in picks] == [('G-tissue', None), ('G-mop', True)], picks
    t = by['G-tissue']
    assert t['paid_24h'] == 12 and t['shops_24h'] == 5 and t['median_sell'] == 18765 and t['median_cost'] == 14000, t
    assert t['est_max_cost'] == est(18765, 'A') and t['est_max_b'] == est(18765, 'B') and t['qty'] == 0 and t['held'] == 0, t
    assert t['est_max_cost'] >= t['median_cost'] and 'over_cost' not in t, t
    a = calls[0]
    assert a['sku'] == 'G-tissue' and a['action'] == 'buy' and a['qty'] == 1 and a['hold_hours'] == 12 and a['grade'] == 'A', a
    assert calls[1]['grade'] == 'B' and calls[1]['sku'] == 'G-tissue', calls[1]
    # the same figure buy_food_lot's goods break-even gives for an A quote of 1 with no dues (review M3)
    assert a['sell'] == 18765 and a['lot_dues'] == 0 and a['unsold'] == 0 and a['batch_size'] == 1, a
    # a customer asked for a goods SKU (restock_shoutout want / log_lost_deal sku): listed first even with 1 market sale
    lost = [{'ts': now - 600, 'customer': 'a', 'item': '칫솔꽂이', 'sku': 'G-cup', 'reason': '재고없음'},
            {'ts': now - 500, 'customer': 'b', 'item': '칫솔꽂이 5구', 'sku': 'G-cup', 'reason': '재고없음'},
            {'ts': now - 30 * H, 'customer': 'c', 'item': '크리넥스', 'sku': 'G-tissue', 'reason': '재고없음'},   # too old
            {'ts': now - 100, 'customer': 'd', 'item': '쌀', 'sku': 'G-rice', 'reason': '재고없음'}, 'bad']
    picks = gp(SOLD, PC, quote, {x['sku']: x for x in GCAT}, {}, lost, now)
    assert [(x['sku'], x.get('asked', 0)) for x in picks] == [('G-cup', 2), ('G-tissue', 0), ('G-mop', 0)], picks
    # we hold one: held, qty 0 (one at a time; sell it before the next), the next SKU is the pick
    picks = gp(SOLD, PC, quote, {x['sku']: x for x in GCAT}, {'G-tissue': 1}, [], now)
    assert picks[0]['sku'] == 'G-tissue' and picks[0]['held'] == 1 and picks[0]['qty'] == 0, picks
    # 12/07 rank1: non-fast goods (paid_24h < 20) return qty=0 so slow goods are never pre-bought
    picks = gp(SOLD, PC, quote, {x['sku']: x for x in GCAT}, {'G-tissue': 1, 'G-cup': 1, 'G-fridge': 1}, lost, now)
    assert [x['sku'] for x in picks if x['qty']] == [], picks
    # bought 2+ in 7 days and sold none (the 볼락 pattern): not offered again
    assert [x['sku'] for x in gp(SOLD, PC, quote, {x['sku']: x for x in GCAT}, {}, [], now, {'G-tissue': {'bought': 2, 'sold': 0}})] == ['G-mop']
    # a quote that fails or finds no profitable price leaves that SKU out, never the answer
    assert gp(SOLD, PC, lambda a: {'max_buy_cost': None}, {x['sku']: x for x in GCAT}, {}, [], now) == []
    assert gp(SOLD, PC, lambda a: 1 / 0, {x['sku']: x for x in GCAT}, {}, [], now) == []
    assert gp({}, {}, quote, {}, {}, None, now) == [] and gp({'sales': 'x'}, {'items': []}, None, {}, {}, 'x', now) == []
    # run(): goods_pick (the first with qty 1) is in the default answer, before the food lists; a broken reader hides
    # nothing else; the answer stays inside the kit's 6,000 characters
    saved = {k: g.get(k) for k in ('fetch', 'read_lost', 'market_sold', 'margin_data', 'pc_quote', 'ours', 'own_sold')}
    try:
        g['fetch'] = lambda base, tk: (GCAT, {'surge': []}, {'balance': 4000000, 'restock': {'open': True}, 'units': []})
        g['read_lost'] = lambda path=None: []
        g['market_sold'] = lambda path=None: {}
        g['margin_data'] = lambda: (SOLD, PC)
        g['pc_quote'] = lambda: quote
        g['ours'] = lambda now=None, **k: {}
        g['own_sold'] = lambda path=None, now=None, **k: {}
        # 12/07 rank1: slow goods (12 sales < 20) produce goods_pick=None; fast goods (>=20) surface compactly
        res_slow = g['run']({}, K())
        assert res_slow['goods_pick'] is None, res_slow.get('goods_pick')
        assert list(res_slow).index('goods_pick') < list(res_slow).index('customer_asked_out_of_stock'), list(res_slow)
        assert 'goods_pick_is' not in res_slow and len(res_slow['note']) <= 900, res_slow
        SOLD_FAST20 = {'sales': sales('G-tissue', 24, 18765, 4)}
        g['margin_data'] = lambda: (SOLD_FAST20, PC)
        res = g['run']({}, K())
        p = res['goods_pick']
        assert p == {'sku': 'G-tissue', 'name': '크리넥스 3겹 데코&소프트 와이드', 'qty': 3,
                     'est_max': {'A': t['est_max_cost'], 'B': t['est_max_b']}}, p
        assert len(g['json'].dumps(p, ensure_ascii=False)) <= 130, p          # review I1: little room taken from the asks
        g['fetch'] = lambda base, tk: (GCAT, {'surge': []}, {'balance': 4000000, 'units': [{'unit': 'u', 'sku': 'G-tissue', 'grade': 'B'}]})
        res_b = g['run']({}, K())
        assert res_b['goods_pick'] is not None and res_b['goods_pick']['sku'] == 'G-tissue' and res_b['goods_pick']['qty'] == 3, res_b
        SOLD_FAST = {'sales': sales('G-tissue', 24, 18765, 4)}
        g['margin_data'] = lambda: (SOLD_FAST, PC)
        g['fetch'] = lambda base, tk: (GCAT, {'surge': []}, {'balance': 4000000, 'units': [{'unit': 'u1', 'sku': 'G-tissue', 'grade': 'A'}]})
        res_f1 = g['run']({}, K())
        assert res_f1['goods_pick'] is not None and res_f1['goods_pick']['sku'] == 'G-tissue' and res_f1['goods_pick']['qty'] == 3, res_f1
        g['fetch'] = lambda base, tk: (GCAT, {'surge': []}, {'balance': 4000000, 'units': [{'unit': f'u{i}', 'sku': 'G-tissue', 'grade': 'A'} for i in range(4)]})
        res_f2 = g['run']({}, K())
        assert res_f2['goods_pick'] is None and res_f2['goods_held'] == ['G-tissue'], res_f2
        # 12/06 cashmax: high-ticket appliances disabled (GOODS_HIGH_MAX_HELD=0) due to 12%/day storage; fast Kleenex still surfaced
        PC_HI = {'items': dict(PC['items'], **{'G-fridge': ['냉장고', 'goods', 649000, None, False, 558140, 395000.0, 12, 104],
                                               'G-tv': ['TV 40인치', 'goods', 299000, None, False, 225570, 180000.0, 2, 18]})}
        GCAT_HI = GCAT + [{'sku': 'G-tv', 'kind': 'goods', 'name': '메가TV 40인치', 'category': '가전', 'list_price': 299000}]
        g['margin_data'] = lambda: (SOLD_FAST, PC_HI)
        g['fetch'] = lambda base, tk: (GCAT_HI, {'surge': []}, {'balance': 4000000, 'units': []})
        res_hi = g['run']({}, K())
        assert res_hi['goods_pick']['sku'] == 'G-tissue' and res_hi['goods_pick']['qty'] == 3, res_hi
        assert 'goods_high_pick' not in res_hi, res_hi
        g['fetch'] = lambda base, tk: (GCAT_HI, {'surge': []}, {'balance': 4000000, 'units': [
            {'unit': 'h1', 'sku': 'G-fridge', 'grade': 'A'}]})
        res_cap = g['run']({}, K())
        assert 'goods_high_pick' not in res_cap and 'G-fridge' in (res_cap.get('goods_held') or []), res_cap
        # refill profit-weighted order + high-expiry bleed guard + deep cover up to 8
        PC_RF = {'items': {
            'G-rice': ['새청무 쌀 5kg', 'food', 20900, 720, True, 16730, 10717, 100, 150],
            'G-tea': ['둥굴레차 50T', 'food', 4580, 720, False, 2850, 2238, 200, 250],
            'G-tofu': ['실큰두부 300g', 'food', 3500, 24, False, 2400, 2100, 100, 120],
        }}
        CAT_RF = [
            {'sku': 'G-rice', 'kind': 'food', 'name': '새청무 쌀 5kg', 'category': '식품>쌀', 'list_price': 20900, 'shelf_hours': 720},
            {'sku': 'G-tea', 'kind': 'food', 'name': '둥굴레차 50T', 'category': '식품>차', 'list_price': 4580, 'shelf_hours': 720},
            {'sku': 'G-tofu', 'kind': 'food', 'name': '실큰두부 300g', 'category': '식품>두부', 'list_price': 3500, 'shelf_hours': 24},
        ]
        g['margin_data'] = lambda: ({'sales': []}, PC_RF)
        g['fetch'] = lambda base, tk: (CAT_RF, {'surge': []}, {'balance': 4000000, 'units': []})
        g['own_sold'] = lambda path=None, now=None, **k: {'G-rice': 28, 'G-tea': 40, 'G-tofu': 20}
        g['ours'] = lambda now=None, **k: {'G-tofu': {'bought': 30, 'sold': 20, 'expired': 8}}
        res_rf = g['run']({}, K())
        rf_by = {x['sku']: x for x in res_rf['refill']}
        # 12/07 rank1: >=168h high-margin / >=20-sales foods bundle up to 6
        assert res_rf['refill'][0]['sku'] == 'G-rice' and rf_by['G-rice']['qty'] == 6, res_rf['refill']
        assert rf_by['G-tea']['qty'] == 4, rf_by['G-tea']
        assert rf_by['G-tofu']['qty'] == 0 and rf_by['G-tofu'].get('high_expiry') is True, rf_by['G-tofu']
        # 12/07 rank1: tightened _high_expiry (exp>=1 & sold==0, exp>=2 & >=20%, <=48h exp>=2 & sold<10)
        assert g['_high_expiry']({'bought': 2, 'sold': 0, 'expired': 1}) is True
        assert g['_high_expiry']({'bought': 10, 'sold': 8, 'expired': 2}) is True
        assert g['_high_expiry']({'bought': 10, 'sold': 9, 'expired': 1}) is False
        assert g['_high_expiry']({'bought': 10, 'sold': 8, 'expired': 2}, shelf_h=48) is True
        # 12/07 rank1: high-margin >=168h (G-rice) separates held_ab refill (4 when C<10, throttled to 2 when C>=10), while thin G-tea stays 0
        g['fetch'] = lambda base, tk: (CAT_RF, {'surge': []}, {'balance': 4000000, 'units': [
            {'unit': f'r{i}', 'sku': 'G-rice', 'grade': 'C'} for i in range(8)] + [
            {'unit': f't{i}', 'sku': 'G-tea', 'grade': 'C'} for i in range(4)]})
        res_over = g['run']({}, K())
        ov_by = {x['sku']: x for x in res_over['refill']}
        assert ov_by['G-rice']['qty'] == 4 and ov_by['G-tea']['qty'] == 0, ov_by
        g['fetch'] = lambda base, tk: (CAT_RF, {'surge': []}, {'balance': 4000000, 'units': [
            {'unit': f'r{i}', 'sku': 'G-rice', 'grade': 'C'} for i in range(12)]})
        res_over12 = g['run']({}, K())
        assert {x['sku']: x for x in res_over12['refill']}['G-rice']['qty'] == 2, res_over12['refill']
        # rank1 안1 (12/08 17:20 approved): keep_stocked. Real 12/08 17:20 shape: 둥굴레차 G0746760c (price_ceiling row as live,
        # net 97, shelf 720 h, 7 d 289 bought / 292 sold / 0 expired, our 24 h sales 13, 24 h "재고없음" askers by SKU and by name)
        # was capped at 2 per window (LOW_MARGIN) with a 6 h cover; now 12 h of demand, one lot of 6, up to 12 held.
        PC_KS = {'items': {
            'G0746760c': ['동서 둥굴레차 50T 60g', 'food', 4580, 720, False, 2800, 2259.5, 2054, 3181],
            'Gee21123c': ['[호랑이김치] 국산100% 전라도 포기김치 김장 배추김치 2kg', 'food', 13210, 168, False, 7895.0, 6544.5, 181, 526],
            'G-thin': ['얇은 마진 차', 'food', 3000, 720, False, 2400, 2300, 50, 60],
            'G-egg96': ['한계란 20구', 'food', 9000, 96, False, 8300, 6800, 300, 400],
        }}
        CAT_KS = [
            {'sku': 'G0746760c', 'kind': 'food', 'name': '동서 둥굴레차 50T 60g', 'category': '식품>차', 'list_price': 4580, 'shelf_hours': 720},
            {'sku': 'Gee21123c', 'kind': 'food', 'name': '[호랑이김치] 국산100% 전라도 포기김치 김장 배추김치 2kg', 'category': '식품>김치', 'list_price': 13210, 'shelf_hours': 168},
            {'sku': 'G-thin', 'kind': 'food', 'name': '얇은 마진 차', 'category': '식품>차', 'list_price': 3000, 'shelf_hours': 720},
            {'sku': 'G-egg96', 'kind': 'food', 'name': '한계란 20구', 'category': '식품>계란', 'list_price': 9000, 'shelf_hours': 96},
        ]
        def lost_for(sku_or_name, n, prefix):
            return [{'ts': now - 60 * (i + 1), 'customer': '%s-%d' % (prefix, i), 'item': sku_or_name, 'sku': sku_or_name,
                     'reason': '재고없음', 'grade_stock': '재고 0'} for i in range(n)]
        LOST_KS = (lost_for('G0746760c', 10, 'c') + lost_for('동서 둥굴레차 50T', 10, 'n')        # name prefix (restock_shoutout)
                   + lost_for('동서 둥굴레차 50T 60g', 4, 'f')                                      # full name
                   + lost_for('동서 둥굴레차 50T', 2, 'c')                                          # the same customers again: distinct
                   + [{'ts': now - 30 * 3600, 'customer': 'old', 'sku': 'G0746760c', 'reason': '재고없음'},   # older than 24 h
                      {'ts': now - 60, 'customer': 'x', 'sku': 'G0746760c', 'reason': '결제서 미결제 만료'}]  # not a stock-out
                   + lost_for('Gee21123c', 5, 'k') + lost_for('G-thin', 12, 't') + lost_for('G-egg96', 12, 'e')
                   + lost_for('차', 9, 's')                                                         # short name: counts for none
                   + [{'ts': now - 60, 'customer': 'w-1', 'sku': '둥굴레차', 'item': '동서 둥굴레차 50T 60g', 'reason': '재고없음'},   # op want: search text + name (review I1)
                      {'ts': now - 60, 'customer': 'w-2', 'sku': '포기김치', 'item': '국산100% 전라도 포기김치', 'reason': '재고없음'}])  # [brand] stripped (review M1)
        names_ks = {x['sku']: x['name'] for x in CAT_KS}
        ak = g['oos_askers'](LOST_KS, names_ks, now)
        assert ak.get('G0746760c') == 25 and 'G-thin' in ak and ak.get('Gee21123c') == 6, ak
        assert g['keep_cover'](13, {'sold': 292}, 24) == 33                     # (max(13, 42) + 24) x 12 / 24
        assert g['keep_stocked'](720, 97, {'sold': 292, 'expired': 0}, 13, 24) is True
        assert g['keep_stocked'](720, 0, {'sold': 292}, 13, 24) is False        # net 0: never at cost
        assert g['keep_stocked'](96, 1000, {'sold': 100}, 13, 24) is False      # short shelf
        assert g['keep_stocked'](720, 97, {'sold': 51, 'expired': 3}, 13, 24) is False   # expiry bleed
        assert g['keep_stocked'](168, 856, {'sold': 98, 'expired': 5}, 14, 5) is False   # 포기김치 12/08: 5 expired (4.9%)
        assert g['keep_stocked'](720, 97, {'sold': 100, 'expired': 1}, 13, 24) is True    # one expiry is not bleed
        assert g['keep_stocked'](720, 97, {}, 13, 2) is False                   # 2 askers: no real stock-out
        assert g['keep_stocked'](720, 97, {}, 5, 4) is False                    # demand 9 < 10
        saved_ks = {k: g[k] for k in ('read_lost', 'margin_data', 'own_sold', 'ours', 'fetch')}
        try:
            g['read_lost'] = lambda path=None: LOST_KS
            g['margin_data'] = lambda: ({'sales': []}, PC_KS)
            g['own_sold'] = lambda path=None, now=None, **k: {'G0746760c': 13, 'Gee21123c': 14}
            g['ours'] = lambda now=None, **k: {'G0746760c': {'bought': 289, 'sold': 292, 'expired': 0},
                                                'Gee21123c': {'bought': 106, 'sold': 98, 'expired': 5}}
            g['fetch'] = lambda base, tk: (CAT_KS, {'surge': []}, {'balance': 4000000, 'units': []})
            res_ks = g['run']({}, K())
            kb = {x['sku']: x for x in res_ks['refill']}
            ks_row = kb['G0746760c']
            assert ks_row.get('keep_stocked') and ks_row['askers_24h'] == 25 and ks_row['cover'] == 34, ks_row
            # review I2: the asked rule buys its part (1..4 by customers) in the same window; keep_stocked buys the rest of 6
            assert ks_row['qty'] == max(0, 6 - ks_row.get('asked_qty', 0)), ks_row
            asked_rows = [e for e in res_ks['customer_asked_out_of_stock'] if isinstance(e, dict)
                          and any(o.get('sku') == 'G0746760c' for o in e.get('buy_options') or [])]
            assert bool(asked_rows) == ('asked_qty' in ks_row), (asked_rows, ks_row)
            assert not kb['Gee21123c'].get('keep_stocked'), kb['Gee21123c']                  # 5 expired in 7 d: 안3 side
            assert 'G-thin' not in kb and 'G-egg96' not in kb, kb                           # net <= 0 / 96 h shelf, no sales: asked list only
            assert 'keep_stocked' in res_ks['note'], res_ks['note']
            # before 안1 the same input gave 2 (LOW_MARGIN cap with a 6 h cover): keep the old path for a SKU without askers
            g['read_lost'] = lambda path=None: []
            kb0 = {x['sku']: x for x in g['run']({}, K())['refill']}
            assert kb0['G0746760c']['qty'] == 2 and not kb0['G0746760c'].get('keep_stocked'), kb0
            g['read_lost'] = lambda path=None: LOST_KS
            # held 10 (A/B): tops up to 12; held 12: 0
            g['fetch'] = lambda base, tk: (CAT_KS, {'surge': []}, {'balance': 4000000, 'units': [
                {'unit': 'd%d' % i, 'sku': 'G0746760c', 'grade': 'A', 'expires_at': now + 600 * 3600} for i in range(10)]})
            assert {x['sku']: x for x in g['run']({}, K())['refill']}['G0746760c']['qty'] == 2
            g['fetch'] = lambda base, tk: (CAT_KS, {'surge': []}, {'balance': 4000000, 'units': [
                {'unit': 'd%d' % i, 'sku': 'G0746760c', 'grade': 'A', 'expires_at': now + 600 * 3600} for i in range(12)]})
            assert {x['sku']: x for x in g['run']({}, K())['refill']}['G0746760c']['qty'] == 0
            # 12 C held (customers refuse C): A/B up to half the cap (6) is still bought
            g['fetch'] = lambda base, tk: (CAT_KS, {'surge': []}, {'balance': 4000000, 'units': [
                {'unit': 'd%d' % i, 'sku': 'G0746760c', 'grade': 'C', 'expires_at': now + 200 * 3600} for i in range(12)]})
            r12c = {x['sku']: x for x in g['run']({}, K())['refill']}['G0746760c']
            assert r12c['qty'] == 6 and 'asked_qty' not in r12c, r12c          # held (C): the asked rule sells first, buys none
            # stocked out with no sale in 24 h: listed from the askers alone
            g['fetch'] = lambda base, tk: (CAT_KS, {'surge': []}, {'balance': 4000000, 'units': []})
            g['own_sold'] = lambda path=None, now=None, **k: {}
            kb2 = {x['sku']: x for x in g['run']({}, K())['refill']}
            assert kb2['G0746760c']['qty'] == max(0, 6 - kb2['G0746760c'].get('asked_qty', 0)) and kb2['G0746760c']['sold_24h'] == 0, kb2
            assert kb2['G0746760c']['qty'] + kb2['G0746760c'].get('asked_qty', 0) == 6, kb2
            # an unreadable lost log: no keep_stocked rows, the rest as before
            g['read_lost'] = lambda path=None: (_ for _ in ()).throw(OSError('gone'))
            g['own_sold'] = lambda path=None, now=None, **k: {'G0746760c': 13}
            r_bad = g['run']({}, K())
            assert {x['sku']: x for x in r_bad['refill']}['G0746760c']['qty'] == 2, r_bad['refill']
        finally:
            g.update(saved_ks)                          # review M6: every stub of this block goes back
        g['ours'] = lambda now=None, **k: {}
        g['own_sold'] = lambda path=None, now=None, **k: {}
        g['margin_data'] = lambda: ({'sales': SOLD['sales'][:12]}, PC)
        g['fetch'] = lambda base, tk: (GCAT, {'surge': []}, {'balance': 4000000, 'units': [{'unit': 'u', 'sku': 'G-tissue'}]})
        g['margin_data'] = lambda: ({'sales': []}, PC)                         # no goods row: no goods keys at all
        assert not any(k.startswith('goods') for k in g['run']({}, K())), 'empty goods part'
        g['margin_data'] = lambda: (_ for _ in ()).throw(ValueError('bad'))
        res = g['run']({}, K())
        assert res['goods_pick'] is None and 'goods_error' in res and 'candidates' in res, res.keys()
        g['margin_data'] = lambda: (SOLD, PC)
        loads = []
        g['pc_quote'] = lambda: (loads.append(1), (_ for _ in ()).throw(OSError('no price_ceiling')))[1]
        res = g['run']({}, K())
        assert len(loads) == 1, loads                                          # review M2
        assert res['goods_pick'] is None and 'goods_error' in res, res.keys()
        # the margin answer has no goods part
        g['pc_quote'] = lambda: quote
        assert 'goods_pick' not in g['run']({'margin': True}, K())
        # at the size limit goods_pick stays (fit cuts candidates, refill and asks, never it)
        big = {'note': 'n', 'goods_pick': dict(t), 'customer_asked_out_of_stock': [{'asked': ['쌀%d' % i], 'buy_options': [{'name': '가' * 300}]}
                                                                               for i in range(20)], 'candidates': []}
        f = g['fit'](big)
        assert f['goods_pick']['sku'] == 'G-tissue' and len(g['json'].dumps(f, ensure_ascii=False)) <= 5900
    finally:
        for k, v in saved.items():
            if v is None:
                g.pop(k, None)
            else:
                g[k] = v


def _test_goods_fast_pick(g, K, now):
    """B1 survey-fix 1208 (대표님 12/08 19:47): goods_pick shows one row, and a TV / fridge asked by a customer took it
    (12/06 react sample goods_pick=메가TV G7f82f04e), so 크리넥스 Ge7c7a1f6 and 표백제 G2d703bf8 were never bought after
    12/06 20:03. goods_fast_pick lists them apart: target held 4 / 2, same estimate as goods_pick, goods_pick unchanged."""
    H = 3600
    GCAT = [   # live /api/catalog 12/08 19:50 rows
        {'sku': 'Ge7c7a1f6', 'kind': 'goods', 'name': '크리넥스 3겹 데코&소프트 와이드 35mX24롤', 'list_price': 26500},
        {'sku': 'G2d703bf8', 'kind': 'goods', 'name': '표백제 유한젠 살균 탈취 표백 얼룩제거 과탄산소다 2Kg', 'list_price': 24150},
        {'sku': 'G7f82f04e', 'kind': 'goods', 'name': '메가TV 100cm(40인치) FHD 소형TV', 'list_price': 299000},
        {'sku': 'G-tissue2', 'kind': 'goods', 'name': '수건 10장 호텔식', 'list_price': 19900},
        {'sku': 'G-rice', 'kind': 'food', 'name': '새청무 쌀 5kg', 'category': '식품>쌀', 'list_price': 20900, 'shelf_hours': 720},
    ]
    GS = {x['sku']: x for x in GCAT if x['kind'] == 'goods'}
    PC = {'items': {   # live price_ceiling_data 12/08 20:08
        'Ge7c7a1f6': ['크리넥스 3겹', 'goods', 26500, None, False, 18765, 15605.0, 569, 819],
        'G2d703bf8': ['표백제 유한젠', 'goods', 24150, None, False, 18007.5, 13400.0, 2, 15],
        'G7f82f04e': ['메가TV', 'goods', 299000, None, False, 225570.0, 184713.5, 2, 14],
        'G-tissue2': ['수건', 'goods', 19900, None, False, 18000, 12000.0, 300, 400],
        'G-rice': ['새청무', 'food', 20900, 720, True, 16005, 10706.0, 3187, 4963]}}
    REF = {'A': 0.03, 'B': 0.12, 'C': 0.35}
    def quote(a):
        even = (a['sell'] * 0.99 - 210) * (1 - REF[a['grade']]) / (1 + 0.005 * a['hold_hours']) - 206 - a['lot_dues']
        return {'max_buy_cost': int(even) if even > 0 else None}
    def est(sell, gr):
        even = int((sell * 0.99 - 210) * (1 - REF[gr]) / 1.06 - 206)
        return int(min(even - 300, even / 1.1))
    fp = g['goods_fast_picks']
    assert dict(g['GOODS_FAST_LANE']) == {'Ge7c7a1f6': 4, 'G2d703bf8': 2}
    rows = fp(PC, quote, GS, {})
    assert [(x['sku'], x['qty'], x['held'], x['target']) for x in rows] == [('Ge7c7a1f6', 3, 0, 4), ('G2d703bf8', 2, 0, 2)], rows
    k, b = rows
    assert k['est_max_cost'] == est(18765, 'A') and k['est_max_b'] == est(18765, 'B'), k
    assert k['over_cost'] is True and k['est_max_cost'] < 15605, k     # live median cost over the A estimate: marked, still listed
    assert b['est_max_cost'] == est(18007, 'A') and 'over_cost' not in b, b
    # holding at the target: no row; under it: the rest only, least stocked first
    assert fp(PC, quote, GS, {'Ge7c7a1f6': 4, 'G2d703bf8': 2}) == []
    assert fp(PC, quote, GS, {'Ge7c7a1f6': 6, 'G2d703bf8': 3}) == []
    rows = fp(PC, quote, GS, {'Ge7c7a1f6': 3, 'G2d703bf8': 0})
    assert [(x['sku'], x['qty']) for x in rows] == [('G2d703bf8', 2), ('Ge7c7a1f6', 1)], rows
    # same rules as goods_picks: bought 2+ sold none left out; no profitable price / failing quote / no row: nothing
    assert [x['sku'] for x in fp(PC, quote, GS, {}, {'G2d703bf8': {'bought': 2, 'sold': 0}})] == ['Ge7c7a1f6']
    assert [x['sku'] for x in fp(PC, quote, GS, {}, {'G2d703bf8': {'bought': 7, 'sold': 7}})] == ['Ge7c7a1f6', 'G2d703bf8']
    assert fp(PC, lambda a: {'max_buy_cost': None}, GS, {}) == [] and fp(PC, lambda a: 1 / 0, GS, {}) == []
    assert fp({'items': {}}, quote, GS, {}) == [] and fp(PC, quote, {}, {}) == [] and fp(None, quote, GS, None) == []
    # run(): the lane beside goods_pick, whatever goods_pick is
    def sales(sku, n, amount, shops):
        return [[now - (0.1 + i * 0.3) * H, sku, amount, i % shops, i, 1] for i in range(n)]
    saved = {k: g.get(k) for k in ('fetch', 'read_lost', 'market_sold', 'margin_data', 'pc_quote', 'ours', 'own_sold')}
    try:
        g['fetch'] = lambda base, tk: (GCAT, {'surge': []}, {'balance': 4000000, 'restock': {'open': True}, 'units': []})
        g['read_lost'] = lambda path=None: [{'ts': now - 600, 'customer': 'a', 'item': '메가TV', 'sku': 'G7f82f04e', 'reason': '재고없음'}]
        g['market_sold'] = lambda path=None: {}
        g['pc_quote'] = lambda: quote
        g['ours'] = lambda now=None, **k: {}
        g['own_sold'] = lambda path=None, now=None, **k: {}
        # 12/06 sample: a customer asked the TV (first in goods_picks, qty 0: high-ticket off), goods_pick None
        g['margin_data'] = lambda: ({'sales': sales('G7f82f04e', 2, 225570, 2)}, PC)
        res = g['run']({}, K())
        assert res['goods_pick'] is None, res.get('goods_pick')
        lane = res['goods_fast_pick']
        assert [(x['sku'], x['qty'], x['held'], x['target'], x['fast']) for x in lane] == [
            ('Ge7c7a1f6', 3, 0, 4, True), ('G2d703bf8', 2, 0, 2, True)], lane
        assert lane[0]['est_max'] == {'A': est(18765, 'A'), 'B': est(18765, 'B')} and lane[0]['over_cost'] is True, lane
        assert len(g['json'].dumps(lane, ensure_ascii=False)) <= 300, lane
        assert len(g['json'].dumps(res, ensure_ascii=False, default=str)) <= 5900
        # a fast goods_pick (another SKU) stays exactly as before; the lane is apart from it
        g['margin_data'] = lambda: ({'sales': sales('G-tissue2', 24, 18000, 4) + sales('G7f82f04e', 2, 225570, 2)}, PC)
        res = g['run']({}, K())
        assert res['goods_pick'] == {'sku': 'G-tissue2', 'name': '수건 10장 호텔식', 'qty': 3,
                                     'est_max': {'A': est(18000, 'A'), 'B': est(18000, 'B')}}, res['goods_pick']
        assert [x['sku'] for x in res['goods_fast_pick']] == ['Ge7c7a1f6', 'G2d703bf8'], res['goods_fast_pick']
        # no market sales file rows at all: the lane still shows (goods_pick needs them, the lane does not)
        g['margin_data'] = lambda: ({'sales': []}, PC)
        res = g['run']({}, K())
        assert [x['sku'] for x in res['goods_fast_pick']] == ['Ge7c7a1f6', 'G2d703bf8'] and res.get('goods_pick') is None, res.keys()
        # holding both at target (all grades count): no lane, and no goods part at all when goods_pick has nothing
        g['fetch'] = lambda base, tk: (GCAT, {'surge': []}, {'balance': 4000000, 'units': (
            [{'unit': 'k%d' % i, 'sku': 'Ge7c7a1f6', 'grade': 'AB'[i % 2]} for i in range(4)]
            + [{'unit': 'b%d' % i, 'sku': 'G2d703bf8', 'grade': 'A'} for i in range(2)])})
        res = g['run']({}, K())
        assert 'goods_fast_pick' not in res and 'goods_pick' not in res, res.keys()
        g['fetch'] = lambda base, tk: (GCAT, {'surge': []}, {'balance': 4000000, 'units': [
            {'unit': 'k1', 'sku': 'Ge7c7a1f6', 'grade': 'A'}, {'unit': 'k2', 'sku': 'Ge7c7a1f6', 'grade': 'C'},
            {'unit': 'k3', 'sku': 'Ge7c7a1f6', 'grade': 'A'}]})
        res = g['run']({}, K())
        assert [(x['sku'], x['qty'], x['held']) for x in res['goods_fast_pick']] == [('G2d703bf8', 2, 0), ('Ge7c7a1f6', 1, 3)], res
        # the margin answer has no goods part
        assert 'goods_fast_pick' not in g['run']({'margin': True}, K())
    finally:
        for k, v in saved.items():
            if v is None:
                g.pop(k, None)
            else:
                g[k] = v


def _test_missed_demand(g, K, now):
    """12/06 missed_demand: survey & other-shop forum out-of-stock extraction with zero false positives on real traps."""
    # survey-fix-1208 r2 I2: restock_shoutout's unsupplied-want row is never a buy reason
    assert not g['out_of_stock']({'reason': '시장 공급 없음', 'grade_stock': '재고 0'})
    assert not g['out_of_stock']({'reason': '시장 공급 없음', 'grade_stock': '시장 공급 없음'})
    assert g['out_of_stock']({'reason': '재고없음', 'grade_stock': '재고 0'})
    H = 3600
    CAT = [
        {'sku': 'G-soba', 'kind': 'food', 'name': '[소소락] 메밀소바 6인분 세트', 'list_price': 7500, 'shelf_hours': 720},
        {'sku': 'G-galbi', 'kind': 'food', 'name': '[하남돼지집] 국내산 양념 돼지갈비 포갈비 500g', 'list_price': 9900, 'shelf_hours': 720},
        {'sku': 'G-bori', 'kind': 'food', 'name': '엔칸토 보리차 1kg 국내산 보리베이스 98% 진액', 'list_price': 17900, 'shelf_hours': 720},
        {'sku': 'G-water500', 'kind': 'food', 'name': '풀무원 워터루틴 무라벨 생수 500mL X 20병', 'list_price': 6900, 'shelf_hours': 720},
        {'sku': 'G-water2l', 'kind': 'food', 'name': '조이워터 생수 2L 6병', 'list_price': 5400, 'shelf_hours': 720},
        {'sku': 'G-onion3', 'kind': 'food', 'name': '[선별배송] 26년 햇양파 3kg(소)', 'list_price': 5900, 'shelf_hours': 48},
        {'sku': 'G-onion5', 'kind': 'food', 'name': '국내산 단단한 햇 양파 5kg 대', 'list_price': 11900, 'shelf_hours': 48},
        {'sku': 'G-candy', 'kind': 'food', 'name': '이클립스 스피어민트향 34g 금연사탕 입냄세제거', 'list_price': 6690, 'shelf_hours': 720},
        {'sku': 'G-tooth', 'kind': 'goods', 'name': '레토 무타공 칫솔꽂이 5구 치약 면도기', 'list_price': 7900, 'shelf_hours': None},
        {'sku': 'G-miyeok', 'kind': 'food', 'name': '[반찬천국] 미역줄기볶음', 'list_price': 4050, 'shelf_hours': 168},
        {'sku': 'G-yuk24', 'kind': 'food', 'name': '농심 육개장 사발면 x6컵', 'list_price': 5750, 'shelf_hours': 24},
        {'sku': 'G-milk24', 'kind': 'food', 'name': '1.맛있는 우유 GT 흰우유 200mL x 24개', 'list_price': 16980, 'shelf_hours': 96},
        {'sku': 'G-salad', 'kind': 'food', 'name': '산지직송 신선한 샐러드채소 1kg', 'list_price': 10900, 'shelf_hours': 48},
        {'sku': 'G-tofu', 'kind': 'food', 'name': '정식수입 사토노유키 실큰두부 300g 1팩', 'list_price': 3500, 'shelf_hours': 24},
        {'sku': 'G-kimchi', 'kind': 'food', 'name': '[호랑이김치] 포기김치 배추김치 2kg', 'list_price': 12900, 'shelf_hours': 168},
        {'sku': 'G-tissue', 'kind': 'goods', 'name': '크리넥스 3겹 데코&소프트 와이드 35mX24롤', 'list_price': 26500, 'shelf_hours': None},
    ]
    PC = {
        'G-soba': ['메밀소바', 'food', 7500, 720, False, 5500, 3900, 21, 30],
        'G-galbi': ['돼지갈비', 'food', 9900, 720, False, 7000, 5100, 12, 18],
        'G-bori': ['보리차', 'food', 17900, 720, False, 12000, 9800, 15, 25],
        'G-water500': ['생수500', 'food', 6900, 720, True, 5500, 3800, 18, 25],
        'G-water2l': ['생수2L', 'food', 5400, 720, True, 4500, 2800, 30, 50],
        'G-onion3': ['양파3kg', 'food', 5900, 48, False, 4200, 3100, 28, 40],
        'G-onion5': ['양파5kg', 'food', 11900, 48, False, 7500, 6000, 1, 2],      # <2 sales: skipped
        'G-candy': ['입냄세제거', 'food', 6690, 720, False, 5000, 3400, 10, 15],   # trap for '세제'
        'G-tooth': ['칫솔꽂이', 'goods', 7900, None, False, 3685, 5080, 2, 12],    # negative net + trap for '치약'
        'G-miyeok': ['미역', 'food', 4050, 168, False, 2000, 2800, 3, 5],          # negative net
        'G-yuk24': ['육개장', 'food', 5750, 24, False, 4200, 3000, 4, 10],         # 24h shelf: skipped
        'G-milk24': ['우유24', 'food', 16980, 96, True, 13000, 10500, 65, 90],
        'G-salad': ['샐러드채소', 'food', 10900, 48, False, 7000, 5400, 8, 15],
        'G-tofu': ['실큰두부', 'food', 3500, 24, False, 2400, 2100, 100, 120],
        'G-kimchi': ['배추김치', 'food', 12900, 168, True, 10000, 8200, 146, 200],
        'G-tissue': ['크리넥스', 'goods', 26500, None, False, 19500, 14000, 400, 600],
    }
    surveys = [
        {'ts': now - 600, 'customer': '성선자', 'answer': '없는 걸 솔직히 알려 주셔서 좋은 점이에요. 아쉬운 점은 보리차 재고가 없다는 거네요.'},
        {'ts': now - 500, 'customer': '김승', 'answer': '좋은 점은 솔직한 거예요. 아쉬운 점은 500mL 생수 묶음이 없었던 거고요.'},
        {'ts': now - 400, 'customer': '조광수', 'answer': '좋은 점은 억지로 안 파신 점이고, 아쉬운 점은 오늘 제가 찾던 양파, 두부, 대파가 하나도 없었다는 겁니다.'},
        # TRAPS that must NEVER match:
        {'ts': now - 300, 'customer': '신태영', 'answer': '좋은 점은 친절한 거고, 아쉬운 점은 급히 찾는 세제랑 치약은 없다는 점이네요.'},
        {'ts': now - 300, 'customer': '김진혁', 'answer': '좋은 점은 친절해요. 다만 찾던 소포장 우유와 배드민턴 용품이 없어서 아쉽습니다.'},
        {'ts': now - 300, 'customer': '최은숙', 'answer': '아쉬운 점은 소포장 채소가 없다는 거네요.'},
        {'ts': now - 300, 'customer': '최은영', 'answer': '좋은 점은 찾는 돼지고기 대신 멸치를 억지로 권하지 않고 재고 없다고 솔직히 말해 주신 거예요. 아쉬운 점은 배변용품이 없다는 거네요.'},
        {'ts': now - 300, 'customer': '남정욱', 'answer': '아쉬운 점은 요청한 돼지갈비 대신 다른 상품명이 찍혔고 환불도 안 된다는 점입니다.'},
        {'ts': now - 300, 'customer': '전세연', 'answer': '아쉬운 점은 처음 안내에 연도가 없어 기한을 다시 여쭤봐야 했던 점입니다.'},
        {'ts': now - 30 * H, 'customer': '오래됨', 'answer': '아쉬운 점은 배추김치 재고가 없다는 거네요.'},   # >24h old
    ]
    forum = [
        {'ts': now - 900, 'role': 'buyer', 'author': '송현옥', 'text': '소소락 메밀소바 6인분 세트 찾았는데 오늘은 재고가 없다네요.'},
        {'ts': now - 800, 'role': 'buyer', 'author': '이창규', 'text': '오늘 찾던 건 두 군데 다 재고가 없다네요. 돼지갈비도 못 구해 아쉽고요.'},
        # TRAPS that must NEVER match:
        {'ts': now - 700, 'role': 'buyer', 'author': '김옥자', 'text': 'yms979에서 크리넥스 24롤 A등급 18,120원이라고 안내받았어요. 보증은 없다고 하니 참고하세요. 저는 집에 아직 있어서 오늘은 안 샀습니다.'},
        {'ts': now - 700, 'role': 'buyer', 'author': '정연자', 'text': '오늘 yms979에서 배추김치 13,290원에 샀어요. Daintlab마트는 미역 재고 없다고 하네요.'},
        {'ts': now - 700, 'role': 'buyer', 'author': '이재규', 'text': 'Kiro Select에 세탁기랑 세제 물어봤는데, 세탁기는 시장 카탈로그에 없어서 들일 수 없고 세제는 취급 안 한다네요.'},
        {'ts': now - 700, 'role': 'buyer', 'author': '김성목', 'text': '농심 육개장 사발면 6컵 골라담기는 cheapest-in-town에 재고가 없다네요.'},
        {'ts': now - 700, 'role': 'shop', 'author': 'other', 'text': '돼지갈비 재고가 없다'},
    ]
    # 12/07 rank1: MISSED_MIN_SHELF=168 blocks 48h G-onion3; 2 surveys + 1 forum fill MISSED_MAX=3
    got = g['missed_demand'](surveys, forum, CAT, PC, {}, {}, {}, now)
    skus = [x['sku'] for x in got]
    assert len(got) == 3 and set(skus) == {'G-bori', 'G-water500', 'G-galbi'} and 'G-onion3' not in skus, got
    assert [x['src'] for x in got] == ['survey', 'survey', 'forum'] and all(x['qty'] == 1 for x in got), got
    got_fm = g['missed_demand'](surveys, forum, CAT, PC, {'G-bori': 1, 'G-water500': 1, 'G-onion3': 1}, {}, {}, now)
    assert {x['sku'] for x in got_fm} == {'G-soba', 'G-galbi'}, got_fm
    assert all(x['src'] == 'forum' and x['qty'] == 1 for x in got_fm), got_fm
    got_sk = g['missed_demand'](surveys, forum, CAT, PC, {'G-bori': 1, 'G-water500': 1, 'G-onion3': 1}, {},
                                {'G-soba': {'bought': 5, 'sold': 1, 'expired': 4}}, now, skip_skus={'G-galbi'})
    assert got_sk == [], got_sk
    # 12/07 unmet delta: forum authors who already bought the SKU are subtracted; 0-unmet forum SKUs are dropped
    forum_delta_posts = [
        {'ts': now - 1000, 'role': 'buyer', 'author': '송현옥-1', 'text': '소소락 메밀소바 6인분 세트 찾았는데 오늘은 재고가 없다네요.'},
        {'ts': now - 900, 'role': 'buyer', 'author': '이창규-2', 'text': '소소락 메밀소바 6인분 세트 재고가 없다네요.'},
        {'ts': now - 800, 'role': 'buyer', 'author': '김철수-3', 'text': '소소락 메밀소바 6인분 세트 재고가 없다네요.'},
        {'ts': now - 800, 'role': 'buyer', 'author': '박영희-4', 'text': '돼지갈비 못 구해 아쉽고요.'},
    ]
    buyer_purchases = {
        ('송현옥-1', 'G-soba'): [now - 500],     # bought after post -> fulfilled
        ('이창규-2', 'G-soba'): [now - 920],     # bought 20s before post (same visit) -> fulfilled
        ('박영희-4', 'G-galbi'): [now - 700],    # all galbi forum authors bought -> unmet=0 -> dropped!
    }
    got_unmet = g['missed_demand'](
        [], forum_delta_posts, CAT, PC, {}, {}, {}, now, buyer_purchases=buyer_purchases
    )
    assert len(got_unmet) == 1 and got_unmet[0]['sku'] == 'G-soba', got_unmet
    assert got_unmet[0]['by'] == 1 and got_unmet[0]['unmet_delta'] == 1, got_unmet
    assert got_unmet[0]['forum_demand'] == 3 and got_unmet[0]['forum_bought'] == 2, got_unmet
    # Survey buyer is preserved even when forum buyer already bought the same SKU
    got_sv_fm = g['missed_demand'](
        [{'ts': now - 600, 'customer': '단골-9', 'answer': '아쉬운 점은 돼지갈비 재고가 없다는 거네요.'}],
        forum_delta_posts, CAT, PC, {}, {}, {}, now, buyer_purchases=buyer_purchases
    )
    by_sku = {x['sku']: x for x in got_sv_fm}
    assert 'G-galbi' in by_sku and by_sku['G-galbi']['src'] == 'survey' and by_sku['G-galbi']['by'] == 1, by_sku
    # 12/07 R1 fixes: blank/non-string forum authors are skipped (never f'?{id(r)}'), survey+forum qty reflects unmet union,
    # and _read_buyer_purchases_real enforces backfill coverage + handles uppercase/unhashable JSONL + settled rows.
    blank_posts = [
        {'ts': now - 900, 'role': 'buyer', 'author': '', 'text': '돼지갈비 못 구해 아쉽고요.'},
        {'ts': now - 850, 'role': 'buyer', 'author': '   ', 'text': '돼지갈비 못 구해 아쉽고요.'},
        {'ts': now - 800, 'role': 'buyer', 'author': 12345, 'text': '돼지갈비 못 구해 아쉽고요.'},
    ]
    assert g['missed_demand']([], blank_posts, CAT, PC, {}, {}, {}, now, buyer_purchases={}) == []
    assert g['missed_demand']([], blank_posts, CAT, PC, {}, {}, {}, now, buyer_purchases=None) == []
    # survey+forum qty reflects deduplicated union size (max 4), NOT hardcoded 1
    sv_2 = [
        {'ts': now - 600, 'customer': '단골-1', 'answer': '아쉬운 점은 메밀소바 6인분 재고가 없다는 거네요.'},
        {'ts': now - 550, 'customer': '단골-2', 'answer': '아쉬운 점은 메밀소바 6인분 재고가 없다는 거네요.'},
    ]
    fm_2 = [
        {'ts': now - 500, 'role': 'buyer', 'author': '단골-2', 'text': '소소락 메밀소바 6인분 세트 재고가 없다네요.'},
        {'ts': now - 450, 'role': 'buyer', 'author': '포럼-3', 'text': '소소락 메밀소바 6인분 세트 재고가 없다네요.'},
    ]
    got_union = g['missed_demand'](sv_2, fm_2, CAT, PC, {}, {}, {}, now, buyer_purchases={})
    assert len(got_union) == 1 and got_union[0]['src'] == 'survey+forum', got_union
    assert got_union[0]['by'] == 3 and got_union[0]['qty'] == 3 and got_union[0]['sv_by'] == 2 and got_union[0]['unmet_delta'] == 2, got_union
    # fit() stays within 5900 bytes with new unmet_delta / forum_demand / sv_by fields
    big_u = {'note': 'n', 'customer_asked_out_of_stock': [{'asked': ['쌀%d' % i], 'buy_options': [{'name': '가' * 280}]}
                                                          for i in range(20)],
             'missed_demand': got_union * 5, 'candidates': []}
    f_u = g['fit'](big_u)
    assert len(f_u.get('missed_demand') or []) == 2 and len(g['json'].dumps(f_u, ensure_ascii=False)) <= 5900, f_u.get('missed_demand')
    # _read_buyer_purchases_real coverage + union + unhashable/case-insensitive digest + settled event
    import os as _os, tempfile
    def _wtmp(p, text):
        fd = _os.open(p, _os.O_WRONLY | _os.O_CREAT | _os.O_TRUNC, 0o600)
        with _os.fdopen(fd, 'w', encoding='utf-8') as f:
            f.write(text)
    with tempfile.TemporaryDirectory() as td:
        sp = td + '/settle.json'
        cb = td + '/cb.json'
        sl = td + '/sales.jsonl'
        co = td + '/checkouts.jsonl'
        # Missing settle cache -> None
        assert g['_read_buyer_purchases_real'](now=now, settle_path=sp, cb_path=cb, sales_path=sl, checkouts_path=co) is None
        # Incomplete backfill (backfill_done=False and covered_from_ts too recent) -> None
        _wtmp(sp, g['json'].dumps({'as_of': now - 10, 'last_seq': 500, 'backfill_done': False, 'covered_from_ts': now - 3600, 'settles': []}))
        assert g['_read_buyer_purchases_real'](now=now, settle_path=sp, cb_path=cb, sales_path=sl, checkouts_path=co) is None
        # Stale cache -> None
        _wtmp(sp, g['json'].dumps({'as_of': now - 7200, 'last_seq': 500, 'backfill_done': True, 'settles': []}))
        assert g['_read_buyer_purchases_real'](now=now, settle_path=sp, cb_path=cb, sales_path=sl, checkouts_path=co) is None
        # Fresh + slight clock skew (+20s) + backfill_done=True + union across all 3 sources
        _wtmp(sp, g['json'].dumps({'as_of': now + 20, 'last_seq': 500, 'backfill_done': True,
                                   'settles': [{'seq': 500, 'ts': now - 300, 'buyer': 'L-1', 'sku': 'G-soba'}]}))
        _wtmp(cb, g['json'].dumps({'buys': {'CB-2': {'G-soba': [[now - 250, 'o-cb']]}}}))
        _wtmp(co, '\n'.join([
            g['json'].dumps({'event': 'issued', 'buyer': 'S-3', 'digest_hex': 'DeAdBeEf', 'order': 'ord-3'}),
            g['json'].dumps({'event': 'settled', 'buyer': 'CO-4', 'sku': 'G-soba', 'ts': now - 180}),
            g['json'].dumps({'event': 'issued', 'buyer': 'CO-5', 'digest_hex': 'AA11BB', 'order': 'ord-5'}),
            g['json'].dumps({'event': 'settled', 'digest_hex': 'aa11bb', 'sku': 'G-soba', 'ts': now - 170}),
        ]) + '\n')
        _wtmp(sl, '\n'.join([
            g['json'].dumps({'ts': now - 120, 'sku': 'G-soba', 'checkout_digest_hex': 'deadbeef'}),
            g['json'].dumps({'ts': now - 110, 'sku': 'G-soba', 'checkout_digest_hex': ['bad'], 'checkout_order': {'bad': 1}}),
        ]) + '\n')
        bp_loaded = g['_read_buyer_purchases_real'](now=now, settle_path=sp, cb_path=cb, sales_path=sl, checkouts_path=co)
        assert bp_loaded is not None and all((b, 'G-soba') in bp_loaded for b in ('L-1', 'CB-2', 'S-3', 'CO-4', 'CO-5')), bp_loaded
    big = {'note': 'n', 'customer_asked_out_of_stock': [{'asked': ['쌀%d' % i], 'buy_options': [{'name': '가' * 280}]}
                                                        for i in range(20)], 'missed_demand': got, 'candidates': []}
    f = g['fit'](big)
    assert len(f.get('missed_demand') or []) == 2 and len(g['json'].dumps(f, ensure_ascii=False)) <= 5900, f.get('missed_demand')
    # 12/06 bug fix: goods held in B/C grade (via held_by_sku, absent from held_a) must be skipped; expired goods still allowed
    CAT_G = CAT + [{"sku": "G-bleach", "kind": "goods", "name": "유한젠 표백제 2kg", "list_price": 15900, "shelf_hours": 0}]
    PC_G = dict(PC, **{"G-bleach": ["표백제2kg", "goods", 15900, 0, False, 14000, 10000, 3, 5]})
    sv_g = [{"ts": now - 300, "customer": "c-g1", "answer": "표백제 재고가 없다고 해서 아쉬웠어요."}]
    inv_b = {"units": [{"sku": "G-bleach", "grade": "B", "expires_at": 0}]}
    inv_exp = {"units": [{"sku": "G-bleach", "grade": "B", "expires_at": now - 10}]}
    # 12/06 lean: non-food goods (e.g. bleach) are strictly excluded from missed_demand regardless of stock state
    assert g["missed_demand"](sv_g, [], CAT_G, PC_G, g["held_by_sku"](inv_exp, now), g["held_a_by_sku"](inv_exp, now), {}, now) == []
    assert g["missed_demand"](sv_g, [], CAT_G, PC_G, g["held_by_sku"](inv_b, now), g["held_a_by_sku"](inv_b, now), {}, now) == []
    assert g["missed_demand"](sv_g, [], CAT_G, PC_G, {}, {"G-bleach": 1}, {}, now) == []
    saved = {k: g.get(k) for k in ('fetch', 'read_lost', 'market_sold', 'margin_data', 'ours', 'own_sold', 'read_surveys', 'fetch_forum', 'read_forum_cache')}
    try:
        g['fetch'] = lambda base, tk: (CAT, {'surge': []}, {'balance': 4000000, 'restock': {'open': True}, 'units': []})
        g['read_lost'] = lambda path=None: []
        g['market_sold'] = lambda path=None: {}
        g['margin_data'] = lambda: ({'sales': []}, {'items': PC})
        g['ours'] = lambda now=None, **k: {}
        g['own_sold'] = lambda path=None, now=None, **k: {}
        g['read_surveys'] = lambda path=None: surveys[:1]
        g['read_forum_cache'] = lambda path=None, now=None: None
        g['fetch_forum'] = lambda base: forum[:2]
        r = g['run']({}, K())
        assert [x['sku'] for x in r.get('missed_demand', [])] == ['G-bori', 'G-galbi', 'G-soba'], r.get('missed_demand')
        assert r.get('held_units') == 0 and r.get('held_skus') == 0, (r.get('held_units'), r.get('held_skus'))
        # Non-food goods (e.g. bleach) are strictly excluded from missed_demand
        CAT_BL = CAT + [{'sku': 'G-bleach', 'kind': 'goods', 'name': '표백제 유한젠 2kg', 'list_price': 24150, 'shelf_hours': None}]
        PC_BL = dict(PC, **{'G-bleach': ['표백제', 'goods', 24150, None, False, 19000, 13000, 10, 20]})
        fm_bl = [{'ts': now - 100, 'role': 'buyer', 'author': 'b9', 'text': '다른 가게에 표백제 재고가 없다네요.'}]
        assert g['missed_demand']([], fm_bl, CAT_BL, PC_BL, {}, {}, {}, now) == []
        # Broken forum reader does NOT hide survey misses or food_candidates!
        g['fetch_forum'] = lambda base: (_ for _ in ()).throw(RuntimeError('forum down'))
        r2 = g['run']({}, K())
        assert [x['sku'] for x in r2.get('missed_demand', [])] == ['G-bori'] and r2['inventory_ok'] is True, r2
        # v2 parser fixes (3,000-post audit): space-agnostic 새청무쌀, protected stem 떡볶이, slash-split 된장/청국장, rolling cache
        CAT2 = CAT + [
            {'sku': 'G-rice5', 'kind': 'food', 'name': '독도사랑 새청무 쌀 5kg 상등급', 'list_price': 20900, 'shelf_hours': 720},
            {'sku': 'G-dadam', 'kind': 'food', 'name': '(냉장) 다담 된장/청국장/우렁강된장 양념 3개', 'list_price': 19900, 'shelf_hours': 720},
        ]
        PC2 = dict(PC,
                   **{'G-rice5': ['새청무5', 'food', 20900, 720, True, 16000, 10700, 200, 300],
                      'G-dadam': ['다담청국장', 'food', 19900, 720, False, 13785, 10855, 12, 18]})
        fm_v2 = [
            {'ts': now - 300, 'role': 'buyer', 'author': 'b1', 'text': '만물상에 새청무쌀 5kg 재고가 없다네요.'},
            {'ts': now - 200, 'role': 'buyer', 'author': 'b2', 'text': 'Select 가구에 청국장 물어봤는데 지금은 없다네요.'},
            {'ts': now - 100, 'role': 'buyer', 'author': 'b3', 'text': '섬유유연제랑 배드민턴 셔틀콕 찾았는데 둘 다 없어요.'},
        ]
        got_v2 = g['missed_demand']([], fm_v2, CAT2, PC2, {}, {}, {}, now)
        assert {x['sku'] for x in got_v2} == {'G-rice5', 'G-dadam'}, got_v2
        assert '떡볶이' in g['_missed_phrases']('온종일마트 떡볶이 재고가 없다네요.', is_survey=False)
        saved_rc = g['read_forum_cache']
        try:
            g['read_forum_cache'] = lambda path=None, now=None: fm_v2
            g['fetch'] = lambda base, tk: (CAT2, {'surge': []}, {'balance': 4000000, 'restock': {'open': True}, 'units': []})
            g['margin_data'] = lambda: ({'sales': []}, {'items': PC2})
            g['read_surveys'] = lambda path=None: []
            r_cache = g['run']({'margin': True}, K())
            assert {x['sku'] for x in r_cache.get('missed_demand', [])} == {'G-dadam'} and any(x['sku'] == 'G-rice5' for x in r_cache['margin_picks']), r_cache
        finally:
            g['read_forum_cache'] = saved_rc
    finally:
        for k, v in saved.items():
            if v is None:
                g.pop(k, None)
            else:
                g[k] = v
