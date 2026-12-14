import time, json

RUN = str(time.time_ns())                                # fresh unit ids: an earlier test's reservation must not hide them


class Resp:
    status_code = 200

    def json(self):
        t = time.time() + 86400
        u = lambda i, sku, name, g: {'unit': f'u{i}-' + RUN, 'sku': sku, 'name': name, 'list_price': 12000, 'cost': 5000, 'grade': g, 'expires_at': t, 'cert': 'c'}
        return {'units': [u(1, 'oat', '특 귀리', 'A'), u(2, 'egg', '한계란 유정란 20구', 'B'), u(3, 'kim', '총각김치 2kg', 'C'), u(4, 'app', '사과 2kg', 'A'), u(5, 'wat', '몽베스트 생수 2L', 'A')],
                'restock': {'opens_at': time.time() + 600}}


class Said:
    def __init__(self, d): self.d = d

    def json(self): return {'choices': [{'message': {'content': json.dumps(self.d, ensure_ascii=False)}}]}


def test(run, kit):
    import httpx
    old_get, old_post = httpx.get, httpx.post
    httpx.get = lambda *a, **k: Resp()
    m = {'want': [], 'missing': [], 'intent': 'buy', 'down': False, 'calls': 0}

    def post(url, json=None, **k):                       # a manager model that reads the stock list it was given
        m['calls'] += 1
        if m['down']: raise RuntimeError('no manager')
        rows = __import__('json').loads(json['messages'][1]['content'].split('[재고]\n')[1].split('\n\n')[0])
        return Said({'intent': m['intent'], 'pick': [r['id'] for r in rows if any(w in r['name'] for w in m['want'])], 'missing': m['missing'], 'advice': '냉장 보관하세요.'})
    httpx.post = post
    A = lambda text, task: run({'text': text, 'claimed_from': 'test', 'task_id': task}, kit)
    five = lambda r, item: (r['data'].get('checkout_jwt') and r['data']['item'] == item and type(r['data']['price']) is int and r['state'] == 'completed'
                            and all(w in r['reply'] for w in ('시장 인증', '등급', '남은 기한', '크레딧', '결제서')))
    try:
        assert run({'op': 'shelf'}, kit)['post'].startswith('아마-ZONE')                    # an op, no checkout
        assert five(A('귀리 있나요?', 't1'), 'oat') and m['calls'] == 0                      # rules answer a plain question
        r = A('김치 있어요?', 't2')
        assert five(r, 'kim') and 'A·B등급은 지금 없어' in r['reply']                        # only a C unit: say so, still quote
        m['want'] = ['계란']
        r = A('계란 20구 얼마예요? 일주일 먹을 거예요', 't3')                               # a period of use: a manager reads it
        assert five(r, 'egg') and m['calls'] == 1 and '냉장 보관' in r['reply']
        m['want'], m['missing'] = [], ['두부']
        r = A('두부 있어요? 예산은 5천입니다', 't4')                                         # not carried: said plainly, the talk stays open
        assert 'data' not in r and '두부: 지금 재고에 없습니다' in r['reply'] and r['state'] == 'input_required'
        m['intent'], m['missing'] = 'complaint', []
        assert A('환불해 주세요', 't5').get('defer') is True
        m['down'], m['intent'] = True, 'buy'
        assert five(A('혹시 사과 지금도 재고 넉넉한가요', 't6'), 'app')                       # no manager: the shelf finds it by name
        r = run({'text': '생수 있어요?', 'claimed_from': '운영자-점검'}, kit)                 # HQ's check: nothing reserved or signed
        assert r['data']['checkout_jwt'] == 'DRY-RUN'
    finally:
        httpx.get, httpx.post = old_get, old_post
