def test(run, kit):
    r = run({}, kit)
    assert r.get('ok')
    return True