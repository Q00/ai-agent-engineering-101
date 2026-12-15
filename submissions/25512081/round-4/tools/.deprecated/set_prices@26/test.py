def test(run, kit):
    r = run({'median': {'X1': 1000}}, kit)
    assert r['ok'] and r['prices'].get('median', {}).get('X1') == 1000
    r = run({'override': {'X1': 900}}, kit)
    assert r['prices'].get('override', {}).get('X1') == 900
    r = run({'override': {'X1': None}}, kit)
    assert 'X1' not in r['prices'].get('override', {})
    return True
