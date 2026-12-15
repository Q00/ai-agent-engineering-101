def test(run, kit):
    import json
    import os
    QF = 'logs/quotes.test.json'
    if os.path.exists(QF):
        os.remove(QF)
    now = 1_800_000_000
    inv = {'units': [{'unit': 'u1', 'sku': 'EGG', 'grade': 'B', 'cost': 6300}, {'unit': 'u2', 'sku': 'W', 'grade': 'A'}]}
    r = run({'sku': 'EGG', '_inventory': inv}, kit)
    assert r['ok'] and r['count'] == 1 and r['items'][0]['unit'] == 'u1', r
    assert run({'sku': 'X', '_inventory': inv}, kit)['count'] == 0
    # the whole shop in one answer the agent can read: the kit shows a tool result up to 6,000 characters, and
    # shop_snapshot's raw list (about 500 per unit, certificates included) showed only the first 10 of 60 units
    blob = {'cert': {'unit': 'u', 'sku': 's', 'shop': 'nocha12', 'kind': 'food', 'grade': None}, 'sig': 'x' * 88}
    units = []
    for i in range(20):                                      # 20 SKUs x 3 units, long names
        for j, g in enumerate('ABC'):
            units.append({'unit': 'u-%02d%d' % (i, j), 'sku': 'G%08x' % i, 'grade': g, 'cost': 2000 + 100 * i + j,
                          'name': '정식수입 아주 긴 이름의 먹을거리 %d번 500g 1팩 상온보관 단백질 식단관리' % i, 'kind': 'food',
                          'list_price': 5000, 'expires_at': now + 3600 * (5 + j), 'cert': blob})
    units.append({'unit': 'u-old', 'sku': 'G%08x' % 0, 'grade': 'C', 'cost': 1, 'name': 'x', 'expires_at': now - 60})
    big = {'balance': 4632038, 'restock': {'open': False, 'opens_at': now + 600}, 'units': units}
    r = run({'_inventory': big, '_now': now}, kit)
    assert r['ok'] and r['units'] == 60 and r['expired'] == 1 and r['balance'] == 4632038, r
    assert len(json.dumps(r, ensure_ascii=False)) < 5000, len(json.dumps(r, ensure_ascii=False))
    assert len(r['skus']) == 20 and all('count' not in s and sum(v[0] for v in s['grades'].values()) == 3 and set(s['grades']) == set('ABC') for s in r['skus']), r['skus'][:2]
    first = [s for s in r['skus'] if s['sku'] == 'G00000000'][0]
    assert first['grades']['C'] == [1, None, 2745, 7.0], first   # [n, price, floor, hours_left] (owner-1202-0910)        # 2745 x 0.99 = 2717.55 >= 2002+205+210+300 (11/30 profit), 2744 x 0.99 is not; the expired unit is not stock
    # owner-1202-0910: the live shop of 12/02 10:10 (card.json: 40 SKUs, 45 grades, 59 units) fits WITH every name
    # (11/27 01:26 all names or none); with {n, floor, hours_left, price} per grade it did not, and names were left out
    live = []
    for i in range(40):
        for j in range(2 if i < 5 else 1):
            live.append({'unit': 'u-l%02d%d' % (i, j), 'sku': 'G1%07x' % i, 'grade': 'CB'[j], 'cost': 5000 + 100 * i,
                         'name': '[브랜드] 국산 먹을거리 이름%02d 300g×5팩 상온보관' % i, 'kind': 'food', 'list_price': 9000,
                         'expires_at': now + 3600 * (30 + i), 'cert': blob})
    live += [dict(live[k], unit='u-x%02d' % k) for k in range(14)]          # 59 units
    lv = run({'_inventory': {'balance': 4032986, 'restock': {'open': False}, 'units': live}, '_now': now}, kit)
    assert len(lv['skus']) == 40 and 'more_skus' not in lv and all(s.get('name') for s in lv['skus']), lv.get('more_skus')
    assert lv['grade_cols'][2].startswith('floor(') and '말하지 않' in lv['grade_cols'][2], lv.get('grade_cols')   # r1 I2
    assert len(json.dumps(lv, ensure_ascii=False)) <= 4800, len(json.dumps(lv, ensure_ascii=False))
    # owner-1202 ③ (11:5x): the live answer also carries the clearance lines and their note (~470 characters); with
    # them the 39-SKU / 56-unit shop went past LIMIT and every name was left out. Same shape here, 8 units near
    # their date on clearance: still every name, nothing cut
    near = [dict(live[k], unit='u-n%02d' % k, grade='C', cost=1000, category='식품>계란/유제품>계란', list_price=12900,
                 expires_at=now + 3600 * (2 + k)) for k in range(8)]
    lc = run({'_inventory': {'balance': 4069526, 'restock': {'open': False}, 'units': live[:50] + near}, '_now': now}, kit)
    assert lc.get('clearance') and lc.get('note_clearance'), sorted(lc)
    assert 'more_skus' not in lc and all(s.get('name') for s in lc['skus']) and len(lc['skus']) == 40, lc.get('more_skus')
    assert len(json.dumps(lc, ensure_ascii=False)) <= 4800, len(json.dumps(lc, ensure_ascii=False))
    # 44 SKUs, 132 units. The last name and grade survive the former 4,800-char cliff.
    wide = [dict(live[0], unit=f'u-wide-{i}-{j}', sku=f'GW{i:07x}', grade='CB'[j % 2],
                 name=f'산지직송 특별구성 지역특산 간식모음 제{i:02d}호 300g×5팩 상온보관')
            for i in range(44) for j in range(3)]
    wide_out = run({'_inventory': {'units': wide}, '_now': now}, kit)
    assert wide_out['units'] == 132 and not wide_out.get('more_skus'), wide_out.get('more_skus')
    assert len(wide_out['skus']) == 44
    assert all(row.get('name') for row in wide_out['skus']), 'full basket lost its names'
    last = run({'sku': wide[-1]['sku'], '_inventory': {'units': wide}, '_now': now}, kit)
    assert wide_out['skus'][-1]['name'] == last['items'][0]['name']
    assert len(json.dumps({'ok': True, 'result': wide_out}, ensure_ascii=False)) < 6000
    # by item name, the way customers and the agent say it; details stay short
    one = run({'sku': '먹을거리 7번', '_inventory': big, '_now': now}, kit)
    assert one['count'] == 3 and {i['sku'] for i in one['items']} == {'G00000007'} and 'cert' not in one['items'][0], one
    assert one['items'][0]['floor'] == 3450 and one['items'][0]['hours_left'] == 5.0, one['items'][0]
    # 11/27 0b2461b6: the minute of the signed certificate, not the hour (1_800_000_000 is 01/15 17:00 KST; + 5 h)
    assert one['items'][0]['until'] == '01/15 22:00 KST', one['items'][0]
    odd = run({'sku': 'EGG', '_inventory': {'units': [dict(inv['units'][0], expires_at=1_800_000_000 + 7 * 3600 + 27 * 60 + 59)]}, '_now': now}, kit)
    assert odd['items'][0]['until'] == '01/16 00:27 KST' and odd['items'][0]['hours_left'] == 7.5, odd['items'][0]
    undated = {'units': [{'unit': 'u1', 'sku': 'EGG', 'grade': 'B', 'cost': 6300, 'expires_at': 0}]}
    assert 'until' not in run({'sku': 'EGG', '_inventory': undated, '_now': now}, kit)['items'][0]
    assert run({'sku': 'G00000000', '_inventory': big, '_now': now}, kit)['count'] == 3    # expired unit left out
    many = {'units': [{'unit': 'u%d' % i, 'sku': 'G%08x' % i, 'grade': 'A', 'cost': 1000} for i in range(300)]}
    r = run({'_inventory': many, '_now': now}, kit)                      # more SKUs than fit: cut, and said so
    assert len(json.dumps(r, ensure_ascii=False)) <= 5700 and r['units'] == 300 and r['more_skus'] == 300 - len(r['skus']) > 0, r['more_skus']
    assert all(s.get('name') for s in r['skus']), 'overflow must keep named rows'
    # review af47eb54 C1: one-letter staples by name; a miss says how to look again
    shelf = {'units': [{'unit': 'r1', 'sku': 'G0000aaaa', 'grade': 'B', 'cost': 59000, 'name': '[안동농협] 백진주쌀 10kg'},
                       {'unit': 'n1', 'sku': 'G0000bbbb', 'grade': 'A', 'cost': 2000, 'name': '오뚜기 옛날 소면 900g'},
                       {'unit': 's1', 'sku': 'G0000cccc', 'grade': 'A', 'cost': 2000, 'name': '무농약 콩나물 500g', 'expires_at': 0}]}
    assert [i['unit'] for i in run({'sku': '쌀', '_inventory': shelf, '_now': now}, kit)['items']] == ['r1']
    assert [i['unit'] for i in run({'sku': '면', '_inventory': shelf, '_now': now}, kit)['items']] == ['n1']
    miss = run({'sku': '무', '_inventory': shelf, '_now': now}, kit)                  # 무농약 is not 무
    assert miss['count'] == 0 and 'args {}' in miss['note'], miss
    assert run({'_inventory': shelf, '_now': now}, kit)['units'] == 3              # expires_at 0: no date, not expired
    # q8 11/26: the customer's '2L×6병' is the shelf's '2Lx6병(1팩)'; a near name is offered, never counted as a match
    water = {'units': [{'unit': 'w%d' % i, 'sku': 'G00b8acf0', 'grade': 'B', 'cost': 2500,
                        'name': '[본사공식] 몽베스트 무라벨 생수 2Lx6병(1팩)'} for i in range(3)]
             + [{'unit': 'm1', 'sku': 'GMILK', 'grade': 'B', 'cost': 9000, 'name': '소화가잘되는우유 오리지널 190ML 24팩'}]}
    for ask in ('몽베스트 무라벨 생수 2L×6병', '몽베스트 무라벨 생수 2L x 6병', '몽베스트 무라벨 생수 2L*6병', '생수 2L 6병'):
        assert run({'sku': ask, '_inventory': water, '_now': now}, kit)['count'] == 3, ask
    near = run({'sku': '몽베스트 생수 2L 12병', '_inventory': water, '_now': now}, kit)
    assert near['count'] == 0 and near['similar'][0]['sku'] == 'G00b8acf0' and near['similar'][0]['count'] == 3, near
    assert '품절' in near['note'] and 'similar' in near['note'], near
    # 11/27 aa298e19 15:04: the customer's '실크두부 300g' found nothing while 실큰두부 300g x 11 was in stock (check-1510 6-3)
    tofu = {'units': [{'unit': 't%d' % i, 'sku': 'G5c96ee78', 'grade': 'A', 'cost': 2500,
                       'name': '정식수입 사토노유키 실큰두부 300g 1팩 상온보관 멸균두부 연두부 순두부 단백질 식단관리'} for i in range(3)]
            + [{'unit': 'k1', 'sku': 'GSILKY', 'grade': 'A', 'cost': 9000, 'name': '실크 스카프 1매'}]}
    for ask in ('실크두부', '실크두부 300g', '실크 두부', '실큰두부', '실큰두부 300g'):
        got = run({'sku': ask, '_inventory': tofu, '_now': now}, kit)
        assert got['count'] == 3 and {i['sku'] for i in got['items']} == {'G5c96ee78'}, (ask, got)
    silk = {'units': [{'unit': 's1', 'sku': 'GSILK2', 'grade': 'A', 'cost': 2500, 'name': '모리나가 실크두부 300g'}]}
    assert run({'sku': '실큰두부', '_inventory': silk, '_now': now}, kit)['count'] == 1       # the other way round too
    assert run({'sku': '실크 스카프', '_inventory': tofu, '_now': now}, kit)['count'] == 1    # unrelated names as before
    assert run({'sku': '연두부', '_inventory': silk, '_now': now}, kit)['count'] == 0         # 연두부 is not 실크두부
    none = run({'sku': '샘표 쌀소면 400g x 3개', '_inventory': water, '_now': now}, kit)
    assert none['count'] == 0 and 'similar' not in none and 'args {}' in none['note'], none
    milk = run({'sku': '우유 190ml 24팩', '_inventory': water, '_now': now}, kit)     # 11/29: every word is in the name: matched
    assert milk['count'] == 1 and milk['items'][0]['name'] == '우유190ml×24팩' and 'similar' not in milk, milk   # (was similar only:
    assert near['similar'][0]['name'] == '생수2L×6병,1팩', near   # 87 such answers in 48 h were told '없어요' without a SKU look)
    assert run({'sku': '400g x 3', '_inventory': {'units': [{'unit': 'a', 'sku': 'S', 'grade': 'A', 'cost': 1,
                'name': '샘표 쌀소면 400g x 3개'}]}, '_now': now}, kit)['count'] == 1
    cola = {'units': [{'unit': 'c1', 'sku': 'PEP', 'grade': 'A', 'cost': 1, 'name': '펩시콜라 제로슈거 MAX 2'}]}
    assert run({'sku': 'max', '_inventory': cola, '_now': now}, kit)['count'] == 1           # review I4: x of a word stays
    assert run({'sku': '생수 2L 6병', '_inventory': {'units': [{'unit': 'f', 'sku': 'FW', 'grade': 'A', 'cost': 1,
               'name': '생수 2Lｘ6병'}]}, '_now': now}, kit)['count'] == 1                   # full-width x (review N1)
    # odd market answers never raise and never grow past what the agent can read
    odd = {'restock': {'open': True, 'x': 'y' * 9000}, 'units': [
        {'unit': 'u' * 5000, 'sku': 'G0000dddd', 'grade': 'A' * 300, 'cost': '12,000원', 'name': '이상한 값', 'list_price': 'z' * 9000},
        {'unit': 'u2', 'sku': 'G0000dddd', 'grade': None, 'cost': None, 'name': None, 'expires_at': True}]}
    for a in ({}, {'sku': 'G0000dddd'}):
        r = run(dict(a, _inventory=odd, _now=now), kit)
        assert r['ok'] and len(json.dumps(r, ensure_ascii=False)) < 5000, (a, len(json.dumps(r, ensure_ascii=False)))
    assert run({'sku': 'g', '_inventory': shelf, '_now': now}, kit)['count'] == 0     # one letter: Korean only (not "900g")
    huge = {'balance': 10 ** 400, 'restock': {'open': True, 'opens_at': float('inf')},
            'units': [{'unit': 'u', 'sku': 'G0000dddd', 'grade': 'A', 'cost': 10 ** 400, 'name': 'x'}]}
    r = run({'_inventory': huge, '_now': now}, kit)
    assert r['ok'] and r['units'] == 1 and r['restock'] == {'open': True}, r
    # one shown price per SKU and grade (operator 11/26 12:40): set once, kept in grade order, shown everywhere
    os.makedirs('logs', exist_ok=True)
    try:
        rice = {'units': [{'unit': 'k1', 'sku': 'R5', 'grade': 'C', 'cost': 9000, 'name': '쌀 5kg'},
                          {'unit': 'k2', 'sku': 'R5', 'grade': 'B', 'cost': 9500, 'name': '쌀 5kg'},
                          {'unit': 'k3', 'sku': 'R5', 'grade': 'B', 'cost': 12000, 'name': '쌀 5kg'}]}
        r0 = run({'sku': 'R5', '_inventory': rice, '_now': now}, kit)
        assert all(i['price'] is None for i in r0['items']) and 'quote_error' not in r0, r0
        r1 = run({'sku': 'R5', 'quote': {'C': 13760, 'B': 13000}, '_inventory': rice, '_now': now}, kit)
        assert 'quote_error' not in r1 and r1['quoted_sku'] == 'R5', r1           # review r1 I3
        pr = {i['grade']: i['price'] for i in r1['items']}
        assert pr == {'C': 13760, 'B': 13760}, pr                         # B never below C (식혜 C 9,000 > B 8,900)
        r2 = run({'sku': 'R5', 'quote': {'C': 17175}, '_inventory': rice, '_now': now}, kit)
        assert {i['grade']: i['price'] for i in r2['items']}['C'] == 13760, r2   # first price stays (9,004→13,760→17,175)
        assert r2['quote_kept'] == {'C': 13760} and 'requote' in r2['quote_kept_note'], r2   # r2 M-5: said, not silent
        r3 = run({'sku': 'R5', 'quote': {'B': 15000}, 'requote': True, '_inventory': rice, '_now': now}, kit)
        assert {i['grade']: i['price'] for i in r3['items']} == {'C': 13760, 'B': 15000}, r3
        whole = run({'_inventory': rice, '_now': now}, kit)
        g = whole['skus'][0]['grades']
        assert g['C'][1] == 13760 and g['B'][1] == 15000 and g['B'][2] == 10975, g  # cand2-1207-0310/D1: cheapest unit floor
        low = run({'sku': 'R5', 'quote': {'X': 1}, '_inventory': rice, '_now': now}, kit)
        assert low['ok'] and 'quote_error' in low, low                    # unknown grade: said, stock still shown
        fl = run({'sku': 'R5', 'quote': {'C': 100}, 'requote': True, '_inventory': rice, '_now': now + 1}, kit)
        assert {i['grade']: i['price'] for i in fl['items']}['C'] == 10420, fl     # never below the grade floor (11/30: with profit)
        # owner-0620 (12/1 04:56 단팥빵 G78043c87): stored A 7,464 (stale, under B) and B 7,573; a C quote of 8,175 was
        # cut to A's 7,464 and stored, so C sold at A's price. A lower grade asked at or over a higher grade's quote is
        # not stored and the answer says the price it must stay under; under it is stored as asked.
        with open(QF, encoding='utf-8') as f:
            qq = json.load(f)
        qq['BUN|A'] = {'price': 7464, 'ts': now - 36000, 'by': 'restock_shoutout'}
        qq['BUN|B'] = {'price': 7573, 'ts': now - 3600, 'by': 'private_checkout'}
        with open(QF, 'w', encoding='utf-8') as f:
            json.dump(qq, f)
        bun = {'units': [{'unit': 'b1', 'sku': 'BUN', 'grade': 'C', 'cost': 4275, 'name': '단팥빵90g×6개입'},
                         {'unit': 'b2', 'sku': 'BUN', 'grade': 'C', 'cost': 2852, 'name': '단팥빵90g×6개입'}]}
        hi = run({'sku': 'BUN', 'quote': {'C': 8175}, '_inventory': bun, '_now': now}, kit)
        assert hi['ok'] and all(i['price'] is None for i in hi['items']), hi           # not stored, not shown
        assert 'quoted_sku' not in hi and 'quote_kept' not in hi and '7,464' in hi['quote_error'], hi
        with open(QF, encoding='utf-8') as f:
            assert 'BUN|C' not in json.load(f)
        eq = run({'sku': 'BUN', 'quote': {'C': 7464}, '_inventory': bun, '_now': now}, kit)
        assert all(i['price'] is None for i in eq['items']) and '7,464' in eq['quote_error'], eq   # equal: not stored either
        ok = run({'sku': 'BUN', 'quote': {'C': 6400}, '_inventory': bun, '_now': now}, kit)
        assert 'quote_error' not in ok and ok['quoted_sku'] == 'BUN', ok
        assert {i['price'] for i in ok['items']} == {6400}, ok
        assert '3,604~7,463' in hi['quote_error'], hi                         # r1 M1: the range to ask again (owner-0910 D1:
                                                                              # from the cheapest C unit's floor)
        rq = run({'sku': 'BUN', 'quote': {'C': 9000}, 'requote': True, '_inventory': bun, '_now': now}, kit)
        assert '기존 C 6,400 유지' in rq['quote_error'] and {i['price'] for i in rq['items']} == {6400}, rq   # r1 M3
        # review r1 I1: a floor at or over the cap cannot go under it; the old path stores the floor, nothing refused
        dear = {'units': [{'unit': 'd1', 'sku': 'BUN2', 'grade': 'C', 'cost': 7000, 'name': '단팥빵90g×6개입'}]}
        with open(QF, encoding='utf-8') as f:
            qq = json.load(f)
        qq['BUN2|A'] = {'price': 7464, 'ts': now - 36000, 'by': 'restock_shoutout'}
        with open(QF, 'w', encoding='utf-8') as f:
            json.dump(qq, f)
        fd = run({'sku': 'BUN2', 'quote': {'C': 8000}, '_inventory': dear, '_now': now}, kit)
        assert 'quote_error' not in fd and fd['items'][0]['price'] == 8197, fd
        two = {'units': rice['units'] + [{'unit': 'k9', 'sku': 'R10', 'grade': 'B', 'cost': 9000, 'name': '쌀 10kg'}]}
        amb = run({'sku': '쌀', 'quote': {'B': 20000}, '_inventory': two, '_now': now + 2}, kit)
        assert 'R10' in amb['quote_error'] and 'quoted_sku' not in amb, amb         # review r1 M9: no silent pick
        # 떨이 11/26 19:05: r = hours left / min(shelf life, 48 h); r <= 0.5 on clearance, r <= 0.25 may go under cost
        egg = {'kind': 'food', 'category': '식품>계란/유제품>계란', 'list_price': 12900, 'name': '계란 20구', 'sku': 'EG'}
        cl = {'units': [dict(egg, unit='e1', grade='C', cost=5000, expires_at=now + 6 * 3600),
                        dict(egg, unit='e2', grade='C', cost=5000, expires_at=now + 2 * 3600),
                        dict(egg, unit='e3', grade='A', cost=7000, expires_at=now + 47 * 3600),
                        dict(egg, unit='w1', sku='G00b8acf0', name='몽베스트 생수 2Lx6병', grade='C', cost=2500,
                             category='식품>음료>주스/코코아/생수', expires_at=now + 3600)]}
        one = run({'sku': 'EG', '_inventory': cl, '_now': now}, kit)
        by = {i['unit']: i.get('clearance') for i in one['items']}
        assert by['e2'] == {'price': 4190, 'floor': 1261} and by['e1'] == {'price': 4840, 'floor': 2945}, by
        assert by['e3'] is None and '기한 임박 할인' in one['note_clearance'], one   # 47 h of 48: not on clearance
        whole = run({'_inventory': cl, '_now': now}, kit)
        assert whole['clearance'] == ['EG C 4190/1261 2.0h'], whole   # soonest unit per grade; no water
        assert list(whole)[:6] == ['ok', 'balance', 'restock', 'units', 'expired', 'clearance'], list(whole)
        assert 'clearance' not in run({'_inventory': rice, '_now': now}, kit)
        with open(QF) as f:
            assert '"EG|' not in f.read()                                  # never stored as the shown price
    finally:
        if os.path.exists(QF):
            os.remove(QF)
    # 11/26 23:40 14d1f0cb: '…유정란 20구' cut at 24 lost '20구'; a cut name keeps its size and pack count
    eggs = {'units': [{'unit': 'e1', 'sku': 'G0000eeee', 'grade': 'A', 'cost': 7000, 'name': '한계란 난각번호 1번 계란 무항생제 유정란 20구'},
                      {'unit': 't1', 'sku': 'G0000tttt', 'grade': 'C', 'cost': 2000, 'name': '[농협] 안동생명콩 국산콩 연두부 300g×5팩'}]}
    e = run({'sku': 'G0000eeee', '_inventory': eggs, '_now': now}, kit)
    assert e['count'] == 1 and e['items'][0]['name'] == '계란20구', e['items']
    t = run({'sku': '연두부', '_inventory': eggs, '_now': now}, kit)
    assert t['count'] == 1 and t['items'][0]['name'] == '연두부300g×5팩', t['items']
    names = run.__globals__['display_names']                # 대표님 11/27 01:26: one rule, never cut by characters
    tofu = {'S': '정식수입 사토노유키 실큰두부 300g 1팩 상온보관 멸균두부 연두부 순두부 단백질 식단관리', 'Y': '[농협] 안동생명콩 국산콩 연두부 300g×5팩'}
    assert names(tofu) == {'S': '실큰두부300g×1팩', 'Y': '연두부300g×5팩'}, names(tofu)
    whole = run({'_inventory': eggs, '_now': now}, kit)
    assert any('20구' in s['name'] for s in whole['skus']), whole['skus']
    bad = run({'_inventory': 'not a dict'}, kit)
    assert bad['ok'] is False and '재고 0이 아님' in bad['error'], bad
    # 11/27 05fcd1d5: the forum post named u-b ('고등어 C6,845(~22:51)'), two C units were listed and the checkout went
    # out on u-a; the posted unit is marked with the KST minute of the newest post that named it (1_800_000_000 = 17:00)
    fish = {'units': [{'unit': 'u-a', 'sku': 'MK', 'grade': 'C', 'cost': 3000, 'name': '고등어 2미 800g', 'expires_at': now + 9000},
                      {'unit': 'u-b', 'sku': 'MK', 'grade': 'C', 'cost': 3000, 'name': '고등어 2미 800g', 'expires_at': now + 37800}]}
    forum = {'posts': [{'ts': now - 4000, 'post': 1, 'lines': [{'sku': 'MK', 'grade': 'C', 'price': 6900, 'unit': 'u-b', 'until': now + 37800}]},
                       {'ts': now - 300, 'post': 2, 'lines': [{'sku': 'MK', 'grade': 'C', 'price': 6845, 'unit': 'u-b', 'until': now + 37800},
                                                              {'sku': 'EGG', 'grade': 'B', 'price': 10000, 'unit': None, 'until': None}]}]}
    f = run({'sku': 'MK', '_inventory': fish, '_now': now, '_forum': forum}, kit)
    by = {i['unit']: i for i in f['items']}
    assert by['u-b']['forum'] == '포럼 공지 단위(16:55 게시)' and 'forum' not in by['u-a'], f['items']
    assert '표시된 공지 단위로 결제서' in f['note_forum'], f
    assert [i['unit'] for i in f['items']] == [i['unit'] for i in run({'sku': 'MK', '_inventory': fish, '_now': now}, kit)['items']]
    for stale in ({'posts': [dict(forum['posts'][0], ts=now - 3 * 3600)]}, {'posts': 'x'}, 'x', None,
                  {'posts': [{'ts': True, 'lines': [{'unit': 'u-b'}]}, {'ts': now + 60, 'lines': [{'unit': 'u-b'}]}]}):
        g = run({'sku': 'MK', '_inventory': fish, '_now': now, '_forum': stale}, kit)   # old, odd or none: no mark
        assert g['ok'] and not any('forum' in i for i in g['items']) and 'note_forum' not in g, (stale, g)
    # review r1 I1: an older post named the short unit (before it dropped under 3 h); only the newest post's unit
    moved = {'posts': [{'ts': now - 5400, 'lines': [{'sku': 'MK', 'grade': 'C', 'price': 4460, 'unit': 'u-a', 'until': now + 9000}]},
                       {'ts': now - 1800, 'lines': [{'sku': 'MK', 'grade': 'C', 'price': 4300, 'unit': 'u-a', 'until': now + 9000}]}]
             + forum['posts'][1:]}
    m = {i['unit']: i.get('forum') for i in run({'sku': 'MK', '_inventory': fish, '_now': now, '_forum': moved}, kit)['items']}
    assert m == {'u-a': None, 'u-b': '포럼 공지 단위(16:55 게시)'}, m
    graded = {'posts': forum['posts'] + [{'ts': now - 60, 'lines': [{'sku': 'MK', 'grade': 'C', 'price': 7000, 'unit': None, 'until': None}]}]}
    g = run({'sku': 'MK', '_inventory': fish, '_now': now, '_forum': graded}, kit)   # newest line names no unit
    assert not any('forum' in i for i in g['items']) and 'note_forum' not in g, g
    w = run({'_inventory': fish, '_now': now, '_forum': forum}, kit)                    # whole shop: unchanged
    assert 'note_forum' not in w and 'forum' not in json.dumps(w, ensure_ascii=False), w
    # cash-out (11/27): a quote stored by 'cashout' shows its price and its own floor, under cost; other quotes do not
    cm = {'units': [{'unit': 'c1', 'sku': 'G0000cash', 'grade': 'C', 'cost': 12235, 'name': '우유 190ml 24팩', 'kind': 'food',
                     'expires_at': now + 29 * 3600},
                    {'unit': 'c2', 'sku': 'G0000cash', 'grade': 'B', 'cost': 12235, 'name': '우유 190ml 24팩', 'kind': 'food',
                     'expires_at': now + 60 * 3600}]}
    with open(QF, 'w') as f:
        json.dump({'G0000cash|C': {'price': 11790, 'ts': now - 60, 'by': 'cashout', 'floor': 11790},
                   'G0000cash|B': {'price': 11790, 'ts': now - 60, 'by': 'forum_menu', 'floor': 100}}, f)
    one = run({'sku': 'G0000cash', '_inventory': cm, '_now': now}, kit)
    byg = {i['grade']: i for i in one['items']}
    assert byg['C']['price'] == 11790 and byg['C']['floor'] == 11790, byg     # goal (3) floor would be 14,015
    assert byg['B']['price'] == 14015 and byg['B']['floor'] == 14015, byg     # floor key without by cashout: ignored
    # rebase onto 77364a49: the forum unit mark (A-2) and the cash-out floor sit on the same item, neither drops the other
    cf = run({'sku': 'G0000cash', '_inventory': cm, '_now': now, '_forum': {'posts': [{'ts': now - 300, 'lines': [
        {'sku': 'G0000cash', 'grade': 'C', 'price': 11790, 'unit': 'c1', 'until': now + 29 * 3600}]}]}}, kit)
    byc = {i['unit']: i for i in cf['items']}
    assert byc['c1']['forum'] == '포럼 공지 단위(16:55 게시)' and byc['c1']['floor'] == 11790 == byc['c1']['price'], byc
    assert 'forum' not in byc['c2'] and byc['c2']['floor'] == 14015 and '표시된 공지 단위로 결제서' in cf['note_forum'], cf
    whole = run({'_inventory': cm, '_now': now}, kit)
    g = [s for s in whole['skus'] if s['sku'] == 'G0000cash'][0]['grades']
    assert g['C'][2] == 11790 and g['C'][1] == 11790 and g['B'][2] == 14015, g
    cl = dict(cm, units=cm['units'] + [dict(cm['units'][0], unit='c3', expires_at=now + 200 * 3600)])   # review I1
    two = {i['unit']: i for i in run({'sku': 'G0000cash', '_inventory': cl, '_now': now}, kit)['items'] if 'unit' in i}
    assert two['c1']['floor'] == 11790 and two['c3']['floor'] == 14015 and two['c3']['price'] == 14015, two
    old = run({'sku': 'G0000cash', '_inventory': cm, '_now': now + 25 * 3600}, kit)   # a day old: usual floor, no quote
    assert {i['grade']: i['floor'] for i in old['items']}.get('C') == 14015, old['items']
    os.remove(QF)
    # 11/29 e8dc1f1b: the customer asked for 상온보관 멸균두부; the shown name had dropped it and the checkout was taken back
    sato = '정식수입 사토노유키 실큰두부 300g 1팩 상온보관 멸균두부 연두부 순두부 단백질 식단관리'
    tf = {'units': [{'unit': 'k%d' % i, 'sku': 'G5c96ee78', 'grade': 'C', 'cost': 1476, 'name': sato, 'kind': 'food',
                     'expires_at': now + (8 + i) * 3600} for i in range(3)]
          + [{'unit': 'y1', 'sku': 'Gd0204ca5', 'grade': 'B', 'cost': 5319, 'name': '[농협] 안동생명콩 국산콩 연두부 300g×5팩'}]}
    k = run({'sku': '두부', '_inventory': tf, '_now': now}, kit)
    assert {i['name'] for i in k['items']} == {'실큰두부300g×1팩', '연두부300g×5팩'}, k['items']   # shown names unchanged
    assert k['full_names'] == {'G5c96ee78': sato, 'Gd0204ca5': '[농협] 안동생명콩 국산콩 연두부 300g×5팩'}, k['full_names']
    assert '상온보관 멸균두부' in k['full_names']['G5c96ee78'] and '확인되지 않았다' in k['note_full_name'], k
    assert '먼저 내지 말고' in k['note_condition'] and '바로 냅니다' in k['note_condition'], k
    assert '권하지 않고' in k['note_condition'] and 'items의 name만' in k['note_full_name'], k     # review r1 I2, M3
    assert len(json.dumps(k, ensure_ascii=False)) <= 4800
    assert 'full_names' not in run({'sku': '없는것', '_inventory': tf, '_now': now}, kit)   # nothing listed: no notes
    nameless = run({'sku': 'EGG', '_inventory': inv, '_now': now}, kit)    # no catalog name: size note only (r1 M1)
    assert 'full_names' not in nameless and 'note_full_name' not in nameless and 'note_condition' in nameless, nameless
    w = run({'_inventory': tf, '_now': now}, kit)                                           # whole shop: unchanged
    assert 'full_names' not in w and 'note_condition' not in w, w
    lots = {'units': [{'unit': 'L%02d' % i, 'sku': 'G%08x' % i, 'grade': 'A', 'cost': 1000, 'expires_at': now + 9000,
                       'name': '아주 긴 이름의 국수 %d번 ' % i + '가' * 120} for i in range(25)]}
    cut = run({'sku': '국수', '_inventory': lots, '_now': now}, kit)       # 20 listed, names 120+: SKUs at 50 then fewer
    assert len(json.dumps(cut, ensure_ascii=False)) <= 4800 and len(cut['items']) == 20 and cut['more'] == 5, len(cut['items'])
    assert cut['full_names'] and '단정하지 않습니다' in cut['note_full_cut'], list(cut)
    listed = list(dict.fromkeys(i['sku'] for i in cut['items']))
    assert list(cut['full_names']) == listed[:len(cut['full_names'])], cut['full_names']     # the first-listed kept
    # review r1 I1 / r2 I1 / r3: no unit is ever cut for the new fields; the most SKUs at the longest name that fits
    for skus, per, kept, ln in ((1, 20, 1, 200), (4, 5, 4, 200), (10, 2, 4, 200), (20, 1, 4, 200)):
        full = {'units': [{'unit': 'f%02d%d' % (i, j), 'sku': 'G%08x' % (0x100 + i), 'grade': 'B', 'cost': 2000,
                           'expires_at': now + (10 + j) * 3600, 'name': sato.replace('300g', '%dg' % (300 + i)) + ' 대용량 가정용 묶음'}
                          for i in range(skus) for j in range(per)]}
        got = run({'sku': '두부', '_inventory': full, '_now': now}, kit)
        assert len(json.dumps(got, ensure_ascii=False)) <= 4800 and len(got['items']) == 20 and got['more'] == 0, (skus, len(got['items']))
        assert 'note_condition' in got and len(got['full_names']) == kept, (skus, len(got.get('full_names', {})))
        assert max(len(v) for v in got['full_names'].values()) <= ln and '상온보관 멸균두부' in list(got['full_names'].values())[0], got['full_names']
        assert ('note_full_cut' in got) == (kept < skus), (skus, list(got))       # 61-char names: cut only by leaving SKUs out
    lone = {'units': [{'unit': 'u-' + 'z' * 30 + str(j), 'sku': 'G5c96ee78', 'grade': 'B', 'cost': 2000,
                       'expires_at': now + (10 + j) * 3600, 'name': sato + ' 대용량 가정용 묶음'} for j in range(20)]}
    for idl in range(20, 40, 2):                                        # review r3 I1: one SKU near the limit keeps a name
        lone_n = {'units': [dict(u, unit=u['unit'][:idl]) for u in lone['units']]}
        got = run({'sku': 'G5c96ee78', '_inventory': lone_n, '_now': now}, kit)
        assert len(json.dumps(got, ensure_ascii=False)) <= 4800 and len(got['items']) + got['more'] == 20, idl
        g = run.__globals__
        if 'full_names' in got:
            assert '멸균두부' in got['full_names']['G5c96ee78'], (idl, got['full_names'])
        else:                                                           # left out only when even 50 chars do not fit
            least = dict(got, full_names={'G5c96ee78': g['cut_words'](sato + ' 대용량 가정용 묶음', 50)},
                         note_full_name=g['FULL_NOTE'], note_full_cut=g['FULL_CUT_NOTE'])
            assert len(json.dumps(least, ensure_ascii=False)) > 4800, idl
    longname = {'units': [{'unit': 'q1', 'sku': 'GQ', 'grade': 'B', 'cost': 2000, 'name': ('긴이름 ' * 60) + '상온보관 멸균두부'}]}
    q = run({'sku': 'GQ', '_inventory': longname, '_now': now}, kit)    # review r3 I2: a name cut at 200 says so
    assert len(q['full_names']['GQ']) <= 200 and '단정하지 않습니다' in q['note_full_cut'], q
    cw = run.__globals__['cut_words']                                   # never half a word, a whole one kept (r3 M1)
    assert cw(sato, 28) == '정식수입 사토노유키 실큰두부 300g 1팩 상온보관' and cw(sato, 27) == '정식수입 사토노유키 실큰두부 300g 1팩'
    assert cw('aaa bbb ccc', 7) == 'aaa bbb' and cw('짧은 이름', 30) == '짧은 이름' and cw('가' * 40, 30) == '가' * 30
    assert 'note_full_cut' not in k, k                                  # nothing cut: no cut note
    # 11/29 retention: a shown name or the customer's words must find the stock we hold (19:30 m86a423 asked
    # '둥굴레차 60g', the agent looked up its own shown name '둥굴레차60g', got 0 and said '지금은 이 물건이 없어요' with 3 held)
    dg = {'units': [{'unit': 'd%d' % i, 'sku': 'G0746760c', 'grade': 'C', 'cost': 1161, 'name': '동서 둥굴레차 50T 60g',
                     'expires_at': now + (100 + i) * 3600} for i in range(3)]
          + [{'unit': 'e%d' % i, 'sku': 'Gab7c8b3d', 'grade': 'B', 'cost': 4000,
              'name': '한계란 난각번호 1번 계란 무항생제 유정란 20구', 'expires_at': now + 50 * 3600} for i in range(2)]}
    for ask, sku, n in (('둥굴레차60g', 'G0746760c', 3), ('둥굴레차 60g', 'G0746760c', 3), ('동서 둥굴레차 50T', 'G0746760c', 3),
                        ('둥굴레차 동서 50T 60g', 'G0746760c', 3), ('계란20구', 'Gab7c8b3d', 2), ('달걀 20구', 'Gab7c8b3d', 2),
                        ('달걀', 'Gab7c8b3d', 2), ('유정란 달걀 20구', 'Gab7c8b3d', 2)):
        got = run({'sku': ask, '_inventory': dg, '_now': now}, kit)
        assert got['count'] == n and {i['sku'] for i in got['items']} == {sku}, (ask, got.get('count'), got.get('note'))
    for ask in ('둥굴레차 100g', '녹차 60g', '달걀 30구', '무'):           # a word we do not hold still finds nothing
        assert run({'sku': ask, '_inventory': dg, '_now': now}, kit)['count'] == 0, ask
    assert run({'sku': '먹을거리 7번', '_inventory': big, '_now': now}, kit)['count'] == 3     # a name hit stays as it was
    words_hit = run({'sku': '둥굴레차 동서 50T 60g', '_inventory': dg, '_now': now}, kit)
    assert words_hit['match'] == 'words' and '사실대로' in words_hit['note_match'], words_hit      # words: the agent checks
    assert run({'sku': '둥굴레차60g', '_inventory': dg, '_now': now}, kit)['match'] == 'shown'        # the whole shown name
    # review r1 C1: a size word is the size, never part of another one; I1: never a shorter shown name or another product
    sz = {'units': [{'unit': 's%d' % i, 'sku': 'GS%d' % i, 'grade': 'B', 'cost': 3000, 'name': n, 'expires_at': now + 90 * 3600}
                    for i, n in enumerate(('고메 소바바 양념순살치킨 1.1kg', '돼지고기 앞다리 1.1kg', '순살고등어 1.2kg', '시금치 1.5kg',
                                           '신라면 120g 15개', '포기김치 3kg (5만원이상 구매시 1kg 증정)', '고춧가루 3kg(1kgx3개)',
                                           '양념 돼지갈비 500g', '족발 150g×4팩', '맥심 모카골드 제로슈거 100T'))]}
    for ask in ('치킨 1kg', '돼지고기 1kg', '고등어 2kg', '시금치 5kg', '라면 5개', '김치 1kg', '고춧가루 1kg', '돼지고기 150g'):
        got = run({'sku': ask, '_inventory': sz, '_now': now}, kit)
        assert got['count'] == 0, (ask, [i['name'] for i in got['items']])
    for ask, n in (('순살치킨 1.1kg', 'GS0'), ('고등어 1.2kg', 'GS2'), ('라면 15개', 'GS4'), ('김치 3kg', 'GS5'),
                   ('족발 150g', 'GS8')):
        got = run({'sku': ask, '_inventory': sz, '_now': now}, kit)
        assert {i['sku'] for i in got['items']} == {n}, (ask, got.get('count'))
    # auditfix-1205: 양념 돼지갈비 500g is shown as 돼지갈비500g, so plain '돼지고기 500g' never mis-matches marinated ribs
    pork = run({'sku': '돼지고기 500g', '_inventory': sz, '_now': now}, kit)
    assert pork['count'] == 0, pork
    ribs = run({'sku': '돼지갈비 500g', '_inventory': sz, '_now': now}, kit)
    assert ribs['count'] == 1 and ribs['items'][0]['sku'] == 'GS7', ribs
    hd = {'units': [{'unit': 'h1', 'sku': 'GHD', 'grade': 'B', 'cost': 3000, 'name': '국내산 한돈 찌개용 500g', 'expires_at': now + 90 * 3600}]}
    hd_hit = run({'sku': '돼지고기 500g', '_inventory': hd, '_now': now}, kit)
    assert hd_hit['count'] == 1 and hd_hit['match'] == 'shown' and '한돈 찌개용' in hd_hit['full_names']['GHD'], hd_hit
    sauce = run({'sku': '갈비 양념', '_inventory': sz, '_now': now}, kit)       # every word is in it: found, said to be words
    assert sauce['match'] == 'words' and '양념 돼지갈비' in sauce['full_names']['GS7'], sauce
    mx = run({'sku': '맥심 모카골드 100T', '_inventory': sz, '_now': now}, kit)    # another taste: found, but said to be words
    assert mx['count'] == 1 and mx['match'] == 'words' and '제로슈거' in mx['full_names']['GS9'], mx
    # review r1 M1: 달걀 = 계란 widens an old 계란 ask to a 달걀 SKU, on purpose (11/27 m069607); a 달걀-only name is found
    eggs = {'units': [{'unit': 'k1', 'sku': 'GK1', 'grade': 'B', 'cost': 3000, 'name': '계란 20구', 'expires_at': now + 90 * 3600},
                      {'unit': 'k2', 'sku': 'GK2', 'grade': 'B', 'cost': 3000, 'name': '달걀 대란 30구', 'expires_at': now + 90 * 3600}]}
    assert run({'sku': '계란', '_inventory': eggs, '_now': now}, kit)['count'] == 2
    assert {i['sku'] for i in run({'sku': '계란 30구', '_inventory': eggs, '_now': now}, kit)['items']} == {'GK2'}
    # 11/29 retention: a customer who leaves out C or short dates hears the unit that fits first (15:16 meebce2 '기한
    # 넉넉한 걸로' got a C egg with 6 h left while a 12/01 one was held)
    eg = {'units': [{'unit': 'g1', 'sku': 'GE', 'grade': 'C', 'cost': 3000, 'name': '계란 20구', 'expires_at': now + 6 * 3600},
                    {'unit': 'g2', 'sku': 'GE', 'grade': 'C', 'cost': 3000, 'name': '계란 20구', 'expires_at': now + 60 * 3600},
                    {'unit': 'g3', 'sku': 'GE', 'grade': 'B', 'cost': 3000, 'name': '계란 20구', 'expires_at': now + 30 * 3600},
                    {'unit': 'g4', 'sku': 'GE', 'grade': 'B', 'cost': 3000, 'name': '계란 20구', 'expires_at': now + 70 * 3600},
                    {'unit': 'g5', 'sku': 'GE', 'grade': 'A', 'cost': 3000, 'name': '계란 20구', 'expires_at': now + 8 * 3600}]}
    plain = run({'sku': 'GE', '_inventory': eg, '_now': now}, kit)
    order0 = [i['unit'] for i in plain['items']]
    assert plain['longest']['unit'] == 'g4' and plain['longest']['grade'] == 'B' and 'until' in plain['longest'], plain.get('longest')
    assert 'longest' in plain['note_longest'] and 'C' in plain['note_longest'], plain
    assert not any('fits' in i for i in plain['items']) and 'fit' not in plain, plain
    f = run({'sku': 'GE', 'not_grades': ['C'], 'min_hours': 24, '_inventory': eg, '_now': now}, kit)
    assert [i['unit'] for i in f['items']][:2] == ['g4', 'g3'], [i['unit'] for i in f['items']]   # fits first, longest first
    assert [i.get('fits', True) for i in f['items']] == [True, True, False, False, False], f['items']
    assert f['fit'] == {'not_grades': ['C'], 'min_hours': 24, 'n': 2} and '먼저 내지' in f['note_fit'], f
    assert 'longest' not in f, f                                       # the fit order already says it
    lg = run({'sku': 'GE', 'longest': True, '_inventory': eg, '_now': now}, kit)
    assert [i['unit'] for i in lg['items']] == ['g4', 'g2', 'g3', 'g5', 'g1'] and lg['fit']['n'] == 5, lg['items']
    none = run({'sku': 'GE', 'not_grades': 'C,B,A', '_inventory': eg, '_now': now}, kit)
    assert none['fit']['n'] == 0 and all(i.get('fits') is False for i in none['items']), none
    for bad in ({'not_grades': 5}, {'min_hours': 'x'}, {'min_hours': -3}, {'longest': 'yes'}, {'not_grades': ['D']}):
        r = run(dict({'sku': 'GE', '_inventory': eg, '_now': now}, **bad), kit)            # odd args: not used, and said (r1 M3)
        assert r['ok'] and [i['unit'] for i in r['items']] == order0 and 'fit' not in r, (bad, r)
        assert r['cond_ignored'] == sorted(bad) and 'note_cond_ignored' in r, (bad, r.get('cond_ignored'))
    wr = run({'sku': 'GE', 'not_grades': ['C등급'], 'min_hours': '24시간', '_inventory': eg, '_now': now}, kit)
    assert wr['fit'] == {'not_grades': ['C'], 'min_hours': 24, 'n': 2} and 'cond_ignored' not in wr, wr   # read as written
    nd = {'units': [{'unit': 'n1', 'sku': 'GN', 'grade': 'B', 'cost': 3000, 'name': '두부'},
                    {'unit': 'n2', 'sku': 'GN', 'grade': 'C', 'cost': 3000, 'name': '두부', 'expires_at': now + 5 * 3600},
                    {'unit': 'n3', 'sku': 'GN', 'grade': 'B', 'cost': 3000, 'name': '두부', 'expires_at': now + 20 * 3600}]}
    ndp = run({'sku': 'GN', '_inventory': nd, '_now': now}, kit)          # review r1 M2: undated is never 'longest'
    assert ndp['longest']['unit'] == 'n3', ndp.get('longest')
    ndf = run({'sku': 'GN', 'min_hours': 48, '_inventory': nd, '_now': now}, kit)
    assert ndf['fit']['n'] == 0 and all(i.get('fits') is False for i in ndf['items']), ndf['items']
    tie = {'units': [{'unit': 't%s' % g, 'sku': 'GT', 'grade': g, 'cost': 3000, 'name': '두부', 'expires_at': now + 40 * 3600}
                     for g in 'BA'] + [{'unit': 'tc', 'sku': 'GT', 'grade': 'C', 'cost': 3000, 'name': '두부', 'expires_at': now + 3600}]}
    assert run({'sku': 'GT', '_inventory': tie, '_now': now}, kit)['longest']['unit'] == 'tA'      # a tie: grade A (r1 M4)
    allgood = {'units': [dict(u, grade='B') for u in eg['units'] if u['unit'] in ('g3', 'g4')]}
    assert 'longest' not in run({'sku': 'GE', '_inventory': allgood, '_now': now}, kit)   # nothing to leave out: no pointer
    onlyc = {'units': [u for u in eg['units'] if u['grade'] == 'C']}
    assert 'longest' not in run({'sku': 'GE', '_inventory': onlyc, '_now': now}, kit)     # no good unit: no pointer
    many_c = {'units': [{'unit': 'mc%02d' % i, 'sku': 'GM', 'grade': 'A', 'cost': 2000, 'name': '두부', 'expires_at': now + 3 * 3600 + i * 600}
                        for i in range(30)] + [{'unit': 'mbest', 'sku': 'GM', 'grade': 'B', 'cost': 2000, 'name': '두부', 'expires_at': now + 90 * 3600}]}
    mc = run({'sku': 'GM', '_inventory': many_c, '_now': now}, kit)
    assert mc['longest']['unit'] == 'mbest' and 'mbest' not in [i['unit'] for i in mc['items']], mc.get('longest')   # past the 20 listed
    mf = run({'sku': 'GM', 'min_hours': 12, '_inventory': many_c, '_now': now}, kit)
    assert mf['items'][0]['unit'] == 'mbest' and mf['fit'] == {'min_hours': 12, 'n': 1} and mf['more'] == 11, mf['items'][0]
    for big_one, sk in ((lone, 'G5c96ee78'), (lots, '국수')):          # the new fields never cost a unit or a name (r1 I2)
        for extra in ({'not_grades': ['C'], 'min_hours': 1}, {'not_grades': ['A', 'B', 'C']}, {'min_hours': 'x'}):
            a = run(dict({'sku': sk, '_inventory': big_one, '_now': now}, **extra), kit)
            assert len(json.dumps(a, ensure_ascii=False)) <= 4800 and len(a['items']) == 20, (sk, len(a['items']))
            b0 = run({'sku': sk, '_inventory': big_one, '_now': now}, kit)
            assert set(a.get('full_names', {})) == set(b0.get('full_names', {})), (sk, extra)
    # auditfix-1205: held units in open checkouts (HOLD=300s) excluded from free count and marked held:True
    h_inv = {'units': [
        {'unit': 'u-held', 'sku': 'R1', 'grade': 'B', 'cost': 10000, 'name': '독도사랑 쌀 5kg', 'expires_at': now + 86400 * 5},
        {'unit': 'u-free', 'sku': 'R1', 'grade': 'C', 'cost': 8000, 'name': '독도사랑 쌀 5kg', 'expires_at': now + 86400 * 2},
        {'unit': 'u-done', 'sku': 'R2', 'grade': 'A', 'cost': 5000, 'name': '둥굴레차 60g', 'expires_at': now + 86400 * 3},
    ]}
    cos = [
        {'event': 'issued', 'ts': now - 30, 'unit': 'u-held', 'digest_hex': 'd1', 'holder': 'task-A'},
        {'event': 'issued', 'ts': now - 40, 'unit': 'u-done', 'digest_hex': 'd2', 'holder': 'task-B'},
        {'event': 'settled', 'ts': now - 10, 'unit': 'u-done', 'digest_hex': 'd2'},
    ]
    r_sum = run({'_inventory': h_inv, '_now': now, '_checkouts': cos}, kit)
    assert r_sum['units'] == 2 and r_sum['held_units'] == 1, r_sum
    r1_sum = [x for x in r_sum['skus'] if x['sku'] == 'R1'][0]
    assert 'B' not in r1_sum['grades'] and r1_sum['grades']['C'][0] == 1, r1_sum
    assert r_sum['held'][0]['sku'] == 'R1' and r_sum['held'][0]['grade'] == 'B', r_sum['held']
    r_sku = run({'sku': 'R1', '_inventory': h_inv, '_now': now, '_checkouts': cos}, kit)
    assert r_sku['count'] == 1 and r_sku['held_count'] == 1, r_sku
    assert r_sku['items'][0]['unit'] == 'u-free' and not r_sku['items'][0].get('held'), r_sku['items']
    assert r_sku['items'][1]['unit'] == 'u-held' and r_sku['items'][1].get('held') is True, r_sku['items']
    assert 'longest' not in r_sku, r_sku
    r_own = run({'sku': 'R1', 'holder': 'task-A', '_inventory': h_inv, '_now': now, '_checkouts': cos}, kit)
    assert r_own['count'] == 2 and 'held_count' not in r_own, r_own
    # cand1-1207: delivery_waived / unattachable delivery_bound / no_timely_handoff release _open_holds;
    # receipt_unconfirmed keeps active hold; waived replacement does not release delivered original hold.
    cos_w = [
        {'event': 'issued', 'ts': now - 30, 'unit': 'u-held', 'digest_hex': 'dw1', 'holder': 'task-A'},
        {'event': 'delivery_bound', 'ts': now - 30, 'digest_hex': 'dw1', 'can_attach_at_issue_return': True},
        {'event': 'delivery_waived', 'ts': now - 25, 'digest_hex': 'dw1'},
    ]
    r_w = run({'sku': 'R1', '_inventory': h_inv, '_now': now, '_checkouts': cos_w}, kit)
    assert r_w['count'] == 2 and 'held_count' not in r_w, r_w
    cos_ua = [
        {'event': 'issued', 'ts': now - 30, 'unit': 'u-held', 'digest_hex': 'dua1', 'holder': 'task-A'},
        {'event': 'delivery_bound', 'ts': now - 30, 'digest_hex': 'dua1', 'can_attach_at_issue_return': False},
    ]
    r_ua = run({'sku': 'R1', '_inventory': h_inv, '_now': now, '_checkouts': cos_ua}, kit)
    assert r_ua['count'] == 2 and 'held_count' not in r_ua, r_ua
    cos_nth = [
        {'event': 'issued', 'ts': now - 30, 'unit': 'u-held', 'digest_hex': 'dnth', 'holder': 'task-A'},
        {'event': 'delivery_overdue', 'ts': now - 10, 'digest_hex': 'dnth', 'delivery_status': 'no_timely_handoff'},
    ]
    r_nth = run({'sku': 'R1', '_inventory': h_inv, '_now': now, '_checkouts': cos_nth}, kit)
    assert r_nth['count'] == 2 and 'held_count' not in r_nth, r_nth
    cos_rcpt = [
        {'event': 'issued', 'ts': now - 30, 'unit': 'u-held', 'digest_hex': 'drcpt', 'holder': 'task-A'},
        {'event': 'delivery_overdue', 'ts': now - 10, 'digest_hex': 'drcpt', 'delivery_status': 'receipt_unconfirmed'},
    ]
    r_rcpt = run({'sku': 'R1', '_inventory': h_inv, '_now': now, '_checkouts': cos_rcpt}, kit)
    assert r_rcpt['count'] == 1 and r_rcpt.get('held_count') == 1, r_rcpt
    cos_rep = [
        {'event': 'issued', 'ts': now - 40, 'unit': 'u-held', 'digest_hex': 'dorig', 'holder': 'task-A'},
        {'event': 'issued', 'ts': now - 20, 'unit': 'u-free', 'digest_hex': 'dnew', 'holder': 'task-A'},
        {'event': 'replaced', 'ts': now - 20, 'unit': 'u-held', 'digest_hex': 'dorig', 'replaced_by_digest': 'dnew'},
        {'event': 'delivery_waived', 'ts': now - 15, 'digest_hex': 'dnew'},
    ]
    r_rep = run({'sku': 'R1', '_inventory': h_inv, '_now': now, '_checkouts': cos_rep}, kit)
    assert r_rep['count'] == 1 and r_rep.get('held_count') == 1, r_rep
    assert {i['unit']: bool(i.get('held')) for i in r_rep['items']} == {'u-free': False, 'u-held': True}, r_rep['items']
    # I1 resend double-sell guard in _open_holds
    cos_rs1 = [
        {'event': 'issued', 'ts': now - 40, 'unit': 'u-held', 'digest_hex': 'drs1', 'holder': 'task-A'},
        {'event': 'delivery_bound', 'ts': now - 39, 'task': 'task-A', 'message_id': 'm1', 'digest_hex': 'drs1', 'can_attach_at_issue_return': True},
        {'event': 'delivery_bound', 'ts': now - 20, 'task': 'task-A', 'message_id': 'm2', 'digest_hex': 'drs1', 'can_attach_at_issue_return': True},
        {'event': 'delivery_waived', 'ts': now - 19, 'task': 'task-A', 'message_id': 'm2', 'digest_hex': 'drs1'},
    ]
    r_rs1 = run({'sku': 'R1', '_inventory': h_inv, '_now': now, '_checkouts': cos_rs1}, kit)
    assert r_rs1['count'] == 1 and r_rs1.get('held_count') == 1, r_rs1
    cos_rs2 = [
        {'event': 'issued', 'ts': now - 40, 'unit': 'u-held', 'digest_hex': 'drs2', 'holder': 'task-A'},
        {'event': 'delivery_bound', 'ts': now - 39, 'task': 'task-A', 'message_id': 'm1', 'digest_hex': 'drs2', 'can_attach_at_issue_return': True},
        {'event': 'delivery_bound', 'ts': now - 20, 'task': 'task-A', 'message_id': 'm2', 'digest_hex': 'drs2', 'can_attach_at_issue_return': False},
    ]
    r_rs2 = run({'sku': 'R1', '_inventory': h_inv, '_now': now, '_checkouts': cos_rs2}, kit)
    assert r_rs2['count'] == 1 and r_rs2.get('held_count') == 1, r_rs2
    cos_rs3 = [
        {'event': 'issued', 'ts': now - 40, 'unit': 'u-held', 'digest_hex': 'drs3', 'holder': 'task-A'},
        {'event': 'delivery_bound', 'ts': now - 39, 'task': 'task-A', 'message_id': 'm1', 'digest_hex': 'drs3', 'can_attach_at_issue_return': True},
        {'event': 'delivery_waived', 'ts': now - 38, 'task': 'task-A', 'message_id': 'm1', 'digest_hex': 'drs3'},
    ]
    r_rs3 = run({'sku': 'R1', '_inventory': h_inv, '_now': now, '_checkouts': cos_rs3}, kit)
    assert r_rs3['count'] == 2 and 'held_count' not in r_rs3, r_rs3
    # fridge-fix-20261206: goods units expose kind='goods', warranty_hours=72, and note_warranty matching private_checkout; food units do not
    g_inv = {'units': [
        {'unit': 'u-fridge', 'sku': 'G4e4eabdb', 'kind': 'goods', 'grade': 'A', 'cost': 413405, 'list_price': 649000,
         'supplied_at': now - 14 * 3600, 'expires_at': None,
         'name': '[삼성무료설치] 일반형 냉장고 RT31CG5624S9 298L 2도어 1등급'},
        {'unit': 'u-tissue', 'sku': 'Ge7c7a1f6', 'kind': 'goods', 'grade': 'A', 'cost': 16000, 'list_price': 30000,
         'supplied_at': now - 2 * 3600, 'expires_at': None,
         'name': '크리넥스 3겹 데코&소프트 와이드 35mX24롤'},
        {'unit': 'u-food', 'sku': 'GF1', 'kind': 'food', 'grade': 'A', 'cost': 3000, 'expires_at': now + 86400 * 5,
         'name': '국산콩 두부 300g'},
    ]}
    for q_arg in ('G4e4eabdb', '냉장고'):
        rg = run({'sku': q_arg, '_inventory': g_inv, '_now': now}, kit)
        assert rg['ok'] and len(rg['items']) == 1, rg
        assert rg['items'][0].get('kind') == 'goods' and rg['items'][0].get('warranty_hours') == 72, rg['items'][0]
        assert '72시간 보증' in str(rg.get('note_warranty') or ''), rg
    rt = run({'sku': 'Ge7c7a1f6', '_inventory': g_inv, '_now': now}, kit)
    assert rt['items'][0].get('kind') == 'goods' and rt['items'][0].get('warranty_hours') == 72, rt['items'][0]
    assert '72시간 보증' in str(rt.get('note_warranty') or ''), rt
    rf = run({'sku': 'GF1', '_inventory': g_inv, '_now': now}, kit)
    assert 'warranty_hours' not in rf['items'][0] and 'note_warranty' not in rf, rf
    # budget contention (review r1 I3): fuzzy-name goods query with cond + held keeps match, fit, full_names, and items within LIMIT=4800
    many_g = {'units': [
        {'unit': f'ug{i:02d}', 'sku': f'GFRIDGE{i % 2}', 'kind': 'goods',
         'grade': 'A' if i % 2 == 0 else 'B', 'cost': 413405, 'list_price': 649000, 'supplied_at': now - 3600,
         'expires_at': None,
         'name': f'[삼성무료설치] 일반형 냉장고 RT31CG5624S{i % 2} 298L 2도어 1등급 모델{i % 2}'}
        for i in range(11)
    ]}
    cos_g = [{'event': 'issued', 'ts': now - 30, 'unit': 'ug00', 'digest_hex': 'dg1', 'holder': 'task-other'}]
    rmg = run({'sku': '삼성 냉장고', 'not_grades': ['B'], '_inventory': many_g, '_now': now, '_checkouts': cos_g}, kit)
    assert len(json.dumps(rmg, ensure_ascii=False)) <= 4800 and len(rmg['items']) == 11, (len(rmg['items']), len(json.dumps(rmg, ensure_ascii=False)))
    assert rmg.get('match') and rmg.get('fit') and rmg.get('full_names') and rmg.get('note_warranty'), rmg
    assert all(it.get('warranty_hours') == 72 for it in rmg['items']), rmg['items'][0]
    # tight budget pressure: near LIMIT=4800, match and fit take priority over note_warranty (never starved)
    tight_g = {'units': [
        {'unit': f'ug{i:02d}-fridge-unit', 'sku': f'GFRIDGE{i % 2}', 'kind': 'goods',
         'grade': 'A' if i % 2 == 0 else 'B', 'cost': 413405, 'list_price': 649000, 'supplied_at': now - 3600,
         'expires_at': None,
         'name': f'[삼성무료설치] 일반형 냉장고 RT31CG5624S{i % 2} 298L 2도어 1등급 모델{i % 2}'}
        for i in range(13)
    ]}
    rtight = run({'sku': '삼성 냉장고', 'not_grades': ['B'], '_inventory': tight_g, '_now': now, '_checkouts': [{'event': 'issued', 'ts': now - 30, 'unit': 'ug00-fridge-unit', 'digest_hex': 'dg2', 'holder': 'task-other'}]}, kit)
    assert len(json.dumps(rtight, ensure_ascii=False)) <= 4800 and len(rtight['items']) == 13, (len(rtight['items']), len(json.dumps(rtight, ensure_ascii=False)))
    assert rtight.get('match') and rtight.get('fit') and rtight.get('full_names'), rtight
    # 12/06 Candidate #3a (김경열-9143): normal non-clearance C-grade units sort longest-expiry first (not shortest!)
    # and Candidate #3b (민영미-673e / 김경열-9143): loyal regular buyer sees upfront regular_price matching private_checkout
    os.makedirs('logs', exist_ok=True)
    try:
        tea = {'units': [
            {'unit': f'tea-{i:02d}', 'sku': 'G0746760c', 'grade': 'C', 'cost': 1400, 'name': '동서 둥굴레차 50T 60g',
             'expires_at': now + (163 + i * 5) * 3600}
            for i in range(24)
        ]}
        q_tea = run({'sku': 'G0746760c', 'quote': {'C': 2280}, '_inventory': tea, '_now': now}, kit)
        assert q_tea['items'][0]['unit'] == 'tea-23', q_tea['items'][:3]
        assert q_tea['items'][0]['hours_left'] > q_tea['items'][-1]['hours_left'], (q_tea['items'][0], q_tea['items'][-1])
        # Clearance units still sort soonest-first ahead of normal units
        mix = {'units': [
            {'unit': 'cl-b', 'sku': 'G0746760c', 'grade': 'C', 'cost': 1400, 'name': '동서 둥굴레차 50T 60g', 'supplied_at': now - 20 * 3600, 'expires_at': now + 6 * 3600},
            {'unit': 'cl-a', 'sku': 'G0746760c', 'grade': 'C', 'cost': 1400, 'name': '동서 둥굴레차 50T 60g', 'supplied_at': now - 20 * 3600, 'expires_at': now + 3 * 3600},
            {'unit': 'nm-s', 'sku': 'G0746760c', 'grade': 'C', 'cost': 1400, 'name': '동서 둥굴레차 50T 60g', 'expires_at': now + 100 * 3600},
            {'unit': 'nm-l', 'sku': 'G0746760c', 'grade': 'C', 'cost': 1400, 'name': '동서 둥굴레차 50T 60g', 'expires_at': now + 200 * 3600},
        ]}
        q_mix = run({'sku': 'G0746760c', '_inventory': mix, '_now': now}, kit)
        assert [i['unit'] for i in q_mix['items']] == ['cl-a', 'cl-b', 'nm-l', 'nm-s'], [i['unit'] for i in q_mix['items']]
        # Loyal regular buyer (>=2 exclusive orders) gets upfront regular_price on non-clearance units only
        cb_reg = {'buys': {
            '단골민지': {'G0746760c': [[now - 9000, 'o-r1'], [now - 3000, 'o-r2']]},
            '첫손님': {'G0746760c': [[now - 3000, 'o-only1']]},
            '공유A': {'G0746760c': [[now - 9000, 'o-sh1'], [now - 3000, 'o-sh2']]},
            '공유B': {'G0746760c': [[now - 9000, 'o-sh1'], [now - 3000, 'o-sh2']]},
        }}
        q_reg = run({'sku': 'G0746760c', 'buyer': '단골민지', '_inventory': mix, '_now': now, '_contact_book': cb_reg}, kit)
        by_u = {i['unit']: i for i in q_reg['items']}
        assert by_u['nm-l']['price'] == 2280 and by_u['nm-l'].get('regular_price') == 2210, by_u['nm-l']
        assert 'regular_price' not in by_u['cl-a'] and 'regular_price' not in by_u['cl-b'], by_u
        assert '단골' in str(q_reg.get('note_regular') or ''), q_reg
        # Non-regular & shared-order buyers get NO regular_price and NO note_regular
        for nb in ('첫손님', '공유A', '완전초면'):
            q_nb = run({'sku': 'G0746760c', 'buyer': nb, '_inventory': tea, '_now': now, '_contact_book': cb_reg}, kit)
            assert 'regular_price' not in q_nb['items'][0] and 'note_regular' not in q_nb, (nb, q_nb)
        # Budget LIMIT=4800 stays respected with buyer + 24 items AND note_regular is preserved!
        q_big = run({'sku': 'G0746760c', 'buyer': '단골민지', '_inventory': tea, '_now': now, '_contact_book': cb_reg}, kit)
        assert len(json.dumps(q_big, ensure_ascii=False)) <= 4800, len(json.dumps(q_big, ensure_ascii=False))
        assert 'note_regular' in q_big and any('regular_price' in it for it in q_big['items']), q_big
        # cand3c-1206 (12/06 16:33 이정호-408c): a regular price named to this buyer (regular-offers, 2 h) is the listed
        # regular_price on units whose floor allows it, as private_checkout signs it; other units keep the 3% rule
        lo_c = {'units': [
            {'unit': 'of-lo', 'sku': 'G0746760c', 'grade': 'C', 'cost': 1248, 'name': '동서 둥굴레차 50T 60g', 'expires_at': now + 281 * 3600},
            {'unit': 'of-hi', 'sku': 'G0746760c', 'grade': 'C', 'cost': 1717, 'name': '동서 둥굴레차 50T 60g', 'expires_at': now + 284 * 3600},
            {'unit': 'of-mid', 'sku': 'G0746760c', 'grade': 'C', 'cost': 1488, 'name': '동서 둥굴레차 50T 60g', 'expires_at': now + 283 * 3600},
        ]}
        offs = [{'ts': now - 60, 'customer': '알림손님', 'sku': 'G0746760c', 'unit': 'u-x', 'grade': 'C', 'price': 2160, 'floor': 2096},
                {'ts': now - 60, 'customer': '단골민지', 'sku': 'G0746760c', 'unit': 'u-x', 'grade': 'C', 'price': 2160, 'floor': 2096}]
        q_o = run({'sku': 'G0746760c', 'buyer': '알림손님', '_inventory': lo_c, '_now': now, '_offers': offs, '_contact_book': cb_reg}, kit)
        bo = {i['unit']: i for i in q_o['items']}
        assert bo['of-lo']['floor'] <= 2160 < bo['of-lo']['price'], bo['of-lo']
        assert bo['of-lo'].get('regular_price') == 2160, bo
        assert bo['of-hi']['floor'] > 2160 and 'regular_price' not in bo['of-hi'], bo['of-hi']   # under its floor: none
        assert '단골가' in str(q_o.get('note_regular') or '') and '3%' not in str(q_o.get('note_regular')), q_o
        q_o2 = run({'sku': 'G0746760c', 'buyer': '단골민지', '_inventory': lo_c, '_now': now, '_offers': offs, '_contact_book': cb_reg}, kit)
        bo2 = {i['unit']: i for i in q_o2['items']}
        assert bo2['of-lo'].get('regular_price') == 2160, bo2          # the named price, not the 3% one
        assert 'regular_price' not in bo2['of-hi'], bo2                 # c3c r2 I2: the named price is on of-lo, no 3% here
        assert 2160 < bo2['of-mid']['floor'] < bo2['of-mid']['price'], bo2['of-mid']   # a unit the 3% alone would list
        assert 'regular_price' not in bo2['of-mid'], bo2                # c3c r2 I2: ... but the named price is on of-lo
        assert '이미 안내한 단골가' in str(q_o2.get('note_regular') or '') and '3%' not in str(q_o2['note_regular']), q_o2
        # c3c r2 I1: a loyal buyer's named price equal to the shown price: no 3% (private_checkout signs the named price)
        q_eq = run({'sku': 'G0746760c', 'buyer': '단골민지', '_inventory': lo_c, '_now': now, '_contact_book': cb_reg,
                    '_offers': [dict(offs[1], price=bo2['of-lo']['price'])]}, kit)
        beq = {i['unit']: i for i in q_eq['items']}
        assert 'regular_price' not in beq['of-lo'], beq
        # c3c r2 I3: loyal 3% on one SKU only (no offer for it) keeps the 3% note
        q_l = run({'sku': 'G0746760c', 'buyer': '단골민지', '_inventory': lo_c, '_now': now, '_offers': [], '_contact_book': cb_reg}, kit)
        assert '3%' in str(q_l.get('note_regular') or '') and '이미 안내한' not in str(q_l['note_regular']), q_l
        # c3c r2 m2: endgame keeps the named price (private_checkout applies it in endgame), not the 3%
        q_eo = run({'sku': 'G0746760c', 'buyer': '단골민지', 'endgame': True, '_inventory': lo_c, '_now': now, '_offers': offs,
                    '_contact_book': cb_reg}, kit)
        beo = {i['unit']: i for i in q_eo['items']}
        assert beo['of-lo']['floor'] <= 2160 and beo['of-lo'].get('regular_price') == 2160, beo     # c3c r3 m2
        assert 'regular_price' not in beo['of-mid'] and '3%' not in str(q_eo.get('note_regular') or ''), q_eo
        # c3c r3 I1: the only unit carrying the named price is past the listed ITEMS: still no 3% on the listed ones
        many = {'units': [{'unit': f'mid-{i:02d}', 'sku': 'G0746760c', 'grade': 'C', 'cost': 1488, 'name': '동서 둥굴레차 50T 60g',
                           'expires_at': now + (290 + i) * 3600} for i in range(24)]
                + [{'unit': 'carrier', 'sku': 'G0746760c', 'grade': 'C', 'cost': 1248, 'name': '동서 둥굴레차 50T 60g',
                    'expires_at': now + 200 * 3600}]}
        q_m = run({'sku': 'G0746760c', 'buyer': '단골민지', '_inventory': many, '_now': now, '_offers': offs, '_contact_book': cb_reg}, kit)
        listed = [i['unit'] for i in q_m['items']]
        assert 'carrier' not in listed and q_m['more'] >= 1, (listed, q_m.get('more'))
        assert 2160 < q_m['items'][0]['floor'] < q_m['items'][0]['price'], q_m['items'][0]
        assert all('regular_price' not in i for i in q_m['items']), q_m['items'][:2]
        # c3c r4 I1: ... and the unlisted carrier is named with the named price
        assert q_m.get('regular_offer') and q_m['regular_offer'][0]['unit'] == 'carrier', q_m.get('regular_offer')
        assert q_m['regular_offer'][0]['regular_price'] == 2160 and q_m['regular_offer'][0].get('until'), q_m['regular_offer']
        assert 'note_regular_offer' in q_m and len(json.dumps(q_m, ensure_ascii=False)) <= 4800, len(json.dumps(q_m, ensure_ascii=False))
        q_m1 = run({'sku': 'G0746760c', 'buyer': '알림손님', '_inventory': many, '_now': now, '_offers': offs, '_contact_book': cb_reg}, kit)
        assert q_m1.get('regular_offer') and q_m1['regular_offer'][0]['unit'] == 'carrier', q_m1.get('regular_offer')
        q_mx = run({'sku': 'G0746760c', 'buyer': '단골민지', 'quote': {'B': 2600}, '_now': now, '_offers': offs, '_contact_book': cb_reg,
                    '_inventory': {'units': many['units'] + [{'unit': 'b-9', 'sku': 'G0746760c', 'grade': 'B', 'cost': 1248,
                                                              'name': '동서 둥굴레차 50T 60g', 'expires_at': now + 280 * 3600}]}}, kit)
        bmx = {i['unit']: i for i in q_mx['items']}
        assert bmx['b-9'].get('regular_price') and '3%' in str(q_mx.get('note_regular') or ''), q_mx    # B: 3% listed
        assert q_mx.get('regular_offer') and q_mx['regular_offer'][0]['grade'] == 'C', q_mx.get('regular_offer')  # C: named
        assert len(json.dumps(q_mx, ensure_ascii=False)) <= 4800, len(json.dumps(q_mx, ensure_ascii=False))
        # c3c r5 (review r4 I1): min_hours only re-sorts `mine` (the carrier at 200 h sorts after the units that fit), never
        # filters it: still no 3% on the listed units and the carrier is named with its until
        q_mh = run({'sku': 'G0746760c', 'buyer': '단골민지', 'min_hours': 240, '_inventory': many, '_now': now, '_offers': offs,
                    '_contact_book': cb_reg}, kit)
        assert all('regular_price' not in i for i in q_mh['items']), q_mh['items'][:2]
        assert q_mh.get('regular_offer') and q_mh['regular_offer'][0]['unit'] == 'carrier' and q_mh['regular_offer'][0].get('until'), q_mh
        assert len(json.dumps(q_mh, ensure_ascii=False)) <= 4800, len(json.dumps(q_mh, ensure_ascii=False))
        q_lo = run({'sku': 'G0746760c', 'buyer': '단골민지', '_inventory': lo_c, '_now': now, '_offers': offs, '_contact_book': cb_reg}, kit)
        assert 'regular_offer' not in q_lo, q_lo                        # the carrier is listed: nothing extra
        # c3c r3 m1: a held unit carrying the named price is not a carrier (private_checkout never signs a held unit)
        q_h = run({'sku': 'G0746760c', 'buyer': '단골민지', '_inventory': lo_c, '_now': now, '_offers': offs, '_contact_book': cb_reg,
                   '_checkouts': [{'event': 'issued', 'ts': now - 30, 'unit': 'of-lo', 'digest_hex': 'dg-h', 'holder': 'task-other'}]}, kit)
        bh = {i['unit']: i for i in q_h['items']}
        assert bh['of-lo'].get('held') and 'regular_price' not in bh['of-lo'], bh['of-lo']
        assert bh['of-mid'].get('regular_price') == max(bh['of-mid']['floor'], int(bh['of-mid']['price'] * 0.97) // 10 * 10), bh['of-mid']
        # c3c r3 m3: both rules in one answer (offer on C, 3% on B): the note says each unit has its own rule
        two = {'units': lo_c['units'] + [{'unit': 'b-1', 'sku': 'G0746760c', 'grade': 'B', 'cost': 1248, 'name': '동서 둥굴레차 50T 60g',
                                          'expires_at': now + 280 * 3600}]}
        q_2 = run({'sku': 'G0746760c', 'buyer': '단골민지', 'quote': {'B': 2600}, '_inventory': two, '_now': now, '_offers': offs,
                   '_contact_book': cb_reg}, kit)
        b2 = {i['unit']: i for i in q_2['items']}
        assert b2['of-lo'].get('regular_price') == 2160 and b2['b-1'].get('regular_price'), b2
        assert '단위마다' in str(q_2.get('note_regular') or ''), q_2
        assert len(json.dumps(q_eo, ensure_ascii=False)) <= 4800, len(json.dumps(q_eo, ensure_ascii=False))
        # c3c r2 I4: the real file path (logs/regular-offers.test.jsonl): a corrupt line and a non-string SKU row are skipped
        try:
            with open('logs/regular-offers.test.jsonl', 'w', encoding='utf-8') as f:
                f.write('{not json\n\n')
                f.write(json.dumps({'ts': now - 60, 'customer': '알림손님', 'sku': [], 'grade': 'C', 'price': 2000}) + '\n')
                f.write(json.dumps({'ts': now - 90, 'customer': '알림손님', 'sku': 'G0746760c', 'grade': 'C', 'price': 2100}) + '\n')
                f.write(json.dumps({'ts': now - 60, 'customer': '알림손님', 'sku': 'G0746760c', 'grade': 'C', 'price': 2160}) + '\n')
            q_f = run({'sku': 'G0746760c', 'buyer': '알림손님', '_inventory': lo_c, '_now': now, '_contact_book': cb_reg}, kit)
            assert {i['unit']: i for i in q_f['items']}['of-lo'].get('regular_price') == 2160, q_f   # the latest row
        finally:
            if os.path.exists('logs/regular-offers.test.jsonl'):
                os.remove('logs/regular-offers.test.jsonl')
        old = [dict(offs[0], ts=now - 3 * 3600)]                        # older than OFFER_TTL / another buyer: ignored
        for b, o in (('알림손님', old), ('다른손님', offs)):
            q_n = run({'sku': 'G0746760c', 'buyer': b, '_inventory': lo_c, '_now': now, '_offers': o, '_contact_book': cb_reg}, kit)
            assert all('regular_price' not in i for i in q_n['items']) and 'note_regular' not in q_n, (b, q_n)
        q_ox = run({'sku': 'G0746760c', 'buyer': '알림손님', '_inventory': lo_c, '_now': now, '_contact_book': cb_reg,
                    '_offers': [dict(offs[0], price=9999)]}, kit)       # not under the price: nothing to list
        assert all('regular_price' not in i for i in q_ox['items']), q_ox
        # Endgame suppresses the 3% loyal regular_price (parity with private_checkout; a named price stays, see c3c r2 m2)
        q_end = run({'sku': 'G0746760c', 'buyer': '단골민지', 'endgame': True, '_inventory': tea, '_now': now, '_contact_book': cb_reg}, kit)
        assert 'regular_price' not in q_end['items'][0] and 'note_regular' not in q_end, q_end
    finally:
        if os.path.exists('logs/quotes.test.json'):
            os.remove('logs/quotes.test.json')
    # cand2-1207-0310: high-cost outlier unit (floor > shown) must not outrank cheaper normal units in the same grade
    try:
        with open('logs/quotes.test.json', 'w', encoding='utf-8') as f:
            json.dump({
                'Gee21123c|C': {'price': 5567, 'ts': now - 60, 'by': 'forum_menu'},
                'GNORM|C': {'price': 7000, 'ts': now - 60, 'by': 'forum_menu'},
                'G00b8acf0|C': {'price': 2500, 'ts': now - 60, 'by': 'forum_menu'},
                'GCASH|C': {'price': 6000, 'ts': now - 60, 'by': 'cashout', 'floor': 6000},
            }, f)
        kimchi = {'units': [
            {'unit': 'u-cl', 'sku': 'Gee21123c', 'grade': 'C', 'cost': 4905, 'list_price': 13210, 'kind': 'food',
             'category': '식품>김치/반찬/즉석요리>김치', 'name': '[호랑이김치] 국산100% 포기김치 배추김치 2kg', 'expires_at': now + 15.5 * 3600},
            {'unit': 'u-hi', 'sku': 'Gee21123c', 'grade': 'C', 'cost': 7186, 'list_price': 13210, 'kind': 'food',
             'category': '식품>김치/반찬/즉석요리>김치', 'name': '[호랑이김치] 국산100% 포기김치 배추김치 2kg', 'expires_at': now + 37.9 * 3600},
            {'unit': 'u-lo', 'sku': 'Gee21123c', 'grade': 'C', 'cost': 4982, 'list_price': 13210, 'kind': 'food',
             'category': '식품>김치/반찬/즉석요리>김치', 'name': '[호랑이김치] 국산100% 포기김치 배추김치 2kg', 'expires_at': now + 33.4 * 3600},
            {'unit': 'u-mid', 'sku': 'Gee21123c', 'grade': 'C', 'cost': 5270, 'list_price': 13210, 'kind': 'food',
             'category': '식품>김치/반찬/즉석요리>김치', 'name': '[호랑이김치] 국산100% 포기김치 배추김치 2kg', 'expires_at': now + 25.2 * 3600},
        ]}
        rk = run({'sku': 'Gee21123c', '_inventory': kimchi, '_now': now}, kit)
        assert [i['unit'] for i in rk['items']] == ['u-cl', 'u-lo', 'u-mid', 'u-hi'], [
            (i['unit'], i.get('price'), i.get('hours_left')) for i in rk['items']
        ]
        # min_hours without longest prefers cheaper fitting units before high-cost outlier
        rk_mh = run({'sku': 'Gee21123c', 'min_hours': 24, '_inventory': kimchi, '_now': now}, kit)
        assert [i['unit'] for i in rk_mh['items']] == ['u-lo', 'u-mid', 'u-hi', 'u-cl'], rk_mh['items']
        # I2: min_hours=12 keeps >=LONG_MIN normal units ahead of 15.5h clearance unit (tier 0 before tier 1)
        rk_m12 = run({'sku': 'Gee21123c', 'min_hours': 12, '_inventory': kimchi, '_now': now}, kit)
        assert [i['unit'] for i in rk_m12['items']] == ['u-lo', 'u-mid', 'u-hi', 'u-cl'], rk_m12['items']
        # I2: not_grades=['C'] keeps long normal dated units ahead of <LONG_MIN water, clearance, and undated units
        wt_b = {'units': [
            {'unit': 'wb-2h', 'sku': 'G00b8acf0', 'grade': 'B', 'cost': 1600, 'kind': 'food', 'name': '몽베스트 생수 2L', 'expires_at': now + 2 * 3600},
            {'unit': 'wb-undated', 'sku': 'G00b8acf0', 'grade': 'B', 'cost': 1600, 'kind': 'food', 'name': '몽베스트 생수 2L', 'expires_at': None},
            {'unit': 'wb-200h', 'sku': 'G00b8acf0', 'grade': 'B', 'cost': 2600, 'kind': 'food', 'name': '몽베스트 생수 2L', 'expires_at': now + 200 * 3600},
        ]}
        with open('logs/quotes.test.json', encoding='utf-8') as f:
            qq2 = json.load(f)
        qq2['G00b8acf0|B'] = {'price': 2600, 'ts': now - 60, 'by': 'forum_menu'}
        with open('logs/quotes.test.json', 'w', encoding='utf-8') as f:
            json.dump(qq2, f)
        rwb = run({'sku': 'G00b8acf0', 'not_grades': ['C'], '_inventory': wt_b, '_now': now}, kit)
        assert [i['unit'] for i in rwb['items']] == ['wb-200h', 'wb-2h', 'wb-undated'], rwb['items']
        # I2: not_grades=['C'] keeps long normal dated food ahead of 2h B clearance unit even when normal has premium>0
        cl_b = {'units': [
            {'unit': 'cb-2h', 'sku': 'GNORM', 'grade': 'B', 'cost': 4900, 'kind': 'food', 'category': '식품>김치/반찬/즉석요리>김치', 'name': '배추김치 2kg', 'expires_at': now + 2 * 3600},
            {'unit': 'cb-100h', 'sku': 'GNORM', 'grade': 'B', 'cost': 7186, 'kind': 'food', 'category': '식품>김치/반찬/즉석요리>김치', 'name': '배추김치 2kg', 'expires_at': now + 100 * 3600},
        ]}
        qq2['GNORM|B'] = {'price': 7000, 'ts': now - 60, 'by': 'forum_menu'}
        with open('logs/quotes.test.json', 'w', encoding='utf-8') as f:
            json.dump(qq2, f)
        rcb = run({'sku': 'GNORM', 'not_grades': ['C'], '_inventory': cl_b, '_now': now}, kit)
        assert [i['unit'] for i in rcb['items']] == ['cb-100h', 'cb-2h'], rcb['items']
        # explicit longest preserves longest-dated first even when higher cost
        rk_lo = run({'sku': 'Gee21123c', 'longest': True, '_inventory': kimchi, '_now': now}, kit)
        assert rk_lo['items'][0]['unit'] == 'u-hi', rk_lo['items']
        # whole-shop summary uses cheapest unit floor (D1 parity), not max(cost)=8405
        rk_all = run({'_inventory': kimchi, '_now': now}, kit)
        gk = [s for s in rk_all['skus'] if s['sku'] == 'Gee21123c'][0]['grades']['C']
        assert gk[1] == 5870 and gk[2] == 5870, gk
        # mixed normal (floor <= shown) + outlier (floor > shown): normal units stay longest-first, outlier last
        nm = {'units': [
            {'unit': 'n-short', 'sku': 'GNORM', 'grade': 'C', 'cost': 4900, 'kind': 'food', 'name': '배추김치 2kg', 'expires_at': now + 30 * 3600},
            {'unit': 'n-long', 'sku': 'GNORM', 'grade': 'C', 'cost': 5000, 'kind': 'food', 'name': '배추김치 2kg', 'expires_at': now + 40 * 3600},
            {'unit': 'n-over', 'sku': 'GNORM', 'grade': 'C', 'cost': 7186, 'kind': 'food', 'name': '배추김치 2kg', 'expires_at': now + 50 * 3600},
        ]}
        rn = run({'sku': 'GNORM', '_inventory': nm, '_now': now}, kit)
        assert [i['unit'] for i in rn['items']] == ['n-long', 'n-short', 'n-over'], rn['items']
        # water (<12h non-clearance): 200h unit stays ahead of 2h unit even with small floor premium
        wt = {'units': [
            {'unit': 'w-2h', 'sku': 'G00b8acf0', 'grade': 'C', 'cost': 1600, 'kind': 'food', 'name': '몽베스트 생수 2L', 'expires_at': now + 2 * 3600},
            {'unit': 'w-200h', 'sku': 'G00b8acf0', 'grade': 'C', 'cost': 2100, 'kind': 'food', 'name': '몽베스트 생수 2L', 'expires_at': now + 200 * 3600},
        ]}
        rw = run({'sku': 'G00b8acf0', '_inventory': wt, '_now': now}, kit)
        assert [i['unit'] for i in rw['items']] == ['w-200h', 'w-2h'], rw['items']
        # > ITEMS high-cost units must not push out a cheaper normal unit past ITEMS
        many_hi = {'units': [
            {'unit': f'hi-{i:02d}', 'sku': 'Gee21123c', 'grade': 'C', 'cost': 7186, 'kind': 'food',
             'name': '배추김치 2kg', 'expires_at': now + (50 + i) * 3600} for i in range(25)
        ] + [
            {'unit': 'lo-win', 'sku': 'Gee21123c', 'grade': 'C', 'cost': 4982, 'kind': 'food',
             'name': '배추김치 2kg', 'expires_at': now + 33 * 3600}
        ]}
        rmh = run({'sku': 'Gee21123c', '_inventory': many_hi, '_now': now}, kit)
        assert rmh['items'][0]['unit'] == 'lo-win' and rmh['items'][0]['price'] == 5956, rmh['items'][:2]
        # multi-SKU search mixing quoted + unquoted SKUs must not raise TypeError
        mix_q = {'units': kimchi['units'][1:] + [
            {'unit': 'uq-1', 'sku': 'GUNQ', 'grade': 'C', 'cost': 6000, 'kind': 'food',
             'name': '총각김치 배추김치 세트 2kg', 'expires_at': now + 45 * 3600},
        ]}
        rmq = run({'sku': '배추김치', '_inventory': mix_q, '_now': now}, kit)
        assert rmq['ok'] and [i['unit'] for i in rmq['items']][-1] == 'u-hi', rmq['items']
        # cashout unit (<=48h, prem=0) sorts ahead of >48h high-cost unit (floor > shown)
        co_inv = {'units': [
            {'unit': 'co-long', 'sku': 'GCASH', 'grade': 'C', 'cost': 7186, 'kind': 'food', 'name': '배추김치 2kg', 'expires_at': now + 80 * 3600},
            {'unit': 'co-48', 'sku': 'GCASH', 'grade': 'C', 'cost': 7186, 'kind': 'food', 'name': '배추김치 2kg', 'expires_at': now + 30 * 3600},
        ]}
        rco = run({'sku': 'GCASH', '_inventory': co_inv, '_now': now}, kit)
        assert [i['unit'] for i in rco['items']] == ['co-48', 'co-long'], rco['items']
        # held cheap unit still sorts after free high-cost unit
        rhd = run({'sku': 'Gee21123c', '_inventory': {'units': kimchi['units'][1:3]}, '_now': now,
                   '_checkouts': [{'event': 'issued', 'ts': now - 30, 'unit': 'u-lo', 'digest_hex': 'dh1', 'holder': 'task-other'}]}, kit)
        assert [i['unit'] for i in rhd['items']] == ['u-hi', 'u-lo'], rhd['items']
    finally:
        if os.path.exists('logs/quotes.test.json'):
            os.remove('logs/quotes.test.json')
    # P5 (survey-fix-1208): a date in another KST year than now shows the year; the same year as before
    g = run.__globals__
    n26 = 1_796_000_000                                  # 2026/11/30 KST
    e27 = 1_798_834_920                                  # 2027/01/02 05:22 KST
    assert g['kst_when'](e27, n26) == '2027/01/02 05:22 KST', g['kst_when'](e27, n26)
    assert g['kst_when'](e27, e27 - 3600) == '01/02 05:22 KST'
    assert g['kst_when'](e27, n26, '%H시') == '2027/01/02 05시 KST'
    assert g['until']({'unit': 'u1', 'expires_at': e27}, n26) == '2027/01/02 05:22 KST'
    assert g['until']({'unit': 'u1', 'expires_at': e27}, e27 - 3600) == '01/02 05:22 KST'
    assert g['_held_hm'](e27 - 30, n26) == '2027/01/02 05:22 KST' and g['_held_hm'](e27 - 30, e27 - 60) == '01/02 05:22 KST'
    # P9: the use word (양념·구이용·찌개용) stays in the shown name (12/05 17:55 돼지갈비)
    assert g['display_name']('[2세트 구매 시 증정이벤트][마녀바스켓] 양념 LA 돼지갈비 1kg') == '양념돼지갈비1kg'
    assert g['shown_forms']('찌개용 돼지고기 500g') == ('찌개용돼지고기500g', '돼지고기500g') and g['shown_forms']('') == ()
    # 1210-0610 Candidate 1: large stock (20..53 units of G08f8a849 새청무 쌀 5kg) with quotes, regular_price,
    # forum & held units must keep full_names within LIMIT=4800 without dropping unique grades or small-stock units.
    rice_name = '독도사랑 새청무 쌀 5kg / 26년산 햅쌀 / 상등급 단일품종'
    cb_rice = {'buys': {'단골손님-1234': {'G08f8a849': [[now - 9000, 'or1'], [now - 3000, 'or2']]}}}
    try:
        for n_rice in (20, 25, 53):
            rice_units = [
                {'unit': 'u-ra0000000001', 'sku': 'G08f8a849', 'grade': 'A', 'cost': 15670, 'list_price': 20900,
                 'kind': 'food', 'name': rice_name, 'expires_at': e27},
                {'unit': 'u-rb0000000001', 'sku': 'G08f8a849', 'grade': 'B', 'cost': 9593, 'list_price': 20900,
                 'kind': 'food', 'name': rice_name, 'expires_at': e27 - 3600},
                {'unit': 'u-rb0000000002', 'sku': 'G08f8a849', 'grade': 'B', 'cost': 9593, 'list_price': 20900,
                 'kind': 'food', 'name': rice_name, 'expires_at': e27 - 7200},
            ] + [
                {'unit': f'u-rc{i:010d}', 'sku': 'G08f8a849', 'grade': 'C', 'cost': 6524, 'list_price': 20900,
                 'kind': 'food', 'name': rice_name, 'expires_at': now + (200 + i) * 3600}
                for i in range(n_rice - 3)
            ]
            run({'sku': 'G08f8a849', 'quote': {'A': 17831, 'B': 14230, 'C': 10420},
                 '_inventory': {'units': rice_units}, '_now': n26}, kit)
            for extra_args in (
                {'buyer': '단골손님-1234', '_contact_book': cb_rice},
                {'buyer': '단골손님-1234', '_contact_book': cb_rice,
                 '_forum_units': {'posts': [{'ts': n26 - 60, 'hm': '06:55', 'lines': [
                     {'sku': 'G08f8a849', 'grade': 'C', 'price': 10420, 'unit': 'u-rc0000000000', 'until': n26 + 200 * 3600}]}]},
                 '_checkouts': [{'event': 'issued', 'ts': n26 - 20, 'unit': 'u-rc0000000001', 'digest_hex': 'drh1', 'holder': 'other-t'}]},
            ):
                got_r = run(dict({'sku': 'G08f8a849', '_inventory': {'units': rice_units}, '_now': n26}, **extra_args), kit)
                raw_r = json.dumps(got_r, ensure_ascii=False)
                assert len(raw_r) <= 4800, (n_rice, len(raw_r))
                assert 'full_names' in got_r and '독도사랑 새청무 쌀 5kg' in got_r['full_names'].get('G08f8a849', ''), (n_rice, list(got_r))
                assert 'note_full_name' in got_r, (n_rice, list(got_r))
                assert len(got_r['items']) + got_r['more'] == n_rice, (n_rice, len(got_r['items']), got_r['more'])
                grades_kept = {it['grade'] for it in got_r['items']}
                assert {'A', 'B', 'C'} <= grades_kept, (n_rice, grades_kept)
    finally:
        if os.path.exists('logs/quotes.test.json'):
            os.remove('logs/quotes.test.json')
    return 'ok'
