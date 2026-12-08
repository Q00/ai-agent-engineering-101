def test(run,kit):
    d=run.__globals__['_dispatch']
    class Core:
        def __init__(self):self.calls=[];self.swap=False
        def answer(self,a,k):
            t=a['text'];self.calls.append(t)
            if t=='김치 구매':return {'state':'completed','data':{'test':True}}
            for op in ('sign','sign_jwt','pay'):
                try:getattr(k,op)
                except RuntimeError:pass
                else:raise AssertionError(op)
            g='C' if 'C등급' in t else 'B'
            s='G08f8a849' if '새청무 쌀 5kg' in t else 'G02595b69' if t.startswith('G02595b69') else 'G159be1f8' if t.startswith('G159be1f8') else 'G3c4127d8'
            if self.swap and g=='C':s='G3c4127d8'
            return {'reply':f'재고 | SKU {s} | 가격 9450크레딧 | 등급 {g} | 소비기한 12월 8일','state':'input_required'}
    c=Core()
    def ask(t):
        r=d({'text':t},kit,c);assert r['state']=='input_required' and 'data' not in r;return r['reply']
    t='독도사랑 새청무 쌀 5kg B등급과 C등급 각각 실제 가격과 소비기한만 알려 주세요.'
    assert ask(t).count('G08f8a849')==2
    c.swap=True;assert 'G3c4127d8' not in ask(t);c.swap=False
    r=ask('다리아상회 재고 정보만 확인 부탁드려요. 새청무 쌀 5kg B등급, 백미 2kg C등급 각각 가격')
    assert 'G08f8a849' in r and 'G3c4127d8' in r and '다리아' not in c.calls[-2]
    t='정보 조회만 합니다. 구매하지 않으며 결제서는 발급하지 말아 주세요. 구매 전 정보만 확인할게요. G159be1f8 취나물 C등급과 G02595b69 40구 특란 C등급 각각 가격과 소비기한을 알려주세요.'
    r=ask(t);assert 'SKU G159be1f8' in r and 'SKU G02595b69' in r and c.calls[-2].startswith('G159be1f8 C등급')
    c.swap=True;assert 'SKU G3c4127d8' not in ask(t);c.swap=False
    n=len(c.calls);ask('새청무 B등급과 C등급 각각 9000크레딧 이하');assert len(c.calls)==n
    assert d({'text':'김치 구매'},kit,c)['state']=='completed'
    return {'ok':True}
