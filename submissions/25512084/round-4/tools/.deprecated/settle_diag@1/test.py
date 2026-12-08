def test(run, kit):
    r = run({'checkout_jwt': 'aaa.bbb.ccc'}, kit)
    assert isinstance(r, dict)
    r2 = run({}, kit)
    assert isinstance(r2, dict)
