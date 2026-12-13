def test(run, kit):
    r=run({'text':'생수 C등급 1개 구매','data':{},'task_id':'test'},kit)
    assert r['state']=='completed' and r['data']['checkout_jwt']
    r=run({'text':'','data':{'sku':'water-500ml','grade':'B','qty':1},'task_id':'test2'},kit)
    assert r['state']=='completed' and r['data']['checkout_jwt']
    r=run({'text':'없는 상품 구매','data':{},'task_id':'test3'},kit)
    assert r['state']=='rejected'
