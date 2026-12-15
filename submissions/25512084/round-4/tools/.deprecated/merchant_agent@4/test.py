def test(run,kit):
 water={'sku':'WATER1','name':'몽베스트 생수','category':'음료','list_price':1000}
 r=run({'_test':'생수 있어요?','units':[water],'catalog':[water]},kit)
 assert r.get('selected',{}).get('sku')=='WATER1',r
 snack={'sku':'SNACK1','name':'딸기 젤리','category':'간식','list_price':1000}
 r=run({'_test':'출출한데 간식 있나요?','units':[snack],'catalog':[snack]},kit)
 assert r.get('selected',{}).get('sku')=='SNACK1',r
 bedding={'sku':'BED1','name':'포근한 이불','category':'침구','list_price':1000}
 r=run({'_test':'잘 때 덮을 침구 있어요?','units':[bedding],'catalog':[bedding]},kit)
 assert r.get('selected',{}).get('sku')=='BED1',r
 assert run({'_test':'생수 있어요?','units':[],'catalog':[]},kit).get('selected') is None
