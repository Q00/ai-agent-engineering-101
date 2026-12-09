def test(run, kit):
    r = run({}, kit)
    assert isinstance(r.get('updated'), bool)
    assert r.get('correct_count') == 1
