def test(run, kit):
    x=run({},kit)
    assert 'directory' in x
    assert x['directory']['status'] == 200
