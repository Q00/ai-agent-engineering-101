def test(run,kit):
 assert kit.testing
 units=[{'unit':'u1','sku':'G00b8acf0','name':'[본사공식] 몽베스트 무라벨 생수 2Lx6병(1팩)','category':'식품>음료>주스/코코아/생수','cost':1000},{'unit':'u2','sku':'G00b8acf0','name':'[본사공식] 몽베스트 무라벨 생수 2Lx6병(1팩)','category':'식품>음료>주스/코코아/생수','cost':1500},{'unit':'u3','sku':'G006670f7','name':'2026년 햇곡 국산 귀리 2kg','category':'식품>시리얼/곡물/콩류>곡물','cost':2000}]
 catalog=[{'sku':'G00b8acf0','name':'[본사공식] 몽베스트 무라벨 생수 2Lx6병(1팩)','category':'식품>음료>주스/코코아/생수'},{'sku':'G006670f7','name':'2026년 햇곡 국산 귀리 2kg','category':'식품>시리얼/곡물/콩류>곡물'}]
 a=run({'_test':'생수 있어요?','units':units,'catalog':catalog},kit);assert a['selected']['sku']=='G00b8acf0'
 assert a['selected']['unit']=='u1'
 b=run({'_test':'귀리 있어요?','units':units,'catalog':catalog},kit);assert b['selected']['sku']=='G006670f7'
