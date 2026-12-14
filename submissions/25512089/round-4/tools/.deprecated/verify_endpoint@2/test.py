def test(run, kit):
    r = run({}, kit)
    assert r['card']['status'] == 200
    assert 'acp' in r
