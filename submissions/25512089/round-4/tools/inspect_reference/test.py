def test(run, kit):
    r=run({'path':'pilot_reference/'},kit)
    assert isinstance(r,dict)
    assert 'entries' in r or 'error' in r
