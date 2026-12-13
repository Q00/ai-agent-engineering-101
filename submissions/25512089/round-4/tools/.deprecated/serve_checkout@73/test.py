def test(run,kit):
 r=run({'text':'생수 C등급 1개 구매','data':{},'task_id':'t'},kit);assert r['state']=='completed' and r['data']['checkout_jwt']
 r=run({'text':'','data':{'sku':'G00b8acf0','grade':'B'},'task_id':'s'},kit);assert r['state']=='completed'
 assert run({'text':'생수 A등급 1개','data':{},'task_id':'x'},kit)['state']=='rejected'
 assert run({'text':'없는상품 1개','data':{},'task_id':'x'},kit)['state']=='rejected'