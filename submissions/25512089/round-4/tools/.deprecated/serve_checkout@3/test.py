def test(run, kit):
    r=run({'text':'생수 구매','task_id':'test-1'},kit)
    assert r['state']=='completed'
    assert r['data']['receipt']['item']=='G00b8acf0'
    assert r['data']['receipt']['price']==5400
    assert 'sig_seller' in r['data']['receipt']
    assert 'C등급 1개' in r['reply']
    assert run({'text':'다른 상품'},kit)['state']=='input_required'