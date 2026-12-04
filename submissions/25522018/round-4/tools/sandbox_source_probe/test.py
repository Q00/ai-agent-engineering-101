def test(run,kit):
    r=run({},kit)
    assert r['testing'] is True and isinstance(r['directories'],dict)
