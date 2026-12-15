def test(run,kit):
 assert run({'text':'환불 요청'},kit)=={'defer':True}
 r=run({'text':'계란 20구랑 취나물 주세요'},kit)
 assert isinstance(r,dict) and 'checkout_jwt' in r.get('data',{})
 before=r.get('reply','').split('결제서입니다')[0]
 assert '생수' not in before and before.find('계란') < before.find('취나물')
 r2=run({'text':'쌀 5kg 있어요?'},kit)
 assert r2.get('state')=='input_required'
 assert 'G08f8a849' in str(r2.get('data',{}).get('checkout_jwt','')) or '새청무' in r2.get('reply','')