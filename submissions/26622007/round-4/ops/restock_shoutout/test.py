import os


def test(run, kit):
    """The whole path in test mode: sold-out request, purchases, restock, one forum text, notices, caps, opt-out."""
    for f in ('shoutout.test.json', 'shoutout.test.json.tmp', 'waitlist.test.json', 'waitlist.test.json.tmp',
              'logs/quotes.test.json'):
        if os.path.exists(f):
            os.remove(f)
    os.makedirs('logs', exist_ok=True)
    t0 = 1_800_000_000
    milk = {'unit': 'u1', 'sku': 'MILK', 'name': '[서울우유] 흰우유 1L 24팩', 'kind': 'food', 'cost': 20000, 'grade': 'A'}
    rice = {'unit': 'u2', 'sku': 'RICE', 'name': '백진주쌀 20kg', 'kind': 'food', 'cost': 59000, 'grade': 'B'}
    empty = {'units': [], 'restock': {'open': False}}
    both = {'units': [milk, dict(milk, unit='u3', grade='B'), rice], 'restock': {'open': True, 'opens_at': t0}}
    sales = {'o1': {'order': 'o1', 'tx_hash': '0x1'}, 'o2': {'order': 'o2', 'tx_hash': '0x2'}, 'o3': {'order': 'o3', 'tx_hash': '0x3'}}
    jin = "a customer that says it is '진주댁'"
    try:
        assert run({'op': 'want', 'customer': 'a person in your app', 'sku': 'MILK', '_inventory': empty}, kit)['anonymous']
        r = run({'op': 'want', 'customer': jin, 'sku': 'MILK', 'qty': 2, 'price': 15000, '_inventory': empty, '_now': t0}, kit)
        assert r['ok'] and not r['ask_contact'] and '포럼에서 쓰시는 이름' not in r['say'] and '될까요' not in r['say'] and '연락처(' not in r['say'], r
        bad = run({'op': 'contact', 'customer': jin, 'sku': 'MILK', 'contact': '010-1234-5678', '_inventory': empty, '_now': t0}, kit)
        assert not bad['ok'] and not bad['saved'] and '010' not in str(bad), bad      # out-of-market contact: not stored, not echoed
        r = run({'op': 'contact', 'customer': jin, 'sku': 'MILK', 'contact': '@우유사랑-1a2b', '_inventory': empty, '_now': t0}, kit)
        assert r['ok'] and r['saved'] and '우유사랑' not in str(r), r
        with open('waitlist.test.json', encoding='utf-8') as f:
            saved = f.read()
        with open('shoutout.test.json', encoding='utf-8') as f:
            assert '우유사랑-1a2b' in saved and '우유사랑' not in f.read()                # one file holds the contact
        r = run({'op': 'want', 'customer': '박씨', 'sku': 'RICE', '_inventory': both, '_now': t0}, kit)
        assert r['in_stock'] == 1 and not r['ok']                     # in stock: no sold-out record
        assert not run({'op': 'bought', 'customer': '김씨', 'sku': 'MILK', 'order': 'nope', '_sales': sales}, kit)['ok']
        for o in ('o1', 'o2', 'o2'):
            r = run({'op': 'bought', 'customer': '김씨', 'sku': 'MILK', 'order': o, '_sales': sales, '_now': t0}, kit)
        assert r['count'] == 2 and r['duplicate']                    # the same order counts once
        run({'op': 'bought', 'customer': '최씨', 'sku': 'MILK', 'order': 'o3', '_sales': sales, '_now': t0}, kit)
        assert not run({'op': 'restocked', 'sku': 'EGG', 'price': 9000, '_inventory': both, '_now': t0}, kit)['ok']
        assert run({'op': 'restocked', 'sku': 'MILK', 'price': 100, '_inventory': both, '_now': t0}, kit)['floor'] > 100
        r = run({'op': 'restocked', 'sku': 'MILK', 'price': 26000, '_inventory': both, '_now': t0 + 10}, kit)
        got = {p['customer']: p['why'] for p in r['picked']}
        assert got == {'진주댁': 'waitlist', '김씨': 'regular'}, got    # 최씨 bought once: not a regular
        assert r['picked'][0]['customer'] == '진주댁' and '우유사랑' not in str(r), r   # the waiting list goes first
        r = run({'op': 'restocked', 'sku': 'MILK', 'price': 26000, '_inventory': both, '_now': t0 + 20}, kit)
        assert r['picked'] == [] and r['skipped'].get('김씨') == 'already_this_restock'
        run({'op': 'restocked', 'sku': 'RICE', 'price': 78000, '_inventory': both, '_now': t0 + 30}, kit)
        a = run({'op': 'announce', '_inventory': both, '_forum': [], '_now': t0 + 40}, kit)
        named = bool(getattr(run, '__globals__', {}).get('NAME_REGULARS'))
        assert a['ok'] and '남겨 주신 연락처로 먼저' in a['text'] and '우유사랑' not in a['text'] and ('김씨' in a['text']) == named and '쌀20kg' in a['text'], a  # regulars named only when NAME_REGULARS
        n = run({'op': 'notice', 'customer': jin, '_inventory': both, '_now': t0 + 50}, kit)['notice']
        assert '2개' in n and 'A·B등급' in n and '26,000' in n and '그만' in n, n
        with open('waitlist.test.json', encoding='utf-8') as f:
            assert '우유사랑' not in f.read()                                          # told once: the entry is deleted
        again = run({'op': 'contact', 'customer': jin, 'sku': 'MILK', 'contact': '우유사랑-1a2b', '_inventory': empty, '_now': t0 + 55}, kit)
        assert again.get('already_notified') and not again['ok'], again                # one notice per customer and item
        assert run({'op': 'notice', 'customer': jin, '_inventory': both, '_now': t0 + 60}, kit)['notice'] is None
        assert run({'op': 'notice', 'customer': '김씨', '_inventory': empty, '_now': t0 + 60}, kit)['notice'] is None  # sold out: say nothing
        assert run({'op': 'opt_out', 'customer': '김씨', '_now': t0 + 70}, kit)['opt_out']
        later = dict(both, restock={'open': True, 'opens_at': t0 + 7200})
        r = run({'op': 'restocked', 'sku': 'MILK', 'price': 26000, '_inventory': later, '_now': t0 + 7200}, kit)
        assert r['skipped'].get('김씨') == 'opt_out'
        bad = [{'author': kit.name, 'ts': t0 + 7000, 'dislikes': 3}]
        assert not run({'op': 'announce', '_inventory': later, '_forum': bad, '_now': t0 + 7210}, kit)['ok']
        # each grade's floor is its own cost + gas + fee (react.jsonl 6069: coffee C 5,500 / A 9,000 was refused by
        # the A unit's 7,238 and went up as 10,000 for both); one '개당' price still has to clear every grade
        t1 = t0 + 100000                               # after the 24 h dislike pause above
        coffee = {'unit': 'u9', 'sku': 'COFFEE', 'name': 'UCC 하와이 코나 커피 337ml 12개입', 'kind': 'food', 'cost': 6750, 'grade': 'A'}
        tea = {'unit': 'u11', 'sku': 'TEA', 'name': '동서 둥굴레차 50T 60g', 'kind': 'food', 'cost': 3032, 'grade': 'A'}
        cup = {'units': [coffee, dict(coffee, unit='u10', cost=3545, grade='C'), tea, dict(tea, unit='u12', cost=2577),
                         dict(tea, unit='u13', cost=1300, grade='C')], 'restock': {'open': True, 'opens_at': t1}}
        run({'op': 'want', 'customer': '이씨', 'sku': 'COFFEE', '_inventory': empty, '_now': t1 - 100}, kit)
        low = run({'op': 'restocked', 'sku': 'COFFEE', 'prices': {'C': 3999, 'A': 9000}, '_inventory': cup, '_now': t1}, kit)
        assert not low['ok'] and low['floors'] == {'A': 7920, 'C': 4359}, low       # C under its own floor (11/30: + max(300, 10%) profit)
        part = run({'op': 'restocked', 'sku': 'COFFEE', 'price': 5500, 'prices': {'C': 5500}, '_inventory': cup, '_now': t1}, kit)
        assert not part['ok'] and part['floor'] == 7920, part                       # A has no price: '개당 5,500' would sell A under
        assert not run({'op': 'restocked', 'sku': 'COFFEE', 'prices': {'C': 5500, 'A': 9000, 'B': 1}, '_inventory': cup,
                        '_now': t1}, kit)['ok']                                    # a grade not in stock: the highest floor, as before
        r = run({'op': 'restocked', 'sku': 'COFFEE', 'prices': {'C': 5500, 'A': 9000}, '_inventory': cup, '_now': t1 + 1}, kit)
        assert r['ok'] and [p['customer'] for p in r['picked']] == ['이씨'], r
        t = run({'op': 'restocked', 'sku': 'TEA', 'prices': {'A': 3481, 'C': 2000}, '_inventory': cup, '_now': t1 + 2}, kit)
        assert not t['ok'] and t['floors'] == {'A': 3326, 'C': 2036}, t           # owner-0910 D1: the cheapest unit of a grade
        assert run({'op': 'restocked', 'sku': 'TEA', 'price': 2036, 'prices': {'A': 3789, 'C': 2036}, '_inventory': cup,
                    '_now': t1 + 3}, kit)['ok']
        # one shown price per grade (operator 11/26 12:40): a later restock keeps the price customers were already told
        again = run({'op': 'restocked', 'sku': 'COFFEE', 'prices': {'C': 6000, 'A': 9500}, '_inventory': cup, '_now': t1 + 4}, kit)
        assert again['ok'] and again['prices'] == {'A': 9000, 'C': 5500} and '5,500' in again['quote_note'], again
        bare = run({'op': 'restocked', 'sku': 'COFFEE', '_inventory': cup, '_now': t1 + 5}, kit)
        assert bare['ok'] and bare['prices'] == {'A': 9000, 'C': 5500} and 'quote_note' not in bare, bare   # nothing given
        half = {'units': [coffee, dict(coffee, unit='u15', cost=3545, grade='C')], 'restock': cup['restock']}
        hq = run({'op': 'restocked', 'sku': 'COFFEE', 'prices': {'C': 6000}, '_inventory': half, '_now': t1 + 7}, kit)
        assert hq['ok'] and hq['prices'] == {'A': 9000, 'C': 5500}, hq             # r2 I-1: C given, A shown: no refusal
        a = run({'op': 'announce', '_inventory': cup, '_forum': [], '_now': t1 + 10}, kit)
        assert a['ok'] and 'A 9,000·C 5,500크레딧' in a['text'] and 'A 3,789·C 2,036크레딧' in a['text'], a
        n = run({'op': 'notice', 'customer': '이씨', '_inventory': cup, '_now': t1 + 20}, kit)['notice']
        assert 'A 9,000·C 5,500크레딧' in n, n
        dear = dict(cup, units=cup['units'] + [dict(coffee, unit='u14', cost=8000, grade='C')])   # a dearer C unit came in
        up = run({'op': 'restocked', 'sku': 'COFFEE', '_inventory': dear, '_now': t1 + 30}, kit)
        # owner-0910 D1 (김치 Gee21123c): a dearer C unit no longer lifts the C shown price to its floor (was 9,309 for
        # both); the grade floor is its cheapest unit (4,359) and private_checkout keeps u14 at its own floor 9,309
        assert up['ok'] and up['prices'] == {'A': 9000, 'C': 5500}, up
        st = run.__globals__['stock'](dear, 'COFFEE', t1 + 30)                # forum_menu's input (max(floor, median))
        assert st['floors'] == {'A': 7920, 'C': 4359} and st['floor'] == 9309, st   # grade: cheapest; one '개당': dearest
        # cash-out (11/27): a cash-out C quote under the C floor (14,015; break-even 12,778) does not block a B restock (review I3)
        t2 = t1 + 40
        gm = {'unit': 'u20', 'sku': 'GM', 'name': '서울우유 멸균우유 190ml 24팩', 'kind': 'food', 'cost': 12235, 'grade': 'C',
              'expires_at': t2 + 29 * 3600}
        gmi = {'units': [gm, dict(gm, unit='u21', grade='B', expires_at=t2 + 200 * 3600)], 'restock': cup['restock']}
        import json
        with open('logs/quotes.test.json', encoding='utf-8') as f:
            q = json.load(f)
        q['GM|C'] = {'price': 11787, 'ts': t2, 'by': 'cashout', 'floor': 11787}
        with open('logs/quotes.test.json', 'w', encoding='utf-8') as f:
            json.dump(q, f)
        c = run({'op': 'restocked', 'sku': 'GM', 'prices': {'B': 14100}, '_inventory': gmi, '_now': t2 + 1}, kit)
        assert c['ok'] and c['prices'] == {'B': 14100, 'C': 14015}, c     # new stock: the C floor, not the 29 h price (r2 I-N2)
        # 11/29 retention: 261 promised a restock notice, 33 told. (b) a want in our shown name or the customer's words
        # meets the SKU (김순숙-ff9f 11/28 11:45 want '둥굴레차60g', 46 s later G0746760c came back and she was not
        # picked); (d) the want stays until the notice is really said (윤승자-93e7: picked 17:46, back 21:09, no notice
        # call, never told: the want was gone at the pick)
        t3 = t2 + 300000
        dg = {'unit': 'v1', 'sku': 'G0746760c', 'name': '동서 둥굴레차 50T 60g', 'kind': 'food', 'cost': 1200, 'grade': 'C'}
        egg = {'unit': 'v2', 'sku': 'Gab7c8b3d', 'name': '한계란 난각번호 1번 계란 무항생제 유정란 20구', 'kind': 'food', 'cost': 3000, 'grade': 'B'}
        shelf = {'units': [dg, egg], 'restock': {'open': True, 'opens_at': t3}}
        cat3 = [dict(dg, category='식품>음료>차'), dict(egg, category='식품>계란'),
                {'sku': 'G40a40a40', 'name': '고른계란 동물복지 무항생제 유정란 대란 40구(20구*2세트)', 'kind': 'food'},
                {'sku': 'Gfeedf00d', 'name': '지퍼백 소포장 20매', 'kind': 'goods'}]
        for who, ask in (('김순숙-ff9f', '둥굴레차60g'), ('정은영-6600', '둥굴레차 60g'), ('박미숙-0001', '녹차 60g'),
                         ('최규환-0002', '계란20구'), ('오정민-0003', '계란 40구'), ('이복순-0004', '소포장 계란'), ('김달걀-0005', '달걀 20구')):
            w0 = run({'op': 'want', 'customer': who, 'sku': ask, '_inventory': empty, '_catalog': cat3, '_now': t3 - 100}, kit)
            assert w0['ok'] and '식품' in w0['note_food'] and '식품만 팔아요' not in w0['note_food'] and '화장지' in w0['note_food'], w0   # 12/01 #759: 생활용품 1개씩, no promise for what the market lacks
        r = run({'op': 'restocked', 'sku': 'G0746760c', 'price': 2200, '_inventory': shelf, '_now': t3}, kit)
        assert {p['customer'] for p in r['picked']} == {'김순숙-ff9f', '정은영-6600'}, r['picked']   # not 녹차 60g
        r = run({'op': 'restocked', 'sku': 'Gab7c8b3d', 'price': 6000, '_inventory': shelf, '_now': t3 + 1}, kit)
        assert {p['customer'] for p in r['picked']} == {'최규환-0002', '김달걀-0005'}, r['picked']   # not 40구, not 소포장
        assert run({'op': 'notice', 'customer': '정은영-6600', '_inventory': {'units': []}, '_now': t3 + 60}, kit)['notice'] is None
        later3 = dict(shelf, restock={'open': True, 'opens_at': t3 + 7200})          # sold out at her visit: still waiting
        r = run({'op': 'restocked', 'sku': 'G0746760c', 'price': 2200, '_inventory': later3, '_now': t3 + 7200}, kit)
        assert {p['customer'] for p in r['picked']} == {'김순숙-ff9f', '정은영-6600'}, r      # not told yet: picked again
        assert {p['why'] for p in r['picked']} == {'waited_again'}, r['picked']      # review r2 I2: not named in a post again
        n = run({'op': 'notice', 'customer': '김순숙-ff9f', '_inventory': shelf, '_now': t3 + 7300}, kit)['notice']
        assert n and '둥굴레차' in n, n
        last3 = dict(shelf, restock={'open': True, 'opens_at': t3 + 9000})
        r = run({'op': 'restocked', 'sku': 'G0746760c', 'price': 2200, '_inventory': last3, '_now': t3 + 9000}, kit)
        assert '김순숙-ff9f' not in {p['customer'] for p in r['picked']} and '김순숙-ff9f' not in r['skipped'], r   # told: done
        assert {p['customer']: p['why'] for p in r['picked']}.get('정은영-6600') == 'waited_again', r   # no DAY_CAP spent (r3 I2)
        # review r3 I2: a kept want picked again costs no DAY_CAP, so another item the customer waits for is still picked
        t4 = t3 + 20000
        mk = {'unit': 'x1', 'sku': 'GXM', 'name': '서울우유 흰우유 1L', 'kind': 'food', 'cost': 2000, 'grade': 'B'}
        tf = {'unit': 'x2', 'sku': 'GYT', 'name': '국산콩 두부 300g', 'kind': 'food', 'cost': 1500, 'grade': 'B'}
        for ask in ('흰우유 1L', '두부 300g'):
            run({'op': 'want', 'customer': '김철수-0001', 'sku': ask, '_inventory': empty, '_catalog': [mk, tf], '_now': t4 - 50}, kit)
        for k, (sk, inv) in enumerate((('GXM', [mk]), ('GXM', [mk]), ('GXM', [mk]), ('GYT', [mk, tf]))):
            tt = t4 + 3600 * (k + 1)
            r = run({'op': 'restocked', 'sku': sk, 'price': 3000, '_inventory': {'units': inv, 'restock': {'open': True, 'opens_at': tt}},
                     '_now': tt}, kit)
            got = {p['customer']: p['why'] for p in r['picked']}.get('김철수-0001') or r['skipped'].get('김철수-0001')
            assert got == ('waited' if k in (0, 3) else 'waited_again'), (k, sk, got, r['skipped'])
        # review r3 M4: asking again after a pick keeps the pick, so the customer is not named in a post a second time
        run({'op': 'want', 'customer': '김철수-0001', 'sku': '흰우유 1L', '_inventory': empty, '_catalog': [mk, tf], '_now': t4 + 20000}, kit)
        r = run({'op': 'restocked', 'sku': 'GXM', 'price': 3000, '_inventory': {'units': [mk], 'restock': {'open': True, 'opens_at': t4 + 21000}},
                 '_now': t4 + 21000}, kit)
        assert {p['customer']: p['why'] for p in r['picked']}.get('김철수-0001') == 'waited_again', r
        # 11/29 22:xx (main): no more name matching at restock. The wait keeps the catalog SKUs its ask is, read when
        # the customer says they will wait; a restock tells it only for one of them (review r4: 달걀 met 감자 5kg(대/계란크기),
        # 볶음밥(…/계란), 반찬(…계란고기완자); 돼지고기 met 족발 shown as 돼지고기150g×4팩)
        t5 = t4 + 100000
        def unit(u, sku, name):
            return {'unit': u, 'sku': sku, 'name': name, 'kind': 'food', 'cost': 3000, 'grade': 'B'}
        potato = unit('y1', 'G5a5a5a5a', '[크기실패없는] 26년 햇 감자 5kg(대/계란크기)')
        rice = unit('y2', 'G6b6b6b6b', '[아워홈] 볶음밥 10팩 골라담기(새우/불고기/김치/치킨/햄/불닭/계란)')
        side = unit('y3', 'G7c7c7c7c', '비비고 4종 반찬(동그랑땡+해물완자+떡갈비+계란고기완자)')
        hock = unit('y4', 'G8d8d8d8d', '[TV홈쇼핑상품] 한국민속촌 한돈 앞다리 순살 족발 150g x 4팩')
        egg40 = unit('y5', 'G02595b69', 'Fresh 한끼해줘 1+등급란 40구 특란')
        pork = unit('y6', 'G97c3d80d', '[으뜸한돈] 국내산 한돈 냉장 찌개용 돼지고기 1kg (500gX2팩)')
        cat5 = [potato, rice, side, hock, egg40, pork, unit('y7', 'G9e9e9e9e', '한계란 난각번호 1번 계란 무항생제 유정란 20구')]
        for who, ask in (('달걀손님-0001', '달걀'), ('돼지손님-0002', '돼지고기'), ('돼지손님-0003', '돼지고기 150g')):
            w = run({'op': 'want', 'customer': who, 'sku': ask, '_inventory': empty, '_catalog': cat5, '_now': t5}, kit)
            assert w['ok'] and (w['restock_skus'] >= 1) is (ask != '돼지고기 150g'), w   # no 돼지고기 150g product: kept as production
        for k, (u, want) in enumerate(((potato, set()), (rice, set()), (side, set()), (hock, set()),
                                       (egg40, {'달걀손님-0001'}), (pork, {'돼지손님-0002'}))):
            tt = t5 + 3600 * (k + 1)
            r = run({'op': 'restocked', 'sku': u['sku'], 'price': 5000, '_inventory': {'units': [u], 'restock': {'open': True, 'opens_at': tt}},
                     '_now': tt}, kit)
            got = {p['customer'] for p in r['picked']} | {c for c in r['skipped'] if c.endswith(('-0001', '-0002', '-0003'))}
            assert got & {'달걀손님-0001', '돼지손님-0002', '돼지손님-0003'} == want, (u['name'], r['picked'], r['skipped'])
        # a wait kept without SKUs (asked before this, or the catalog unreadable) is met as production (5348dc0d)
        w = run({'op': 'want', 'customer': '옛손님-0004', 'sku': '계란', '_inventory': empty, '_catalog': 'unreadable', '_now': t5 + 30000}, kit)
        assert w['ok'] and w['restock_skus'] == 0, w
        r = run({'op': 'restocked', 'sku': potato['sku'], 'price': 5000,
                 '_inventory': {'units': [potato], 'restock': {'open': True, 'opens_at': t5 + 31000}}, '_now': t5 + 31000}, kit)
        assert '옛손님-0004' in {p['customer'] for p in r['picked']}, r          # production's 계란 in 감자 5kg(대/계란크기)
        wsk = run.__globals__['want_skus']
        cat16 = [{'sku': f'G{n:08x}', 'name': name, 'kind': 'food'} for n, name in enumerate((
            '제주남원농협 산지직송 노지감귤 소과 2.5kg (실중량)', '제주남원농협 하우스 감귤 로얄과 2.5kg (실중량)',
            '제주남원농협 하우스 감귤 소과 2.5kg (실중량)', '[으뜸한돈] 국내산 한돈 냉장 찌개용 돼지고기 1kg (500gX2팩)',
            'Fresh 노르웨이산 자반고등어 /1손 (2미) / 대 / 800g 내외', 'Fresh 한끼해줘 1+등급란 40구 특란',
            '[본사공식] 몽베스트 무라벨 생수 2Lx6병(1팩)', '[한미]완전두유 더진한 국산콩 무가당 190ml 16팩',
            '바로먹는 직화 을지로 노가리 28마리 내외 (50g x 2봉)', '[GAP인증]유럽샐러드 모듬쌈채소 1kg (4-8종) 무료배송 당일수확',
            '한계란 난각번호 1번 계란 무항생제 유정란 20구', '고른계란 동물복지 무항생제 유정란 대란 40구(20구*2세트)',
            '[크기실패없는] 26년 햇 감자 5kg(대/계란크기)', '[아워홈] 볶음밥 10팩 골라담기(새우/불고기/김치/치킨/햄/불닭/계란)',
            '비비고 4종 반찬(동그랑땡+해물완자+떡갈비+계란고기완자)', '[TV홈쇼핑상품] 한국민속촌 한돈 앞다리 순살 족발 150g x 4팩',
            '서울우유 흰우유 190ml 18개입', '동서 둥굴레차 50T 60g'))]
        sk = {c['name']: c['sku'] for c in cat16}
        for asked, name, ok in (
                # the 16 asks review r3 caught (shoutout.json), each with the catalog product its restock comes back as
                ('귤 2.5kg', '제주남원농협 산지직송 노지감귤 소과 2.5kg (실중량)', True),
                ('귤 2.5kg', '제주남원농협 하우스 감귤 로얄과 2.5kg (실중량)', True),
                ('귤 2.5kg', '제주남원농협 하우스 감귤 소과 2.5kg (실중량)', True),
                ('냉장 돼지고기', '[으뜸한돈] 국내산 한돈 냉장 찌개용 돼지고기 1kg (500gX2팩)', True),
                ('한돈 찌개용 돼지고기', '[으뜸한돈] 국내산 한돈 냉장 찌개용 돼지고기 1kg (500gX2팩)', True),
                ('노르웨이산 자반고등어 1손(2미) 800g 내외', 'Fresh 노르웨이산 자반고등어 /1손 (2미) / 대 / 800g 내외', True),
                ('달걀', 'Fresh 한끼해줘 1+등급란 40구 특란', True),
                ('몽베스트 무라벨 생수 2L×6병', '[본사공식] 몽베스트 무라벨 생수 2Lx6병(1팩)', True),
                ('무가당 두유 190ml×16팩', '[한미]완전두유 더진한 국산콩 무가당 190ml 16팩', True),
                ('바로먹는 직화 을지로 노가리 50g', '바로먹는 직화 을지로 노가리 28마리 내외 (50g x 2봉)', True),
                ('유럽샐러드 모듬쌈채소 1kg (4-8종) 당일수확', '[GAP인증]유럽샐러드 모듬쌈채소 1kg (4-8종) 무료배송 당일수확', True),
                ('둥굴레차 60g', '동서 둥굴레차 50T 60g', True), ('달걀 20구', '한계란 난각번호 1번 계란 무항생제 유정란 20구', True),
                # review r4: never these
                ('달걀', '[크기실패없는] 26년 햇 감자 5kg(대/계란크기)', False),
                ('달걀', '[아워홈] 볶음밥 10팩 골라담기(새우/불고기/김치/치킨/햄/불닭/계란)', False),
                ('달걀', '비비고 4종 반찬(동그랑땡+해물완자+떡갈비+계란고기완자)', False),
                ('돼지고기', '[TV홈쇼핑상품] 한국민속촌 한돈 앞다리 순살 족발 150g x 4팩', False),
                ('돼지고기 150g', '[TV홈쇼핑상품] 한국민속촌 한돈 앞다리 순살 족발 150g x 4팩', False),
                ('계란 20구', '고른계란 동물복지 무항생제 유정란 대란 40구(20구*2세트)', False),
                ('녹차 60g', '동서 둥굴레차 50T 60g', False), ('흰우유 1L', '서울우유 흰우유 190ml 18개입', False),
                ('귤', '제주남원농협 하우스 감귤 소과 2.5kg (실중량)', True), ('무', '[으뜸한돈] 국내산 한돈 냉장 찌개용 돼지고기 1kg (500gX2팩)', False)):
            assert (sk[name] in wsk(asked, cat16)) is ok, (asked, name, wsk(asked, cat16))
        # the two 우유190ml asks of r3 met another customer's wait text, no product: no SKUs, so kept as production
        assert wsk('우유190ml 소포장', cat16) == [] and wsk('우유190ml×6개 또는 12개', cat16) == []
        assert wsk(sk['동서 둥굴레차 50T 60g'], cat16) == [sk['동서 둥굴레차 50T 60g']] and wsk('세제', cat16) == []
        same = run.__globals__['same_item']                 # production's rule, unchanged
        for asked, name, ok in (('그릭요거트 450g', '후디스 그릭요거트 플레인 450g 2개', False), ('그릭요거트', '후디스 그릭요거트 플레인 450g 2개', True),
                                ('무', '무농약 콩나물 500g', False), ('쌀', '백진주쌀 20kg', True), ('계란', '[크기실패없는] 감자 5kg(대/계란크기)', True)):
            assert same(asked, 'GX', name) is ok, (asked, name)
        # 12/1 contact book: consent, then one unit per consented customer due to buy again; nothing for the others
        for f in ('shoutout.test.json', 'waitlist.test.json'):
            if os.path.exists(f):
                os.remove(f)
        last = t0 - 30 * 3600
        book = {'buys': {n: {'MILK': [[last, 'o-' + n]]} for n in ('가씨', '나씨', '다씨')}}
        assert run({'op': 'consent', 'customer': '가씨', 'answer': 'yes', '_now': t0}, kit)['consent']
        assert run({'op': 'consent', 'customer': '나씨', 'answer': 'yes', '_now': t0}, kit)['consent']
        assert run({'op': 'consent', 'customer': '나씨', 'answer': 'no', '_now': t0}, kit)['opt_out']
        d = run({'op': 'due', '_book': book, '_inventory': empty, '_now': t0}, kit)
        assert [(b['sku'], b['qty']) for b in d['buy']] == [('MILK', 1)], d          # 나씨 stopped, 다씨 never agreed
        r = run({'op': 'bought', 'customer': '다씨', 'sku': 'MILK', 'order': 'o1', '_sales': sales, '_now': t0}, kit)
        assert '좋은 점 하나랑 아쉬운 점' in r['survey_ask'] and '될까요' not in str(r), r
        # 12/09 15:10 Cand2: _http sends Accept-Encoding: gzip, decompresses gzip, keeps plain JSON,
        # handles corrupt gzip / HTTPError safely, and enforces wall-clock deadline so _skus_for falls back to []
        import gzip as _gz, io as _io, time as _tm
        g = run.__globals__
        orig_urlopen = g['urllib'].request.urlopen
        orig_dl = g.get('HTTP_DEADLINE_S')
        live_kit = type('LK', (), {'testing': False, 'name': kit.name, 'token': lambda self, r: 'tok'})()
        seen_hdrs = []
        class _FakeResp:
            def __init__(self, status, raw, headers=None, drip_s=0.0):
                self.status = status
                self._buf = _io.BytesIO(raw)
                self.headers = headers or {}
                self._drip_s = drip_s
            def __enter__(self): return self
            def __exit__(self, *a): return False
            def read1(self, n=-1):
                if self._drip_s:
                    _tm.sleep(self._drip_s)
                return self._buf.read(16 if self._drip_s else n)
            def read(self, n=-1):
                return self.read1(n)
        try:
            g['HTTP_DEADLINE_S'] = 0.08
            gz_body = _gz.compress(b'[{"sku":"G5c96ee78","name":"\xec\x8b\xa4\xed\x81\xb0\xeb\x91\x90\xeb\xb6\x80","kind":"food"}]')
            def _u_gz(req, timeout=None):
                seen_hdrs.append({k.lower(): v for k, v in req.header_items()})
                return _FakeResp(200, gz_body, {'Content-Encoding': 'gzip'})
            g['urllib'].request.urlopen = _u_gz
            st, body = g['_http'](live_kit, 'GET', '/api/catalog')
            assert st == 200 and isinstance(body, list) and body[0]['sku'] == 'G5c96ee78', (st, body)
            assert seen_hdrs and 'gzip' in seen_hdrs[-1].get('accept-encoding', '').lower(), seen_hdrs
            # Plain uncompressed JSON backward compatibility
            g['urllib'].request.urlopen = lambda req, timeout=None: _FakeResp(200, b'{"ok":true}', {})
            assert g['_http'](live_kit, 'GET', '/api/inventory') == (200, {'ok': True})
            # Corrupted gzip bytes return (0, None) cleanly
            g['urllib'].request.urlopen = lambda req, timeout=None: _FakeResp(200, b'\x1f\x8bcorrupt', {'Content-Encoding': 'gzip'})
            assert g['_http'](live_kit, 'GET', '/api/catalog') == (0, None)
            # Slow dripping catalog exceeds HTTP_DEADLINE_S -> (0, None) -> _skus_for falls back to []
            g['urllib'].request.urlopen = lambda req, timeout=None: _FakeResp(200, b'[' + b' ' * 4096 + b']', {}, drip_s=0.03)
            t_start = _tm.monotonic()
            assert g['_skus_for'](live_kit, {}, '실큰두부') == []
            assert _tm.monotonic() - t_start < 0.6
        finally:
            g['urllib'].request.urlopen = orig_urlopen
            if orig_dl is not None:
                g['HTTP_DEADLINE_S'] = orig_dl
        return 'ok'
    finally:
        for f in ('shoutout.test.json', 'waitlist.test.json', 'logs/quotes.test.json', 'logs/survey.test.jsonl'):
            if os.path.exists(f):
                os.remove(f)
