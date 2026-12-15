def test(run, kit):
    r=run({'doc_chars':200},kit)
    assert isinstance(r,dict) and r.get('ok') is True
    assert 'summary' in r
