def test(run, kit):
    r = run({'apply': True}, kit)
    assert r['applied'] is False