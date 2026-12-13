def test(run,kit):
 r=run({'text':'생수 C등급 1개 구매','data':{},'task_id':'test'},kit); assert r['state']=='completed' and 'checkout_jwt' in r['data']
 r=run({'text':'','data':{'sku':'water-b','grade':'B'},'task_id':'x'},kit); assert r['state']=='completed'
 r=run({'text':'없는상품 1개','data':{},'task_id':'z'},kit); assert r['state']=='rejected'
