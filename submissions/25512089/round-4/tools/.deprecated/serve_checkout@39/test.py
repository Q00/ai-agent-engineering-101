def test(run,kit):
 r=run({'text':'생수 C등급 1개 구매','data':{},'task_id':'test'},kit); assert r['state']=='completed' and 'checkout_jwt' in r['data']
 r=run({'text':'','data':{'sku':'WATER','grade':'B','qty':1},'task_id':'structured'},kit); assert r['state']=='completed'
 assert run({'text':'없는상품 1개 구매','data':{},'task_id':'bad'},kit)['state']=='rejected'
 assert run({'text':'생수 A등급 1개 구매','data':{},'task_id':'badgrade'},kit)['state']=='rejected'
