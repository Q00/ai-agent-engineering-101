def test(run, kit):
    r=run({},kit)
    assert r['status']==200 and isinstance(r['card'],dict)
