def test(run,kit):
 assert run({'text':'환불 요청'},kit)=={'defer':True}
 r=run({'text':'계란 20구랑 취나물 주세요'},kit); assert 'checkout_jwt' in r.get('data',{}) and '\\n' not in r.get('reply','')
 h=[{'them':'쌀 5kg이랑 계란 20구 주세요','data':None},{'you':'첫 답','data':{'checkout_jwt':'old'}}]
 r=run({'text':'다음','history':h},kit); assert 'checkout_jwt' in r.get('data',{}) and '계란' in r.get('reply','')