def test(run, kit):
    r = run({}, kit)
    assert not (isinstance(r, dict) and r.get('error') == 'no REP'), r