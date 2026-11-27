def test(run, kit):
    r=run({'names':['우유']},kit)
    assert 'items' in r
    assert isinstance(r['items'],list)
