def test(run,kit):
 cat=[{'sku':'w','name':'몽베스트 무라벨 생수 2L 6병','category':'식품>음료>생수','list_price':5400},{'sku':'e','name':'특란 40구','category':'식품>계란','list_price':20900},{'sku':'b','name':'신라명과 단팥빵','category':'식품>빵','list_price':8000},{'sku':'k','name':'한상궁 총각김치','category':'식품>김치','list_price':14500}]
 units=[{'sku':p['sku'],'unit':'u'+p['sku'],'name':p['name'],'list_price':p['list_price'],'cost':1000} for p in cat]
 for q,sku in [('생수 있어요?','w'),('먹는물 있나요?','w'),('달걀 주세요','e'),('간식빵 있어요?','b'),('알타리김치 있나요?','k')]:
  r=run({'_test':True,'text':q,'units':units,'catalog':cat},kit); assert r.get('selected',{}).get('sku')==sku,(q,r)
 more={'sku':'e2','name':'유정란 계란 20구','category':'식품>계란','list_price':12000}; u2=units+[{'sku':'e2','unit':'ue2','name':more['name'],'list_price':12000,'cost':1000}]
 r=run({'_test':True,'text':'계란 있어요?','units':u2,'catalog':cat+[more]},kit); assert r.get('ambiguous'),r
 r=run({'_test':True,'text':'생수 있어요?','units':[{'sku':'w','unit':'uw','name':'생수','list_price':5400,'cost':6000}],'catalog':cat},kit); assert r.get('selected') is None,r
