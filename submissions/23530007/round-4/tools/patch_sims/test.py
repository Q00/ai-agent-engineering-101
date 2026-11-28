def test(run, kit):
    r = run({'apply': True}, kit)
    assert r.get('ok'), r
    assert r.get('dry') or r.get('already'), r
