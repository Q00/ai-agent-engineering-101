def test(run,kit):
 r=run({'text':'생수 C등급 1개','task_id':'t1'},kit); assert r['state']=='completed' and r['data']['checkout_jwt']
 r=run({'data':{'sku':'GAB7C8B3D','grade':'C','quantity':1},'task_id':'t2'},kit); assert r['state']=='completed' and '7,500' in r['reply']
 r=run({'message':'없는 상품 A등급'},kit); assert r['state']=='input_required'
 r=run({'text':'생수 C등급 51개'},kit); assert r['state']=='input_required'
 r=run({'nested':{'item':'쌀','claim':'B','qty':1}},kit); assert r['state']=='completed'
 r=run({'text':'생수 C등급','qty':0},kit); assert r['state']=='input_required'