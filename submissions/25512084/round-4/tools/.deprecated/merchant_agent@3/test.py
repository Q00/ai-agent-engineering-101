def test(run,kit):
 products=[{'sku':'G00b8acf0','name':'[본사공식] 몽베스트 무라벨 생수 2Lx6병(1팩)','category':'식품>음료>주스/코코아/생수','list_price':5400},{'sku':'curtain','name':'웨딩스타일 이중암막커튼 특대형','category':'가구/침구>침구/홈데코>커튼','list_price':1000},{'sku':'oats','name':'국산 햇곡 귀리 2kg','category':'식품>시리얼/곡물/콩류>곡물','list_price':1000}]
 units=[{'sku':'G00b8acf0','unit':'u1','cost':1435,'list_price':5400},{'sku':'curtain','unit':'u2','cost':300,'list_price':1000},{'sku':'oats','unit':'u3','cost':300,'list_price':1000}]
 assert run({'_test':'생수 있어요?','units':units,'catalog':products},kit)['selected']['sku']=='G00b8acf0'
 assert run({'_test':'창문 가릴 암막커튼 찾는데','units':units,'catalog':products},kit)['selected']['sku']=='curtain'
 assert run({'_test':'귀리 있어요?','units':units,'catalog':products},kit)['selected']['sku']=='oats'
 assert run({'_test':'생수 있어요?','units':[],'catalog':products},kit)['selected'] is None
