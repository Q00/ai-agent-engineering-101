def test(run, kit):
    r = run({'mode':'selftest'}, kit)
    assert r['ok'] is True, r
    assert r['check'] is True, r
    bad = run({'mode':'nope'}, kit)
    assert bad['ok'] is False, bad
