def test(run, kit):
    r = run({'override': {'x1': 1000}, 'median': {'x1': 1200}, 'dry': True}, kit)
    assert r.get('ok') is True
    assert r['dry'] is True
    assert r['prices']['override']['x1'] == 1000
    assert r['prices']['median']['x1'] == 1200
    r2 = run({'median': {'x1': None}, 'dry': True}, kit)
    assert 'x1' not in r2['prices']['median']
    return True
