def test(run, kit):
    r = run({}, kit)
    assert r.get('ok') or 'already' in str(r.get('why')), r
