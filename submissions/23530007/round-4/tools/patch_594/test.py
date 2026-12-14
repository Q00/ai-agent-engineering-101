def test(run, kit):
    r = run({'apply': False}, kit)
    assert r.get('status') in ('ok-dry', 'already'), r