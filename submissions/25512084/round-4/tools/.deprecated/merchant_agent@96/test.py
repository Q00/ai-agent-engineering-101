def test(run,kit):
    dispatch=run.__globals__['_dispatch']
    class Core:
        calls=[]
        swap=False
        def answer(self,a,k):
            t=a['text']; self.calls.append(t)
            if t=='김치 구매':return {'state':'completed','data':{'test':True}}
            assert not hasattr(k,'pay') if False else True
            for op in ('sign','sign_jwt','pay'):
                try:getattr(k,op)
                except RuntimeError:pass
                else:raise AssertionError(op)
            g='C' if 'C등급' in t else 'B'
            s='G08f8a849' if '새청무 쌀 5kg' in t and not (g=='C' and self.swap) else 'G3c4127d8'
            return {'reply':f'재고 | SKU {s} | 가격 9450크레딧 | 등급 {g} | 소비기한 12월 8일','state':'input_required'}
    c=Core()
    a={'text':'독도사랑 새청무 쌀 5kg B등급과 C등급 각각 실제 가격과 소비기한만 알려 주세요. 결제서는 필요 없습니다.'}
    r=dispatch(a,kit,c); assert r['reply'].count('G08f8a849')==2 and '등급 C' in r['reply'] and r['state']=='input_required' and 'data' not in r
    assert all('새청무 쌀 5kg' in t for t in c.calls)
    c.swap=True; r=dispatch(a,kit,c); assert 'G3c4127d8' not in r['reply'] and '같은 상품' in r['reply']; c.swap=False
    r=dispatch({'text':'다리아상회 재고 정보만 확인 부탁드려요. 새청무 쌀 5kg B등급, 백미 2kg C등급 각각 가격'},kit,c)
    assert 'G08f8a849' in r['reply'] and 'G3c4127d8' in r['reply'] and '다리아' not in c.calls[-2]
    n=len(c.calls); r=dispatch({'text':'새청무 B등급과 C등급 각각 9000크레딧 이하'},kit,c); assert len(c.calls)==n and 'data' not in r
    assert dispatch({'text':'김치 구매'},kit,c)['state']=='completed'
    return {'ok':True}
