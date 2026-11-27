def test(run, kit):
    x = run({}, kit)
    assert x.get('written') is True
