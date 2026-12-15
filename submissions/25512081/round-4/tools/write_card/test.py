def test(run, kit):
    out = run({}, kit)
    assert out.get('written') is True
