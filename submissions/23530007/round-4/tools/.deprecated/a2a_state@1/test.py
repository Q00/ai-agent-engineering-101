def test(run, kit):
    r = run({'op': 'check'}, kit)
    assert r['ok'], r
