def test(run, kit):
    r = run({'median': {'X1': 100}, 'dry': True}, kit)
    assert r['ok'] is True
    assert r['prices'].get('median', {}).get('X1') == 100
    r2 = run({'override': {'Y1': 5}, 'dry': True}, kit)
    assert r2['prices'].get('override', {}).get('Y1') == 5
    r3 = run({'median': {'X1': None}, 'dry': True}, kit)
    assert 'X1' not in r3['prices'].get('median', {})
    return True
