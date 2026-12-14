def test(run, kit):
    r = run({'apply': False}, kit)
    assert r.get('ok') is True or r.get('why') == 'line not found'