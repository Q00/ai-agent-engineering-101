import sys, types

def test(run, kit):
    p=types.ModuleType('shop'); pres=types.ModuleType('shop.presence')
    def availability_reply(body,text,now):
        assert body['round']==4 and len(body['units'])==1 and body['units'][0]['grade']=='B'
        return {'reply':'B등급 상품 1개가 있습니다.','state':'completed'}
    pres.availability_reply=availability_reply; p.presence=pres
    sys.modules['shop']=p; sys.modules['shop.presence']=pres
    class K:
        testing=True
        def token(self,r): return 'test'
    out=run({'text':'G3314 1개 재고 있나요?','data':{}},K())
    assert out['state']=='completed'
    out=run({'text':'등급과 유통기한을 알려주세요','data':{}},K())
    assert out['state']=='input_required'