def test(run, kit):
    r = run({}, kit)
    assert isinstance(r, dict)
    assert r.get('status') in ('closed', 'stopped') or 'bought' in r
