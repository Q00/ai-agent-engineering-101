def test(run, kit):
    r = run({'override': {'x': 100}, 'median': {'x': 120}, 'dry': True}, kit)
    assert r['ok'] and r['dry'] is True
    assert r['prices']['median']['x'] == 120
    assert r['prices']['override']['x'] == 100
    r2 = run({'median': {'x': None}, 'dry': True}, kit)
    assert 'x' not in r2['prices']['median']
    return True
