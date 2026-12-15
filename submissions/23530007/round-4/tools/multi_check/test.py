def test(run, kit):
    r = run({}, kit)
    assert len(r['res']) == 11
