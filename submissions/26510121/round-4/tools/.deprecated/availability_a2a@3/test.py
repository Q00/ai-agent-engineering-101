import sys, types

def test(run, kit):
    p = types.ModuleType('shop'); pres = types.ModuleType('shop.presence')
    def availability_reply(body, text, now):
        assert body['round'] == 4 and len(body['units']) == 1
        u = body['units'][0]
        assert u['sku'] == 'G3314c8d9' and u['grade'] == 'B'
        assert isinstance(u['expires_at'], int)
        return {'reply':'B등급 상품 1개가 있습니다.','state':'completed'}
    pres.availability_reply = availability_reply; p.presence = pres
    sys.modules['shop'] = p; sys.modules['shop.presence'] = pres
    class K:
        testing = True
        def token(self, r): return 'test'
    out = run({'text':'G3314c8d9 1개 재고 있나요?','data':{}}, K())
    assert out['state'] == 'completed'
    out = run({'text':'등급과 유통기한을 알려주세요','data':{}}, K())
    assert out['state'] == 'completed'
    out = run({'text':'이 상품 구매할게요','data':{}}, K())
    assert out == {'defer': True}
    out = run({'text':'가격 협상하고 싶어요','data':{}}, K())
    assert out == {'defer': True}
