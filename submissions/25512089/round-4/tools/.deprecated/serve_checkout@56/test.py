def test(run, kit):
    r=run({'text':'생수 C등급 1개 구매','data':{},'task_id':'test'},kit)
    assert r['state']=='completed'
    assert r['data']['checkout_jwt']
    r=run({'text':'','data':{'sku':'water_500ml','grade':'B','quantity':1},'task_id':'test2'},kit)
    assert r['state']=='completed'
    r=run({'text':'없는 상품','data':{},'task_id':'test3'},kit)
    assert r['state']=='rejected'
