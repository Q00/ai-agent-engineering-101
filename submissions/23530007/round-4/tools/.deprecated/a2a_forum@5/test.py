def test(run, kit):
    r = run({}, kit)
    assert r.get('ok'), r
    assert '1위' not in r['sample']