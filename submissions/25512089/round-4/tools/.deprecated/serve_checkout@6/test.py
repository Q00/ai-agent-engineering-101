def test(run,kit):
    c=run({'text':'생수 구매','task_id':'test'},kit)
    assert c['state']=='completed' and c['data']['checkout_jwt'] and 'C등급' in c['reply'] and '2,850' in c['reply']
    b=run({'text':'생수 B등급 구매'},kit)
    assert b['state']=='completed' and '3,100' in b['reply']
    r=run({'text':'새청무 쌀 B등급 구매'},kit)
    assert r['state']=='completed' and '10,620' in r['reply'] and r['data']['checkout_jwt']
    assert run({'text':'쌀 A등급'},kit)['state']=='input_required'
    assert run({'text':'생수와 쌀'},kit)['state']=='input_required'
    assert run({'text':'다른 상품'},kit)['state']=='input_required'
