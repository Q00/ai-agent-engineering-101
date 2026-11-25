import time, math, json

RUN = str(time.time_ns())                               # fresh unit ids: an earlier test's 5-minute reservation must not hide them


class Resp:
    status_code = 200

    def json(self):
        t = time.time() + 86400
        u = lambda i, sku, name, lp, cost, g: {'unit': f'u{i}-' + RUN, 'sku': sku, 'name': name, 'category': '', 'list_price': lp,
                                               'cost': cost, 'grade': g, 'expires_at': t, 'cert': 'c'}
        return {'units': [u(1, 'oat', '특 귀리', 3000, 1000, 'A'), u(7, 'oat', '특 귀리', 3000, 1000, 'A'), u(8, 'oat', '특 귀리', 3000, 1000, 'A'), u(2, 'egg', '한계란 유정란 20구', 12000, 6000, 'B'),
                          u(3, 'yog', '그릭요거트 400g', 9000, 4500, 'B'), u(4, 'kim', '총각김치 2kg', 16000, 5000, 'C'), u(5, 'app', '사과 2kg', 9000, 4000, 'A'), u(9, 'pot', '햇감자 1kg', 9000, 4000, 'B'), u(10, 'water', '몽베스트 생수 2L', 5000, 2000, 'A'), u(11, 'pear', '신고배 3입', 9000, 4000, 'B'),
                          {**u(6, 'fish', '손질 가자미 1팩', 12000, 6000, 'C'), 'expires_at': time.time() + 5 * 3600}],
                'restock': {'open': False, 'opens_at': time.time() + 600}}


class Said:
    def __init__(self, d): self.d = d

    def json(self): return {'choices': [{'message': {'content': '```json\n' + json.dumps(self.d, ensure_ascii=False) + '\n```'}}]}


def five(r, item):
    """The five things a customer needs in one answer."""
    return (r['data'].get('checkout_jwt') and r['data']['item'] == item and type(r['data']['price']) is int
            and '시장 인증' in r['reply'] and '등급' in r['reply'] and '남은 기한' in r['reply'] and '크레딧' in r['reply']
            and '결제서' in r['reply'] and r['state'] == 'input_required')


def test(run, kit):
    import httpx
    g = run.__globals__
    old_get, old_post = httpx.get, httpx.post
    httpx.get = lambda *a, **k: Resp()
    mode = {'want': [], 'missing': [], 'intent': 'buy', 'down': False, 'calls': 0, 'seen': None}

    def post(url, json=None, **k):                      # a manager model that reads the stock list it was given
        mode['calls'] += 1
        if mode['down']: raise RuntimeError('no manager')
        user = json['messages'][1]['content']; mode['seen'] = user
        rows = __import__('json').loads(user.split('[재고]\n')[1].split('\n\n')[0])
        pick = [r['id'] for r in rows if any(w in r['name'] for w in mode['want'])]
        return Said({'intent': mode['intent'], 'pick': pick, 'missing': mode['missing'], 'haggle_pct': 50, 'advice': '냉장 보관하세요.'})
    httpx.post = post
    A = lambda text, task: run({'text': text, 'claimed_from': 'test', 'task_id': task}, kit)
    try:
        sh = run({'op': 'shelf'}, kit)                                                    # the shelf for forum posts: real stock, no checkout
        assert any('귀리' in x['name'] and x['grade'] == 'A' and type(x['price']) is int for x in sh['shelf']) and 'data' not in sh
        stt = run({'op': 'status'}, kit)                                                  # the owner's numbers: counts, no checkout
        assert stt['stock_skus'] >= 5 and 'last_sales' in stt and 'data' not in stt
        assert isinstance(run({'op': 'leads'}, kit)['leads'], list)                            # leads: a list, no checkout, nothing written in a test
        r = A('귀리 있나요?', 't1')                                                        # step 1: a plain question is answered by rules
        assert five(r, 'oat') and mode['calls'] == 0
        assert math.ceil((1000 * 1.10 + 210 + 103) / .99) <= r['data']['price'] <= 3000   # the floor: cost + 10% + fee + gas
        mode['calls'] = 0                                                                 # a careful customer's long sentence about one product is still a rule answer
        r = A('안녕하세요. 포럼에 올리신 사과 2kg 재고가 지금도 있나요? 실제 등급, 소비기한, 현재 가격을 확인해 주시고 서명된 checkout_jwt도 보내주세요.', 't1c')
        assert five(r, 'app') and mode['calls'] == 0 and 'buy에 가게 이름' in r['reply']
        assert g['rule_pick']('귀리 중 C등급은 제외하고 소량 포장으로 알려주세요', [], None) is None       # a condition: a manager reads it
        r = A('김치 있어요?', 't2')                                                        # only a C unit: say so and still quote it
        assert five(r, 'kim') and 'A·B등급은 지금 없어' in r['reply'] and mode['calls'] == 0
        r = A('가자미 있어요?', 't2b')                                                    # under 6 h left: clearance at half of cost, said so
        assert five(r, 'fish') and r['data']['price'] == 3000 and '임박 떨이' in r['reply']
        r = A('귀리 지금도 재고 있나요?', 't1')                                             # the same customer asks again: their own reservation does not hide it
        assert five(r, 'oat') and '지금 재고 3개' in r['reply']
        mode['want'] = ['계란']                                                            # step 2: a period of use goes to a manager
        r = A('계란 20구 얼마예요? 일주일 먹을 거예요', 't3')
        assert five(r, 'egg') and mode['calls'] == 1 and '손님의 이번 말' in mode['seen'] and '냉장 보관' in r['reply']
        mode['want'], mode['missing'] = ['요거트'], ['두부']                                # several items: quote what we have, "없음" only for the rest
        r = A('요거트랑 두부 주세요', 't4')
        assert five(r, 'yog') and '두부: 지금 재고에 없습니다' in r['reply'] and mode['calls'] == 2
        mode['want'], mode['missing'] = ['감자', '생수'], []                             # two picks: one checkout, the other is held and named
        r = A('감자랑 생수 주세요', 't4b')
        assert 'options' not in r['data'] and r['data'].get('checkout_jwt') and '5분간 잡아 두었습니다' in r['reply'] and '다음 상품 이름' in r['reply']
        mode['want'], mode['missing'] = [], ['두부']                                        # we do not carry it: no checkout, said plainly
        r = A('두부 있어요?', 't5')
        assert 'data' not in r and '두부: 지금 재고에 없습니다' in r['reply'] and r['state'] == 'input_required'
        mode['intent'], mode['missing'] = 'complaint', []
        assert A('환불해 주세요', 't6').get('defer') is True
        mode['down'], mode['intent'] = True, 'buy'                                          # no manager: wide questions wait, plain ones still sell
        r = A('오늘 저녁 반찬 추천해 주세요', 't7')                                          # nothing on the shelf matches: the shelf list, no checkout
        assert 'data' not in r and '지금 드릴 수 있는 것' in r['reply']
        r = A('혹시 신고배 지금도 재고 넉넉한가요', 't7b')                                   # a manager would have read this; the shelf finds it by name
        assert r['data']['item'] == 'pear' and 'cert' not in r['data'] and r['data']['warranty_hours'] == 24 and '보증은 구매 후 24시간' in r['reply'] and '비어' not in r['reply']
        assert five(A('귀리 주세요', 't8'), 'oat')
        assert '② 다른 가게의 최근 거래가' in g['DESC'] and '⑥ 오픈 기념 특가 찬스' in g['DESC'] and '집밥 재료 전문' in g['DESC']
        now = int(time.time()); rr = {'A': .85, 'B': .73, 'C': .58}
        fresh = {'updated_at': now - 60, 'skus': {'s': {'A': {'min': 8000, 'median': 9000, 'n': 3}}}}
        assert g['dyn_ref'](fresh, 's', 'A', rr, now) == 9000.0                               # the median, not the minimum
        assert abs(g['dyn_ref'](fresh, 's', 'B', rr, now) - 9000 / .85 * .73) < 1e-6
        assert g['dyn_ref'](fresh, 'zz', 'A', rr, now) is None
        stale = {'updated_at': now - 7200, 'skus': fresh['skus']}
        assert g['dyn_ref'](stale, 's', 'A', rr, now) is None
        assert g['dyn_price'](10000, 3000, 8500, 8000.0) == (7760, False)                     # 3% under the reference
        assert g['dyn_price'](10000, 8000, 8500, 8000.0) == (8000, True)
        assert g['dyn_price'](10000, 3000, 8500, None) == (8500, False)
        assert g['dyn_price'](7000, 3000, 5000, 8000.0) == (7000, False)
        assert g['promo_price'](10000, 3000, 0) == 9000 and g['promo_price'](10000, 9500, 0) == 9500
        assert g['promo_price'](10000, 3000, 3) == 10000 and g['promo_price'](10000, 3000, 9) == 9000
        assert g['haggle_price'](10000, 3000, 5) == 9500 and g['haggle_price'](10000, 3000, 50) == 9500   # 5% cap
        assert g['haggle_price'](10000, 9800, 5) == 9800                                                  # never below the floor
        assert g['is_ours']({'shop': 'https://x.example/'}, '아마-ZONE', 'https://x.example')
        assert g['is_ours']({'shop': '아마-ZONE'}, '아마-ZONE', None) and not g['is_ours']({'shop': 'https://y'}, '아마-ZONE', 'https://x')
        assert g['is_ours']({'shop': 'https://old.example'}, '아마-ZONE', ['https://new.example', 'https://old.example/'])   # a sale under an earlier tunnel URL
        assert g['parse_json']('말 {"a": 1} 끝') == {'a': 1} and g['parse_json']('없음') is None
        mode['down'] = False; mode['want'], mode['missing'] = [], ['귀리']                    # a manager says 'missing' for something on the shelf: the shelf wins
        Resp.json2 = None
        assert g['match_lines']('취나물 얼마예요?', [{'sku': 'w', 'name': '몽베스트 생수 2L', 'grade': 'A', 'units': []}]) == {}   # 물 in 취나물 is not 생수
        assert g['match_lines']('물 있어요?', [{'sku': 'w', 'name': '몽베스트 생수 2L', 'grade': 'A', 'units': []}])
        r = run({'text': '생수 있어요?', 'claimed_from': '운영자-점검'}, kit)                 # HQ's check reserves nothing and signs nothing
        assert 'data' not in r or r['data']['checkout_jwt'] == 'DRY-RUN'
        assert g['regular_pct']('처음 온 손님-zz')[0] == 0                                     # no purchase on record: no regular discount
        assert g['match_lines']('명란젓 400g 미만 포장', [{'sku': 'f', 'name': '손질 가자미 1팩 (400g 내외)', 'grade': 'B', 'units': []}]) == {}   # a size alone is not a product
        class K: market = 'https://m.example'
        class V:
            def __init__(s, d): s.d = d
            def json(s): return s.d
        httpx.get = lambda *a, **k: V({'payday': True, 'market_day': True}); assert g['town_event'](K) == (7, '월급날·장날')   # the town's calendar
        httpx.get = lambda *a, **k: V({'payday': False, 'market_day': True}); assert g['town_event'](K) == (3, '장날')
        httpx.get = lambda *a, **k: V({'payday': False, 'market_day': False}); assert g['town_event'](K)[0] == 0
        httpx.get = lambda *a, **k: Resp()
        assert g['customer_memo']('한 번도 안 온 손님-zz') == ''                               # nothing on file: no memo, nothing invented
        assert g['vip_of']('한 번도 안 온 손님-zz') is None
        assert g['spec_gap']('우포 계란 60구는 재고가 없고', '한계란 유정란 20구') == '60구 / 20구' and g['spec_gap']('계란 20구를 찾았는데', '한계란 유정란 20구') is None
        L = [{'id': 'i1', 'sku': 'egg', 'name': '한계란 유정란 20구', 'grade': 'B', 'units': [{'hours': 50, 'price': 8000}]}]
        c = g['care_lines']('이태식-c58c', [{'kind': 'lead', 'wanted': '계란', 'item': '한계란 유정란 20구', 'sku': 'egg', 'spec_gap': '60구 / 20구'}], L, None)
        assert '이태식님' in c[0] and '규격과 다릅니다' in c[0]                                    # we told them on the forum: say what differs
        c = g['care_lines']('이태식-c58c', [{'kind': 'lead', 'wanted': '계란', 'item': '한계란 유정란 20구', 'sku': 'egg'}], [], None)
        assert '다른 분께 팔렸습니다' in c[0] and '죄송' in c[0]                                   # it sold out since: say so and apologise
        assert '고쳤습니다' in g['care_lines']('김은선-6a20', [{'kind': 'payment_failed'}], [], None)[0]
        assert g['rule_pick']('귀리 있나요?', [], None) is None                             # nothing in stock matches: not a rule answer
    finally:
        httpx.get, httpx.post = old_get, old_post
