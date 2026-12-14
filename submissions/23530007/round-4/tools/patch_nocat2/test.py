def test(run, kit):
    assert isinstance(run({'apply': False}, kit), dict)
