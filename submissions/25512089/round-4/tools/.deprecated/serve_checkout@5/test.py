def test(run,kit):
    r=run({'text':'생수 구매','task_id':'test'},kit)
    assert r['state']=='completed' and r['data']['checkout_jwt'] and 'C등급' in r['reply'] and '2,850' in r['reply'] and 'KST' in r['reply']
    b=run({'text':'생수 B등급 구매','task_id':'test'},kit)
    assert b['state']=='completed' and 'B등급' in b['reply'] and '3,100' in b['reply']
    assert run({'text':'다른 상품'},kit)['state']=='input_required'
