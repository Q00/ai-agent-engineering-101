def test(run, kit):
    a=run({'text':'생수 C등급 1개 구매','data':{},'task_id':'test'},kit)
    assert a['state']=='completed' and a['data']['checkout_jwt']
    b=run({'text':'','data':{'sku':'water','grade':'B','quantity':1},'task_id':'structured'},kit)
    assert b['state']=='completed' and b['data']['checkout_jwt']
    c=run({'text':'없는상품 1개 구매','data':{},'task_id':'bad'},kit)
    assert c['state']=='rejected'
    d=run({'text':'생수 C등급 1개 구매','data':{'quantity':99},'task_id':'too-many'},kit)
    assert d['state']=='rejected'
