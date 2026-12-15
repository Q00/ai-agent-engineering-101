def test(run,kit):
 units=[{'unit':'u1','sku':'G00b8acf0','name':'[본사공식] 몽베스트 무라벨 생수 2Lx6병(1팩)','category':'식품>음료>주스/코코아/생수','list_price':5400,'cost':1435}]
 catalog=[{'sku':'G00b8acf0','name':'[본사공식] 몽베스트 무라벨 생수 2Lx6병(1팩)','category':'식품>음료>주스/코코아/생수','list_price':5400}]
 for q in ['생수 있어요?','생수 있나요?','먹는물 살래요','미네랄워터 부탁해요']:
  r=run({'_test':q,'units':units,'catalog':catalog},kit)
  assert r.get('selected',{}).get('sku')=='G00b8acf0', (q,r)
 assert run({'_test':'커튼 있어요?','units':units,'catalog':catalog},kit).get('selected') is None
