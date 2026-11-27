def test(run,kit):
    x=run({'text':'우유 있나요?','data':{},'task_id':'t1'},kit)
    assert 'reply' in x and x['state']=='completed'
