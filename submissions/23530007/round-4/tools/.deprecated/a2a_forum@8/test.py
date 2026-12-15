def test(run, kit):
    r = run({}, kit)
    assert r.get('ok') is True, r
    assert r['sample'].startswith('[yms979 덕배네]'), r
