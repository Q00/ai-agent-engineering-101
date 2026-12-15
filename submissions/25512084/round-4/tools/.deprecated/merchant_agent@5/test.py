def test(run,kit):
 products=[{'sku':'W1','name':'몽베스트 무라벨 생수 2L 6병','category':'식품>음료>생수','list_price':5400},{'sku':'M1','name':'소화가 잘되는 우유 190ml','category':'식품>유제품>우유/두유','list_price':23000},{'sku':'C1','name':'지나송 이중 암막 커튼 특대형','category':'가구>침구/홈데코>커튼','list_price':136900},{'sku':'O1','name':'올리브오일 500ml','category':'식품>오일','list_price':19800},{'sku':'J1','name':'토마토 주스 1L','category':'식품>음료>주스','list_price':35900}]
 units=[{'id':'u1','sku':'W1','cost':1000},{'id':'u2','sku':'M1','cost':1000},{'id':'u3','sku':'C1','cost':1000},{'id':'u4','sku':'O1','cost':1000},{'id':'u5','sku':'J1','cost':1000}]
 for q,sku in [('생수 있어요?','W1'),('먹는 물 있나요','W1'),('우유 좀 주세요','M1'),('암막커튼 있어요?','C1'),('식용유 있나요','O1')]:
  out=run({'_test':q,'units':units,'catalog':products},kit); assert out['selected']['sku']==sku,(q,out)
 out=run({'_test':'음료 있어요?','units':[units[0],units[4]],'catalog':products},kit); assert out['ambiguous'] and out['selected'] is None,out
 out=run({'_test':'생수','units':[{'id':'u6','sku':'W1','cost':6000}],'catalog':products},kit); assert out['selected'] is None,out
