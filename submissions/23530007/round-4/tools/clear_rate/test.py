def test(run, kit):
    r = run({}, kit)
    assert r.get('ok') and 'private6' in r, r
    return True