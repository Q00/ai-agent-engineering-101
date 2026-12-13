def test(run,kit):
    r=run({'text':'생수 C등급 1개 구매','data':{},'task_id':'test'},kit)
    assert r['state']=='completed'
    assert r['data']['checkout_jwt']
    r=run({'text':'','data':{'sku':'water','grade':'C'},'task_id':'structured'},kit)
    assert r['state']=='completed'
    r=run({'text':'없는상품 1개','data':{},'task_id':'bad'},kit)
    assert r['state']=='rejected'
    r=run({'text':'생수 A등급 1개','data':{},'task_id':'badgrade'},kit)
    assert r['state']=='rejected'