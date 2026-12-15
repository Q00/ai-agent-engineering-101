def test(run,kit):
 assert run({'text':'환불 요청'},kit)=={'defer':True}
 r=run({'text':'계란 20구랑 취나물 주세요'},kit)
 assert isinstance(r,dict) and 'checkout_jwt' in r.get('data',{})
 assert '생수' not in r.get('reply','').split('결제서입니다')[0]
 assert run({'text':'쌀 5kg 있어요?'},kit).get('state')=='input_required'