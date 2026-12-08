def test(run,kit):
 u=[{'unit':'u-water','sku':'W','list_price':5400,'cost':3431}];p=[{'sku':'W','name':'몽베스트 무라벨 생수 2L','category':'식품>음료>생수','list_price':5400}]
 assert run({'_test':True,'text':'생수 있어요?','units':u,'catalog':p},kit)['selected']['sku']=='W'
 assert run({'_test':True,'text':'먹는 물 있나요?','units':u,'catalog':p},kit)['selected']['sku']=='W'
 u=[{'unit':'u','sku':'P','list_price':10000,'cost':1000}];p=[{'sku':'P','name':'누빔 침대패드','category':'침구','list_price':10000}]
 assert run({'_test':True,'text':'침대에 깔 패드 있나요?','units':u,'catalog':p},kit)['selected']['sku']=='P'
 u=[{'unit':'u','sku':'S','list_price':10000,'cost':1000}];p=[{'sku':'S','name':'천연가죽 소파','category':'가구','list_price':10000}]
 assert run({'_test':True,'text':'쇼파 있어요?','units':u,'catalog':p},kit)['selected']['sku']=='S'
 u=[{'unit':'u','sku':'X','list_price':1000,'cost':900}];p=[{'sku':'X','name':'생수','list_price':1000}]
 assert run({'_test':True,'text':'생수 있어요?','units':u,'catalog':p},kit)['selected'] is None
