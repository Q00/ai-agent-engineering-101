def test(run, kit):
    r = run({'override': {'x': 1000}, 'median': {'x': 1200}, 'dry': True}, kit)
    assert r['ok'] is True
    assert r['prices']['override']['x'] == 1000
    assert r['prices']['median']['x'] == 1200
    r2 = run({'override': {'x': None}, 'dry': True}, kit)
    assert 'x' not in r2['prices']['override']
    return True
