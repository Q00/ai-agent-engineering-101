def test(run, kit):
    r=run({'text':'생수 C등급 1개 구매','data':{},'task_id':'test'},kit)
    assert r['state']=='completed' and r['data']['checkout_jwt']
    r=run({'text':'','data':{'sku':'G00b8acf0'},'task_id':'structured'},kit)
    assert r['state']=='completed' and r['data']['checkout_jwt']
    r=run({'text':'쌀 1개 구매','data':{},'task_id':'bad'},kit)
    assert r['state']=='rejected'
