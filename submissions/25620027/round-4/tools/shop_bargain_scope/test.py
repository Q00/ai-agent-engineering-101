import runpy

def test(run,kit):
    scope=run.__globals__['fulfill']
    def exercise(terms, grades, saved=None, rows=None, data=None):
        seen=[]
        def scoped(*a): return {}
        def contextual(text,sku,items,parse,rows,groups):
            assert sku=='cable' and groups is None and rows
            return terms
        modules={'shop_scoped_bids':{'terms_for':scoped},'shop_context_bids':{'context_terms':contextual},'shop_bargain':{'terms':lambda text:{}}}
        def ceiling(text,call,kit,native,parser):
            seen.append(call)
            assert parser(text,'earphone',{},None)=={}
            grade=call['request'].get('grade','A')
            return {'rows':[{'sku':'cable','price':123,'grade':grade},{'sku':'earphone','price':1}], 'lines':[], 'data':data,'state':'input_required'}
        call={'units':[{'sku':'cable','grade':g} for g in grades]+[{'sku':'earphone','grade':'A'}],'request':{'scope':{'missing_hints':['earphone']},'missing_hints':['earphone']},'previous':{'rows':rows or []}}
        return scope('가격 제안',call,kit,None,saved,ceiling,modules.__getitem__),seen
    cable=[{'sku':'cable'}]
    out,calls=exercise({'bid':123},['A'],saved=cable)
    assert calls[0]['request']['scope']=={'groups':[['cable']]} and calls[0]['groups']==[['cable']]
    assert out['lines']==['현재 이 등급의 시세 기준 최저가 123 credits']
    _,calls=exercise({'bid':123},['A'],rows=cable+[{'sku':'earphone'}])
    assert 'groups' not in calls[0]['request']
    _,calls=exercise({'grade_bids':{'B':123,'C':100}},['B','C'],rows=cable)
    assert calls[0]['request']['grade']=='B' and 'c_consent' not in calls[0]['request']
    token={'checkout_jwt':'opaque','sku':'cable','price':123}
    out,calls=exercise({'grade_bids':{'A':123,'B':100}},['A','B'],rows=cable,data=token)
    assert calls[0]['request']['grade']=='A' and out['data'] is token and out['state']=='input_required'
