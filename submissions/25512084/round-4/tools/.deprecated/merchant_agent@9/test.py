def test(run,kit):
 products=[{'sku':'W1','name':'[본사공식] 몽베스트 무라벨 생수 2Lx6병(1팩)','category':'식품>음료>생수','list_price':5400},{'sku':'M1','name':'소화가잘되는우유 오리지널 190ML 24팩','category':'식품>우유/두유','list_price':23230},{'sku':'C1','name':'프리미엄 유러피안 샐러드 채소 1kg','category':'식품>야채/과일','list_price':10900}]
 units=[{'sku':'W1','id':'u1','list_price':5400,'cost':1000},{'sku':'M1','id':'u2','list_price':23230,'cost':5000},{'sku':'C1','id':'u3','list_price':10900,'cost':2000}]
 a=run({'_test':True,'text':'생수 있어요?','catalog':products,'units':units},kit)
 assert a.get('sku')=='W1',a
 b=run({'_test':True,'text':'침대에 깔 패드 있나요?','catalog':[{'sku':'B','name':'미끄럼방지 누빔 침대패드(Q)','category':'가구/침구>침구'}],'units':[{'sku':'B','list_price':29900,'cost':1000}]},kit)
 assert b.get('sku')=='B',b
 c=run({'_test':True,'text':'우유 있나요?','catalog':products,'units':units},kit)
 assert c.get('sku')=='M1',c
 d=run({'_test':True,'text':'아무것도 안 찾아요','catalog':products,'units':units},kit)
 assert d.get('selected') is None,d
