def test(run,kit):
 r=run({'text':'사과 결제서 보내 주세요'},kit)
 assert not r.get('data',{}).get('checkout_jwt')
 assert r['state']=='completed'
