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
            and '결제서' in r['reply'] and r['state'] == 'completed')   # a quote closes the task: the next message is a new one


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
        assert g['DESC'] and callable(g['quote']) and callable(g['match_lines'])                # the six tools are loaded into this one
    finally:
        httpx.get, httpx.post = old_get, old_post
