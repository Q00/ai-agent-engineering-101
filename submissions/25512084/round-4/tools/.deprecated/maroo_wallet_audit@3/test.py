def test(run, kit):
    r = run({'mode':'selftest'}, kit)
    assert r['ok'] is True and r['check'] is True, r
    assert run({'mode':'nope'}, kit)['ok'] is False
