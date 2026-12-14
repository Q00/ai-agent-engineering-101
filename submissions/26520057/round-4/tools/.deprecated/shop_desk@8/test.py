def test(run,kit):
    r=run({'text':'생수 G00b8acf0 2팩, 예산 7,000원','claimed_from':'test','task_id':'t'},kit)
    assert r.get('state')=='completed'
    assert isinstance(r.get('reply'),str) and len(r['reply'])>0
