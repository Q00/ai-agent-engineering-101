def test(run,kit):
    assert run({'text':'환불 요청'},kit)=={'defer':True}
    r=run({'text':'계란 20구, 취나물, 쌀 5kg 있어요?'},kit)
    assert 'checkout_jwt' in r.get('data',{})
    h=[{'them':'계란 20구, 취나물, 쌀 5kg 있어요?'},{'you':'첫 답','data':{'checkout_jwt':'old'}}]
    r=run({'text':'다음','history':h},kit); assert 'checkout_jwt' in r.get('data',{}) and '취나물' in r.get('reply','')
    h.append({'you':'둘째 답','data':{'checkout_jwt':'old2'}})
    r=run({'text':'다음','history':h},kit); assert 'checkout_jwt' in r.get('data',{}) and '쌀' in r.get('reply','')