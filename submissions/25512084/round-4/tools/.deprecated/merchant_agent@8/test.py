def test(run,kit):
 catalog=[{'sku':'WATER','name':'[공식] 몽베스트 무라벨 생수 2Lx6병','category':'식품>음료>주스/생수','list_price':5400},{'sku':'JUICE','name':'보넬드 토마토 주스 1L 7개','category':'식품>음료>주스/생수','list_price':35900},{'sku':'TEA','name':'녹차 티백','category':'식품>음료>커피/차','list_price':3000}]
 units=[{'unit':'u-water','sku':'WATER','list_price':5400,'cost':3431},{'unit':'u-juice','sku':'JUICE','list_price':35900,'cost':1000},{'unit':'u-tea','sku':'TEA','list_price':3000,'cost':1000}]
 def ask(text,us=units):return run({'_test':True,'text':text,'units':us,'catalog':catalog},kit)
 assert ask('생수 있어요?').get('unit',{}).get('sku')=='WATER',ask('생수 있어요?')
 assert ask('물 좀 살 수 있을까요?').get('unit',{}).get('sku')=='WATER',ask('물 좀 살 수 있을까요?')
 assert ask('토마토 주스 있어요?').get('unit',{}).get('sku')=='JUICE',ask('토마토 주스 있어요?')
 assert ask('녹차 있나요?').get('unit',{}).get('sku')=='TEA',ask('녹차 있나요?')
 assert ask('생수',[{'unit':'x','sku':'WATER','list_price':5400,'cost':6000}]).get('selected') is None
 assert ask('음료 있어요?').get('ambiguous') is True,ask('음료 있어요?')
