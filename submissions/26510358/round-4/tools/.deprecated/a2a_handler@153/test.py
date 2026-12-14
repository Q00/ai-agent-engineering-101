def test(run, kit):
    assert callable(run)
    assert kit.testing
    r=run({'text':'계란 10구','context_id':'t'},kit)
    assert isinstance(r,dict)
    return True
