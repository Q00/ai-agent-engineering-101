def test(run,kit):
 r=run({'text':'생수 C등급 1개 구매','data':{},'task_id':'t'},kit);assert r['state']=='completed' and r['data']['checkout_jwt']
 r=run({'text':'','data':{'sku':'water','grade':'C','quantity':1},'task_id':'s'},kit);assert r['state']=='completed'
 r=run({'text':'생수 Z등급 1개 구매','data':{},'task_id':'b'},kit);assert r['state']=='rejected'
