def test(run, kit):
    r=run({'text':'생수 C등급 1개 구매','data':{},'task_id':'test'},kit)
    assert r['state']=='completed'
    assert r['data']['checkout_jwt']
    r2=run({'text':'','data':{'sku':'water_500ml','qty':1},'task_id':'structured'},kit)
    assert r2['state']=='completed'
    r3=run({'text':'없는상품 1개','data':{},'task_id':'bad'},kit)
    assert r3['state']=='rejected'
