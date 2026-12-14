def test(run,kit):
 r=run({'text':'새청무 쌀 5kg B등급 11,925원 결제서 보내주세요','task_id':'test-price'},kit)
 assert '결제서는 발급하지 않았습니다' in r.get('reply','') or '현재 가격' in r.get('reply','')
 assert not r.get('data',{}).get('checkout_jwt')
 r=run({'text':'아까 가격이 달라요. 다시 보내주세요','task_id':'test-objection'},kit)
 assert not r.get('data',{}).get('checkout_jwt')
 r=run({'text':'새청무 쌀 5kg B등급 구매할게요','task_id':'test-agree'},kit)
 assert r.get('data',{}).get('price')==13890
 assert r.get('data',{}).get('checkout_jwt')
