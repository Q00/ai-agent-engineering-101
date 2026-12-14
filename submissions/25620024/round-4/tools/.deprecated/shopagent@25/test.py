import time, math, json

RUN = str(time.time_ns())                               # fresh unit ids: an earlier test's 5-minute reservation must not hide them


class Resp:
    status_code = 200

    def json(self):
        t = time.time() + 86400
        return {'units': [
            {'unit': 'u1-' + RUN, 'sku': 'oat', 'name': '특 귀리', 'category': '곡물', 'list_price': 1000, 'cost': 500, 'grade': 'A', 'expires_at': t, 'cert': 'c'},
            {'unit': 'u2-' + RUN, 'sku': 'egg', 'name': '한계란 유정란 20구', 'category': '계란', 'list_price': 12000, 'cost': 6000, 'grade': 'B', 'expires_at': t, 'cert': 'c'},
            {'unit': 'u3-' + RUN, 'sku': 'yog', 'name': '그릭요거트 400g', 'category': '요거트', 'list_price': 9000, 'cost': 4500, 'grade': 'B', 'expires_at': t, 'cert': 'c'},
            {'unit': 'u4-' + RUN, 'sku': 'oat', 'name': '특 귀리', 'category': '곡물', 'list_price': 1000, 'cost': 500, 'grade': 'A', 'expires_at': t, 'cert': 'c'},
            {'unit': 'u5-' + RUN, 'sku': 'egg', 'name': '한계란 유정란 20구', 'category': '계란', 'list_price': 12000, 'cost': 6000, 'grade': 'B', 'expires_at': t, 'cert': 'c'},
            {'unit': 'u6-' + RUN, 'sku': 'yog', 'name': '그릭요거트 400g', 'category': '요거트', 'list_price': 9000, 'cost': 4500, 'grade': 'B', 'expires_at': t, 'cert': 'c'}]}


class Said:
    def __init__(self, d): self.d = d

    def json(self): return {'choices': [{'message': {'content': '```json\n' + json.dumps(self.d, ensure_ascii=False) + '\n```'}}]}


def test(run, kit):
    import httpx
    g = run.__globals__
    old_get, old_post = httpx.get, httpx.post
    httpx.get = lambda *a, **k: Resp()
    mode = {'want': '귀리', 'intent': 'buy', 'down': False, 'seen': None}

    def post(url, json=None, **k):                      # a manager model that reads the stock list it was given
        if mode['down']: raise RuntimeError('no clerk')
        user = json['messages'][1]['content']; mode['seen'] = user
        rows = __import__('json').loads(user.split('[재고]\n')[1].split('\n\n')[0])
        pick = [r['id'] for r in rows if mode['want'] in r['name']] or ['i999']
        return Said({'intent': mode['intent'], 'reply': '네, 준비해 드리겠습니다.', 'pick': pick, 'haggle_pct': 50})
    httpx.post = post
    try:
        sh = run({'op': 'shelf'}, kit)                                                    # the shelf for forum posts: real stock, no checkout
        assert any('귀리' in x['name'] and x['grade'] == 'A' and type(x['price']) is int for x in sh['shelf']) and 'data' not in sh
        r = run({'text': '귀리 있나요?', 'claimed_from': 'test', 'task_id': 't1'}, kit)
        assert r.get('state') == 'input_required' and r['data'].get('checkout_jwt')      # the talk stays open after a quote
        assert math.ceil((500 * 1.05 + 210) / .99) <= r['data']['price'] <= 1000 and type(r['data']['price']) is int
        assert '시장 인증 등급은 A' in r['reply'] and '남은 유통기한' in r['reply'] and r['data']['item'] == 'oat'
        assert '손님의 이번 말' in mode['seen'] and '귀리 있나요?' in mode['seen']             # the model got the customer's words
        import base64
        pl = json.loads(base64.urlsafe_b64decode(r['data']['checkout_jwt'].split('.')[1] + '=='))
        assert 'cert' not in pl and 'warranty_hours' not in pl and pl['item'] == 'oat'    # a short JWT
        assert 'options' not in r['data'] and "가게 이름 '아마-ZONE'만" in r['reply']       # one checkout; pay by the shop's name
        mode['want'] = ''                                                                # the clerk picks all three
        r = run({'text': '장 좀 보려고요. 귀리랑 계란이랑 요거트 주세요', 'claimed_from': 'test', 'task_id': 't9'}, kit)
        assert r['data'].get('checkout_jwt') and 'options' not in r['data'] and r['reply'].count('가격 ') == 1
        assert '결제를 마치신 뒤' in r['reply']
        mode['want'], mode['intent'] = '요거트', 'complaint'                              # a refused checkout
        r = run({'text': '결제창이 이 가게 지갑 서명이 아니라며 거절됐어요. 요거트요.', 'claimed_from': 'test', 'task_id': 't8'}, kit)
        assert r.get('defer') is not True and r['data'].get('checkout_jwt') and '[참고]' in mode['seen']
        mode['intent'] = 'buy'
        mode['want'] = '계란'                                                              # eggs are answered with eggs
        r = run({'text': '계란 20구 얼마예요? 일주일 먹을 거예요', 'claimed_from': 'test', 'task_id': 't2'}, kit)
        assert r['data']['item'] == 'egg' and '한계란' in r['reply']
        mode['want'] = '두부'                                                              # a pick that is not in stock gives no checkout
        r = run({'text': '두부 있어요?', 'claimed_from': 'test', 'task_id': 't3'}, kit)
        assert 'data' not in r and r['state'] == 'input_required' and r['reply']
        mode['intent'] = 'complaint'
        assert run({'text': '환불해 주세요', 'claimed_from': 'test'}, kit).get('defer') is True
        mode['down'] = True                                                               # no model: no keyword answer, no checkout
        r = run({'text': '귀리', 'claimed_from': 'test'}, kit)
        assert 'data' not in r and r['state'] == 'input_required' and '다시 말씀' in r['reply']
        assert '② 다른 가게의 최근 거래가' in g['DESC'] and '⑥ 오픈 기념 특가 찬스' in g['DESC'] and '집밥 재료 전문' in g['DESC']
        now = int(time.time()); rr = {'A': .85, 'B': .73, 'C': .58}
        fresh = {'updated_at': now - 60, 'skus': {'s': {'A': {'min': 8000, 'median': 9000, 'n': 3}}}}
        assert g['dyn_ref'](fresh, 's', 'A', rr, now) == 8000.0
        assert abs(g['dyn_ref'](fresh, 's', 'B', rr, now) - 8000 / .85 * .73) < 1e-6
        assert g['dyn_ref'](fresh, 'zz', 'A', rr, now) is None
        stale = {'updated_at': now - 7200, 'skus': fresh['skus']}
        assert g['dyn_ref'](stale, 's', 'A', rr, now) is None
        assert g['dyn_price'](10000, 3000, 8500, 8000.0) == (7920, False)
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
    finally:
        httpx.get, httpx.post = old_get, old_post
