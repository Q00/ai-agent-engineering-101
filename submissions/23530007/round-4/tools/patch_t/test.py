def test(run, kit):
    r = run({'apply': False}, kit)
    assert r.get('ok'), r
    if 'chk' in r:
        assert r['chk'][0] == 1795791755.0 and r['chk'][1] and r['chk'][2] is None, r
