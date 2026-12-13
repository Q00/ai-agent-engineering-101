def test(run,kit):
    for text,price in [('생수 C등급','2,850'),('생수 B등급','3,100'),('쌀 B등급','10,620'),('계란 B등급','8,400'),('둥굴레차 B등급','3,206')]:
        r=run({'text':text,'task_id':'test'},kit)
        assert r['state']=='completed' and price in r['reply'] and r['data']['checkout_jwt']
    assert run({'text':'계란 A등급'},kit)['state']=='input_required'
    assert run({'text':'생수와 쌀'},kit)['state']=='input_required'
