def test(run, kit):
    r = run({}, kit)
    assert r.get('test') is True, r
    assert 'pend' in r, r
