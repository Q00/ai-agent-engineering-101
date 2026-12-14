def test(run, kit):
    r = run({}, kit)
    assert isinstance(r, dict) and 'village' in r and 'inventory' in r
