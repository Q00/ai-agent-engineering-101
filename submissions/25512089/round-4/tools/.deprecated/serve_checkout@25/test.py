def test(run,kit):
    assert run({'text':'생수 C등급 1개 구매','data':{},'task_id':'test'},kit)['state']=='completed'
    assert run({'text':'','data':{'sku':'rice-1kg','grade':'B','qty':1},'task_id':'structured'},kit)['state']=='completed'
    assert run({'text':'없는상품 1개 구매','data':{},'task_id':'bad'},kit)['state']=='rejected'
    assert run({'text':'생수 D등급 1개 구매','data':{},'task_id':'bad-grade'},kit)['state']=='rejected'
    assert run({'text':'생수 C등급 0개 구매','data':{},'task_id':'bad-qty'},kit)['state']=='rejected'
