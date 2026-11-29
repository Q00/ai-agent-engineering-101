def test(run,kit):
 r=run({'text':'사과 구매'},kit); assert isinstance(r,dict) and 'data' in r
 r=run({'text':'사과 가격과 등급 알려주세요'},kit); assert r.get('data',{}).get('checkout_jwt') is None
 r=run({'text':'등급 알려줘'},kit); assert r.get('data',{}).get('checkout_jwt') is None
 r=run({'text':'가자미 구매'},kit); assert isinstance(r,dict)
