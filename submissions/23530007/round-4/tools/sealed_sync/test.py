def test(run, kit):
    r = run({}, kit)
    assert isinstance(r, dict) and 'added' in r and 'last_seq' in r, r
    assert isinstance(r['errors'], list)
