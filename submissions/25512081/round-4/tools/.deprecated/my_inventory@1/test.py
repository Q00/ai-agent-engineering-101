def test(run, kit):
    out = run({}, kit)
    assert 'status' in out
