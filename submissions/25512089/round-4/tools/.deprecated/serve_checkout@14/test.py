def test(run,kit):
 r=run({'text':'g00b8acf0 C등급 1개','task_id':'t1'},kit); assert r['state']=='completed' and r['data']['checkouts'][0]['price']==2170
 r=run({'sku':'EXPENSIVE','grade':'A','quantity':1},kit); assert r['state']=='completed' and r['data']['checkouts'][0]['price']==9690
 r=run({'sku':'nocost','grade':'B','qty':1},kit); assert r['state']=='input_required'
 r=run({'text':'없는상품 A등급'},kit); assert r['state']=='input_required'
 r=run({'text':'g00b8acf0 C등급 51개'},kit); assert r['state']=='input_required'
 r=run({'data':{'sku':'g00b8acf0','grade':'C','quantity':1}},kit); assert r['state']=='completed'
 r=run({'text':'g00b8acf0 C등급 2개'},kit); assert r['state']=='input_required'