def test(run, kit):
    out=run({},kit)
    assert isinstance(out,dict) and 'sales' in out
