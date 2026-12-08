def test(run,kit):
 units=[{'sku':'WATER','id':'unit1','list_price':5000,'cost':1000}];catalog=[{'sku':'WATER','name':'몽베스트 무라벨 생수 2L 6병','category':'식품>음료>생수','list_price':5000}]
 for ask in ('생수 있어요?','물 있나요?','먹는 물 찾습니다'):
  x=run({'_test':True,'text':ask,'units':units,'catalog':catalog},kit);assert x.get('selected') and x['selected']['sku']=='WATER',(ask,x)
 tests=[('침대에 깔 패드 있나요?',[{'sku':'PAD','id':'u2','list_price':30000,'cost':1000}],[{'sku':'PAD','name':'누빔 침대패드','category':'침구>침대패드'}],'PAD'),('우유 있어요?',[{'sku':'MILK','id':'u3','list_price':30000,'cost':1000}],[{'sku':'MILK','name':'소화가 잘되는 우유','category':'식품>유제품>우유'}],'MILK'),('과자 찾습니다',[{'sku':'SNACK','id':'u4','list_price':10000,'cost':1000}],[{'sku':'SNACK','name':'프링글스 스낵','category':'식품>과자'}],'SNACK')]
 for ask,us,cat,sku in tests:
  x=run({'_test':True,'text':ask,'units':us,'catalog':cat},kit);assert x.get('selected') and x['selected']['sku']==sku,(ask,x)
 x=run({'_test':True,'text':'생수 있어요?','units':[{'sku':'X','list_price':1000,'cost':900}],'catalog':[{'sku':'X','name':'생수','category':'음료'}]},kit);assert not x.get('selected'),x
