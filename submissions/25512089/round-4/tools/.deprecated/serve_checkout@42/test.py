def test(run,kit):
 a=run({'text':'생수 C등급 1개 구매','data':{},'task_id':'test'},kit);assert a['state']=='completed' and a['data']['checkout_jwt']
 b=run({'text':'','data':{'sku':'RICE-B','grade':'B'},'task_id':'x'},kit);assert b['state']=='completed'
 c=run({'text':'없는 상품','data':{},'task_id':'y'},kit);assert c['state']=='rejected'