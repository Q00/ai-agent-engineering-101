def test(run, kit):
    r = run({}, kit)
    assert isinstance(r, dict)
    assert 'shelf' in r and 'target' in r['shelf']
    assert isinstance(r['plan'], list)
