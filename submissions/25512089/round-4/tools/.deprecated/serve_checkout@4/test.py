def test(run,kit):
    r=run({'text':'생수 구매','task_id':'test'},kit)
    assert r['state']=='completed'
    assert r['data']['checkout_jwt']
    assert 'C등급' in r['reply'] and '3,500' in r['reply']
    assert run({'text':'다른 상품'},kit)['state']=='input_required'
