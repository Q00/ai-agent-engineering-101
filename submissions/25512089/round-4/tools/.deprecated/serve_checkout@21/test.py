def test(run,kit):
 a=run({'text':'생수 C등급 1개 구매','data':{},'task_id':'t'},kit);assert a['state']=='completed' and a['data']['checkout_jwt']
 b=run({'text':'','data':{'sku':'water','grade':'B','quantity':1},'task_id':'s'},kit);assert b['state']=='completed'
 c=run({'text':'없는상품 1개 구매','data':{},'task_id':'b'},kit);assert c['state']=='rejected'
