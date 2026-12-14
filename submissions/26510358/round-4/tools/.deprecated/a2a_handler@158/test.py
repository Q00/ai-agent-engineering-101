def test(run,kit):
    r=run({'text':'둥굴레차','context_id':'t'},kit)
    assert isinstance(r,dict) and 'state' in r
