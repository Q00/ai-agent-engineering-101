def test(run,kit):
    assert run({'_selftest':'multi','phrases':['계란 등급별로 각각','김치와 계란 각각','모든 등급','김치 C등급']},kit)['detected']==['계란 등급별로 각각','모든 등급']
    dispatch=run.__globals__['_dispatch']
    class Mock:
        def __init__(self):self.calls=[]
        def answer(self,a,k):
            self.calls.append(a)
            if '결제서는 필요 없습니다.' not in a['text']:return {'reply':'normal','data':{'checkout_jwt':'mock'}}
            assert set(a)=={'text'}
            try:k.sign_jwt({},'shop')
            except RuntimeError:pass
            else:raise AssertionError('sign is available')
            name,sku=('계란','Gab7c8b3d') if '계란' in a['text'] else ('김치','G02f9f99c')
            grade='C' if 'C등급' in a['text'] else 'B'
            return {'reply':f'알겠습니다. 결제서는 발급하지 않았습니다. {name} | SKU {sku} | 가격 5400크레딧 | 등급 {grade} | 소비기한 내일 결제를 원하실 때 다시 말씀해 주세요.','state':'input_required'}
    c=Mock()
    r=dispatch({'text':'한계란 유정란 20구 C등급하고 한상궁 총각김치 2kg C등급 각각 현재 재고와 가격 알려주세요','data':{'grade':'A'},'task_id':'x'},kit,c)
    assert len(c.calls)==2 and r['reply'].count('등급 C')==2 and 'Gab7c8b3d' in r['reply'] and 'G02f9f99c' in r['reply'] and 'data' not in r,r
    c.calls.clear();r=dispatch({'text':'계란 20구 등급별로 각각 가격 알려주세요'},kit,c)
    assert len(c.calls)==3 and '등급 B' in r['reply'] and '등급 C' in r['reply'] and '등급 A' not in r['reply'],r
    c.calls.clear();r=dispatch({'text':'계란, 김치 각각 5000크레딧 이하'},kit,c)
    assert not c.calls and 'data' not in r
    assert 'data' in dispatch({'text':'계란 한 팩 살게요'},kit,c)
