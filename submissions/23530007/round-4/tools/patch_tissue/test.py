def test(run, kit):
    r = run({}, kit)
    assert r.get('ok') or 'why' in r
