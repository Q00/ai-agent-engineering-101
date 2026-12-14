def test(run, kit):
    r = run({'max_items': 1}, kit)
    assert isinstance(r, dict)
