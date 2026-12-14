def test(run, kit):
    r=run({'text':'생수 C등급 1개 구매','data':{},'task_id':'test'},kit)
    assert r['state']=='completed'
    assert r['data']['checkout_jwt']
    r=run({'text':'','data':{'sku':'rice_b','grade':'B'},'task_id':'structured'},kit)
    assert r['state']=='completed'
    r=run({'text':'생수 A등급 구매','data':{},'task_id':'bad'},kit)
    assert r['state']=='rejected'
