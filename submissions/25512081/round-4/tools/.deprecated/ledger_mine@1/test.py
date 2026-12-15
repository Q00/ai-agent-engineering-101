def test(run, kit):
    out = run({'limit': 3}, kit)
    assert isinstance(out, dict), out
