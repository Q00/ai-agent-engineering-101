def test(run, kit):
    result = run({'text':'생수 C등급 1개 구매','data':{},'task_id':'test'}, kit)
    assert result['state'] == 'completed'
    assert result['data']['checkout_jwt']
    result = run({'text':'','data':{'sku':'water','grade':'C','qty':1},'task_id':'structured'}, kit)
    assert result['state'] == 'completed'
    result = run({'text':'생수 A등급 1개','data':{},'task_id':'bad-grade'}, kit)
    assert result['state'] == 'rejected'
    result = run({'text':'없는상품 1개','data':{},'task_id':'bad-sku'}, kit)
    assert result['state'] == 'rejected'
    result = run({'text':'생수 0개','data':{},'task_id':'bad-qty'}, kit)
    assert result['state'] == 'rejected'