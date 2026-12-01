import sys, types

def test(run, kit):
    p=types.ModuleType('shop'); pres=types.ModuleType('shop.presence')
    def availability_reply(body,text,now):
        assert body['round']==4 and body['units'][0]['sku']=='G3314c8d9'
        return {'reply':'재고 및 가격을 확인했습니다.','state':'completed'}
    pres.availability_reply=availability_reply; p.presence=pres
    sys.modules['shop']=p; sys.modules['shop.presence']=pres
    class K:
        testing=True
        def token(self,r): return 'test'
    assert run({'text':'G3314c8d9 가격이 얼마인가요?','data':{}},K())['state']=='completed'
    assert run({'text':'등급과 유통기한을 알려주세요','data':{}},K())['state']=='completed'
    assert run({'text':'이 상품 구매할게요','data':{}},K())=={'defer':True}
    assert run({'text':'가격 할인 가능해요?','data':{}},K())=={'defer':True}
    assert run({'text':'환불 주문번호 ABC123 확인해주세요','data':{}},K())=={'defer':True}
    assert run({'text':'환불 정책이 궁금해요','data':{}},K())['state']=='completed'
