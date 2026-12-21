def test(run,kit):
    x=run({'max_pages':1},kit)
    assert isinstance(x,dict) and 'last_seq' in x and 'complete' in x
    assert len(x['snapshots'])==5
