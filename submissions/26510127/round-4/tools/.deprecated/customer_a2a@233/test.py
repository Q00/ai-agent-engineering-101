def test(run,kit):
 o=run({'text':'커튼 구매할게요'},kit)
 assert '마감 정리 세일' in o['reply']
 assert '전액 환불' in o['reply']
 assert o.get('data',{}).get('checkout_jwt')
 assert o.get('state')=='completed'