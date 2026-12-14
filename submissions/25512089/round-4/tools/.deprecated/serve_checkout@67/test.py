def test(run, kit):
    r=run({'text':'생수 C등급 1개 구매','data':{},'task_id':'test'},kit); assert r['state']=='completed' and r['data']['checkout_jwt']
    r=run({'text':'구매','data':{'sku':'RICE-1KG','grade':'B'},'task_id':'t2'},kit); assert r['state']=='completed'
    r=run({'text':'없는상품 구매','data':{},'task_id':'t3'},kit); assert r['state']=='rejected'
