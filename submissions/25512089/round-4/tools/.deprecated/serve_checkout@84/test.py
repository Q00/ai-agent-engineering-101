import math
def test(run,kit):
 r=run({'text':'생수 C등급 1개 구매','task_id':'t'},kit); assert r['state']=='completed' and r['data']['checkout_jwt']
 r=run({'data':{'sku':'G00b8acf0','grade':'Z','quantity':1},'task_id':'b'},kit); assert r['state']=='rejected'
 r=run({'text':'C등급 1개 구매','task_id':'x'},kit); assert r['state']=='rejected'
