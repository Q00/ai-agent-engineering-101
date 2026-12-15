def test(run, kit):
    out=run({},kit)
    assert isinstance(out,dict) and 'sample' in out and 'sales' in out
