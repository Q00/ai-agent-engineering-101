def test(run, kit):
    r=run({'text':'생수 C등급 1개 구매','data':{},'task_id':'test'},kit)
    assert r['state']=='completed'
    assert r['data']['checkout_jwt']
    r2=run({'text':'','data':{'sku':'RICE-B','quantity':1,'grade':'B'},'task_id':'structured'},kit)
    assert r2['state']=='completed'
    r3=run({'text':'생수 A등급 1개 구매','data':{},'task_id':'bad'},kit)
    assert r3['state']=='rejected'
