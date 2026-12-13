def test(run, kit):
    assert callable(run) and kit.testing
    r=run({'text':'계란 10구','context_id':'t'},kit)
    assert isinstance(r,dict) and 'state' in r
    r=run({'text':'가자미','context_id':'t2'},kit)
    assert isinstance(r,dict)
    r=run({'text':'계란 20구 말고 계란 10구','context_id':'t3'},kit)
    assert isinstance(r,dict)
    return True