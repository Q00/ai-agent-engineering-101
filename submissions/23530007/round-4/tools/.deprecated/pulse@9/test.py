def test(run, kit):
    r = run({}, kit)
    assert 'plan' in r and 'target' in r
    assert r['target'] >= 200000
    assert isinstance(r['plan'], list)
