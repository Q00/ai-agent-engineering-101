def test(run, kit):
    r=run({'path':'pilot_reference/README.md'}, kit)
    assert isinstance(r,dict)
    assert 'text' in r or 'error' in r
