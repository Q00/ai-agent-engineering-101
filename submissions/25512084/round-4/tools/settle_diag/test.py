def test(run, kit):
    r = run({'checkout_jwt': 'a.b.c'}, kit)
    assert isinstance(r, dict)
