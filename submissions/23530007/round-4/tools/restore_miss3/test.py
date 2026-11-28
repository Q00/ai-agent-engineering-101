def test(run, kit):
    r = run({'apply': True}, kit)
    assert isinstance(r, dict)