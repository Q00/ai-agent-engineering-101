def test(run, kit):
    r=run({}, kit)
    assert r['state']=='rejected'
