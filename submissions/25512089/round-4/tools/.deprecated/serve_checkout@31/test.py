def test(run, kit):
    r=run({'text':'생수 C등급 1개 구매','data':{},'task_id':'test'},kit)
    assert r['state']=='completed'
    assert r['data']['checkout_jwt']
    r=run({'text':'','data':{'sku':'rice','grade':'B','quantity':1},'task_id':'structured'},kit)
    assert r['state']=='completed'
    r=run({'text':'없는상품 1개 구매','data':{},'task_id':'bad'},kit)
    assert r['state']=='rejected'
