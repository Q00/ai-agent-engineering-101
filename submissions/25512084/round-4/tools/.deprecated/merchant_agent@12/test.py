def test(run,kit):
 def match(text,units,catalog):return run({'_test':True,'text':text,'units':units,'catalog':catalog},kit)
 water={'sku':'G00b8acf0','name':'[본사공식] 몽베스트 무라벨 생수 2Lx6병(1팩)','category':'식품>음료>주스/코코아/생수','list_price':5400,'cost':3431,'unit':'u-water'}
 assert match('생수 있어요?',[water],[water])['selected']['sku']=='G00b8acf0'
 assert match('먹는 물 있나요?',[water],[water])['selected']['sku']=='G00b8acf0'
 coffee={'sku':'G00c60e91','name':'UCC 하와이 코나 커피 337ml 12개입','category':'식품>음료>커피/차','list_price':9900,'cost':5000,'unit':'u-coffee'}
 assert match('커피 있나요?',[water,coffee],[water,coffee])['selected']['sku']=='G00c60e91'
 eggs={'sku':'G02595b69','name':'Fresh 한끼해줘 1+등급란 40구 특란','category':'식품>계란/유제품>계란','list_price':20900,'cost':10000,'unit':'u-eggs'}
 assert match('달걀 살 수 있어요?',[eggs],[eggs])['selected']['sku']=='G02595b69'
 assert match('없는 상품 문의',[water],[water])['selected'] is None
