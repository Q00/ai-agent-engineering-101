def test(run,kit):
    assert run({'text':'환불 요청'},kit)=={'defer':True}
    r=run({'text':'쌀 5kg 있어요?'},kit); assert 'checkout_jwt' in r.get('data',{})
    assert '쌀' in r.get('reply','')
    h=[{'them':'계란, 취나물, 쌀 5kg'},{'you':'첫 답','data':{'checkout_jwt':'old'}}]
    r=run({'text':'다음','history':h},kit); assert 'checkout_jwt' in r.get('data',{})