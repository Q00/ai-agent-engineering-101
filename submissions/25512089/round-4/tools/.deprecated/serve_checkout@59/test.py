def test(run,kit):
 r=run({'text':'생수 C등급 1개 구매','data':{},'task_id':'test'},kit); assert r['state']=='completed' and r['data'].get('checkout_jwt')
 r=run({'text':'','data':{'sku':'G00b8acf0','grade':'B'},'task_id':'s'},kit); assert r['state']=='completed'
 r=run({'text':'없는 상품','data':{},'task_id':'x'},kit); assert r['state']=='rejected'
 r=run({'text':'생수 C등급 2개 구매','data':{},'task_id':'q'},kit); assert r['state']=='rejected'
