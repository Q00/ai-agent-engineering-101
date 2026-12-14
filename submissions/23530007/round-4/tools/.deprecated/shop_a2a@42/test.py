def test(run, kit):
    g = run.__globals__
    assert g['is_pf']('결제서 서명이 거절됐어요') and not g['is_pf']('쌀 있나요?')
    p = g['pm_price'](10000, 5000, 0.03, 1.02)
    assert p and p < 10000 and p - p // 100 - 210 >= 5100
    assert g['pm_price'](6000, 5700, 0.03, 1.02) is None
    assert g['pm_prom']('nobody-xyz') == []
    import json, base64
    def b(x): return base64.urlsafe_b64encode(json.dumps(x).encode()).decode().rstrip('=')
    jw = 'h.' + b({'price': 9000, 'unit': 'u1'}) + '.s'
    assert g['pm_dec'](jw)['price'] == 9000
    class K:
        testing = True
        def sign_jwt(self, p, role): return 'h.' + b(p) + '.s'
    g['pm_cost'] = lambda u: 4000.0
    r = {'reply': '쌀 A등급 9,000원', 'data': {'checkout_jwt': jw, 'sku': 'S1', 'grade': 'A', 'price': 9000}, 'state': 'completed'}
    out = g['pm_apply'](r, [{'word': '쌀', 'sku': 'S1', 'can': True}], K(), {'text': 'x'}, 'w')
    assert out['reply'].startswith('기다리게 해서 죄송합니다') and out['data']['price'] < 9000
    out2 = g['pm_apply']({'reply': '없어요'}, [{'word': '우유', 'sku': None, 'can': False}], K(), {}, 'w')
    assert out2['reply'].startswith('약속드린 우유를 아직')