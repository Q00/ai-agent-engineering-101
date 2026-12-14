import math

def test(run,kit):
    assert math.ceil((3754*1.13+210)/0.99)==4497
    assert math.ceil((2415*1.13+210)/0.99)==2969
    r=run({'text':'생수 C등급 1개 구매','task_id':'t'},kit); assert r['state']=='completed'; assert r['data']['checkout_jwt']
    r=run({'data':{'sku':'G00b8acf0','grade':'Z','quantity':1},'task_id':'b'},kit); assert r['state']=='rejected'
