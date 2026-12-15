def test(run, kit):
    out=run({},kit)
    assert isinstance(out,dict) and 'items' in out and 'balance' in out
    assert isinstance(out['items'],list)
    if out['items']:
        assert all('unit' in x and 'grade' in x and 'expires_at' in x for x in out['items'])
