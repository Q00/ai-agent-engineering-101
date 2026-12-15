import time, datetime

def test(run, kit):
    now = int(time.time())
    def food(sku, name, cost=1000, lp=10000, hrs=48):
        return {'sku': sku, 'name': name, 'kind': 'food', 'cost': cost, 'list_price': lp, 'grade': 'B', 'supplied_at': now, 'expires_at': now + hrs * 3600}
    def goods(sku, name, lp, grade):
        return {'sku': sku, 'name': name, 'kind': 'goods', 'cost': 1, 'list_price': lp, 'grade': grade, 'supplied_at': now, 'expires_at': None}
    sofa = goods('G00327e80', '[다우닝] 플라나 베이직 4인 전체 천연가죽 소파', 2246800, 'A')
    cn = '지나송 마리엔 웨딩스타일 이중암막커튼 특대형(540×230cm)'
    cur = [goods('G000f6cda', cn, 136900, x) for x in ('A', 'B', 'A')]
    foods = [food('Gab7c8b3d', '유정란'), food('Gx1', '[산지] 26년 햇 국내산 감자 3kg 특품'), food('Gx2', '천연암반수로 키운 꼬불이 콩나물 1kg', hrs=10)]
    foods += [food('Gy%d' % i, '아주 긴 이름의 시험용 식품 %d' % i) for i in range(8)]
    def go(us, **a):
        a.update(test_units=us)
        a.setdefault('test_prices', {})
        a.setdefault('test_tuning', {})
        a.setdefault('test_turn', 0)
        r = run(a, kit)
        assert r['ok'], r
        assert len(r['text']) <= 240
        assert all(p >= f for p, f in r['prices'])
        return r
    head = '[kcwarni-mart] 소파 다우닝 4인 천연가죽(등급 A, 정가 2,246,800) 100,000 · 암막커튼 540x230cm(등급 A/B, 3개) 35,000, 값 제안 환영 / '
    for t in range(12):
        r = go(foods + [sofa] + cur, test_turn=t)
        assert r['text'].startswith(head) and r['text'].endswith(' 물건 이름만 보내세요')
        assert r['skus'][0] == 'Gx2'
    # 가장 급한 둘이 번갈아 맨 앞에 나온다
    many = foods + [food('Gu1', '자반고등어', hrs=12), food('Gu2', '목살', hrs=15), food('Gu3', '시금치', hrs=16), food('Gu4', '쌈채소', hrs=17)]
    plan = {'Gab7c8b3d': 3, 'Gu3': 2, 'Gu4': 2}
    seen = []
    for t in range(12):
        r = go(many + [sofa] + cur, test_turn=t, test_plan=plan)
        assert len(r['skus']) == len(set(r['skus'])) >= 2
        seen.append(r['skus'][0])
    assert seen == ['Gx2', 'Gu1'] * 6
    # 등급과 정가는 재고를 따른다
    s2 = dict(sofa, grade='B', list_price=2000000)
    assert '(등급 B, 정가 2,000,000) 100,000' in go(foods + [s2])['text']
    t = go(foods + cur)['text']
    assert '소파' not in t and t.startswith('[kcwarni-mart] 암막커튼')
    t = go(foods + [sofa])['text']
    assert '커튼' not in t and t.startswith('[kcwarni-mart] 소파')
    t = go(foods)['text']
    assert '소파' not in t and '커튼' not in t and '값 제안' not in t and t.endswith(' 물건 이름만 보내세요')
    # 소파·커튼만 쓰는 글
    r = go(foods + [sofa] + cur, test_goods=True)
    assert r['mode'] == 'goods'
    for w in ('다우닝 플라나 베이직 4인 전체 천연가죽 소파', cn, '정가 2,246,800', '정가 136,900', '등급 A/B, 3개', '100,000', '35,000', '원하는 값을 보내 주시면 바로 답합니다'):
        assert w in r['text'], w
    # 이름, 임박, 날짜
    t = go([foods[1]])['text']
    assert '26년' not in t and '국내산 감자 3kg' in t
    d = datetime.datetime.fromtimestamp(now + 48 * 3600, datetime.timezone(datetime.timedelta(hours=9)))
    assert '%d/%d %02d시' % (d.month, d.day, d.hour) in t
    t = go([foods[2]])['text']
    assert '임박 ' in t and '오늘 ' not in t
    # 품목별 배율
    egg = [food('Gab7c8b3d', '유정란')]
    pr = {'Gab7c8b3d': 20000, 'Gx1': 20000}
    tun = {'price_factor': 1.0, 'sku_factor': {'Gab7c8b3d': 0.92}}
    assert go(egg, test_prices=pr, test_tuning=tun)['prices'][0][0] in (18400, 18401)
    assert go([foods[1]], test_prices=pr, test_tuning=tun)['prices'][0][0] == 20000
    lowf = {'sku_factor': {'Gab7c8b3d': 0.1}}
    assert go(egg, test_prices=pr, test_tuning=lowf)['prices'][0][0] in (18000, 18001)
    r = go([food('Gab7c8b3d', '유정란', cost=20000)], test_prices=pr, test_tuning=tun)
    assert r['prices'][0][0] == r['prices'][0][1] >= 22000
    # 금지어는 거절
    bad = run({'test_units': [food('Gz', '최고 감자')], 'test_prices': {}, 'test_tuning': {}}, kit)
    assert bad['ok'] is False
    return True
