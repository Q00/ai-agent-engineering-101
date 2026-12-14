def test(run, kit):
    r=run({'text':'생수 C등급 1개 구매','data':{},'task_id':'test'},kit)
    assert r['state']=='completed' and r['data']['checkout_jwt']
    r2=run({'text':'','data':{'sku':'WATER-C','grade':'C','qty':1},'task_id':'structured'},kit)
    assert r2['state']=='completed' and r2['data']['checkout_jwt']
    r3=run({'text':'없는상품 1개','data':{},'task_id':'bad'},kit)
    assert r3['state']=='rejected'
    r4=run({'text':'','data':{},'task_id':'empty'},kit)
    assert r4['state']=='rejected'