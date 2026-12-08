def test(run,kit):
 catalog=[{'sku':'w','name':'몽베스트 무라벨 생수 2L 6병','category':'식품>음료>생수','list_price':5400},{'sku':'m','name':'소화가잘되는우유 190ml','category':'식품>유제품>우유','list_price':23000},{'sku':'s','name':'천연가죽 소파','category':'가구>소파','list_price':200000}]
 units=[{'sku':'w','id':'uw','list_price':5400,'cost':1000},{'sku':'m','id':'um','list_price':23000,'cost':1000},{'sku':'s','id':'us','list_price':200000,'cost':1000}]
 for text,sku in [('생수 있어요?','w'),('우유 있나요?','m'),('쇼파 있어요?','s')]:
  r=run({'_test':text,'catalog':catalog,'units':units},kit)
  assert r.get('sku')==sku,(text,r)
 r=run({'_test':'생수 있어요?','catalog':catalog,'units':[{'sku':'w','id':'uw','list_price':5400,'cost':6000}]},kit)
 assert r.get('selected') is None
