def test(run, kit):
    a=run({'text':'생수 C등급 1개 구매','data':{},'task_id':'test'},kit); assert a['state']=='completed' and 'checkout_jwt' in a['data']
    b=run({'text':'','data':{'sku':'WATER-B','grade':'B','qty':1},'task_id':'structured'},kit); assert b['state']=='completed'
    c=run({'text':'생수 Z등급 1개 구매','data':{},'task_id':'bad'},kit); assert c['state']=='rejected'