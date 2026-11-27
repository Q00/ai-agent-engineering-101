def test(run, kit):
    r = run({}, kit)
    assert r.get('ok'), r
    assert not r.get('applied')
