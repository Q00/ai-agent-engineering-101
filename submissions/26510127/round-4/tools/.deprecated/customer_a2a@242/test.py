def test(run,kit):
 x=run({'text':'소파 살게'},kit)
 assert isinstance(x,dict) and x.get('state')=='completed' and x.get('data',{}).get('checkout_jwt')
 y=run({'text':'없는자전거'},kit)
 assert isinstance(y,dict) and '현재 보유 카테고리' in y.get('reply','')