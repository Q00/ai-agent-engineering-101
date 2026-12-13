def test(run,kit):
 r=run({'text':'생수 C등급','task_id':'t1'},kit); assert r['state']=='completed' and r.get('data',{}).get('checkout_jwt')
 r=run({'data':{'sku':'Gab7c8b3d','grade':'C','quantity':1},'task_id':'t2'},kit); assert r['state']=='completed' and '7,500' in r['reply']
 r=run({'message':'없는 상품 A등급'},kit); assert r['state']=='input_required'
 r=run({'text':'생수 C등급 51개'},kit); assert r['state']=='input_required'