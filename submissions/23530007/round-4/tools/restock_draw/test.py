def test(run, kit):
    r = run({}, kit)
    assert isinstance(r, dict)
    assert not r.get('error'), r
