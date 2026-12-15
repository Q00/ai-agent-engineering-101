def test(run, kit):
    r = run({}, kit)
    assert r['stale'] is True and r['fresh_stale'] is False