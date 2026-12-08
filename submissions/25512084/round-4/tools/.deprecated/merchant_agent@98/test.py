def test(run, kit):
    g=run.__globals__; dispatch=g['_dispatch']; ask=g['_ASK']
    class Core:
        def __init__(self):self.calls=[];self.swap=False;self.signed=0
        def answer(self,a,k):
            self.calls.append(a)
            if a.get('task_id')=='single':
                assert k is kit
                return {'state':'completed','data':{'checkout_jwt':'fixture'}}
            for x in ('sign','sign_jwt','pay'):
                try:getattr(k,x)
                except RuntimeError:continue
                raise AssertionError(x+' callable')
            s=g['_SKU'].search(a['text']); grade=g['_GRADE'].search(a['text']); sku=s[0] if s else 'G02f9f99c'; label=grade[1] if grade else 'B'
            if self.swap and sku=='G0746760c':sku='G02f9f99c'
            return {'reply':'상품 | SKU '+sku+' | 등급 '+label+' | 4,000 크레딧 | 소비기한 12/8','state':'input_required'}
    c=Core(); q='G02f9f99c 한상궁 총각김치 2kg B등급과 G0746760c 동서 둥굴레차 50T C등급의 현재 판매가 및 소비기한 각각 알려 주세요'
    r=dispatch({'text':q},kit,c)
    assert 'SKU G02f9f99c | 등급 B' in r['reply'] and 'SKU G0746760c | 등급 C' in r['reply'] and not r.get('data') and len(c.calls)==2
    c.swap=True
    r=dispatch({'text':q},kit,c)
    assert 'SKU G02f9f99c | 등급 B' in r['reply'] and 'G0746760c C등급: 요청 조건의 재고를 확인하지 못했습니다.' in r['reply'] and '등급 C |' not in r['reply']
    for bad in (q.replace(' C등급',''),q.replace(' B등급',' B등급 또는 A등급'),q.replace('G0746760c','G02f9f99c'),q+' 5000 이하',q.replace('판매가','등급별 판매가')):
        before=len(c.calls); assert dispatch({'text':bad},kit,c)==ask and len(c.calls)==before
    c.swap=False
    r=dispatch({'text':'G02f9f99c 등급별 가격 알려주세요'},kit,c)
    assert all('등급 '+x+' |' in r['reply'] for x in 'ABC') and not r.get('data')
    a={'text':'G02f9f99c B등급 구매하겠습니다','task_id':'single','context_id':'ctx'}
    assert dispatch(a,kit,c).get('data')=={'checkout_jwt':'fixture'} and c.calls[-1] is a
    return {'ok':True}
