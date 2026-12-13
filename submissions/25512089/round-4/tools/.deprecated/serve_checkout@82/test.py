import math
def test(run,kit):
    for c,p in [(3754,4497),(6065,7135),(2415,2969),(2819,3430),(2500,3066),(3062,3708)]: assert math.ceil((c*1.13+210)/0.99)==p
    r=run({'text':'생수 C등급 1개 구매','task_id':'t'},kit); assert r['state']=='completed'; assert r['data']['checkout_jwt']
    r=run({'data':{'sku':'G00b8acf0','grade':'Z','quantity':1},'task_id':'b'},kit); assert r['state']=='rejected'
    r=run({'text':'C등급 1개 구매','task_id':'x'},kit); assert r['state']=='rejected'
