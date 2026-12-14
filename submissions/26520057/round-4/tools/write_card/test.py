def test(run, kit):
    r = run({}, kit)
    assert isinstance(r['items'], int) and isinstance(r['lines'], list)
