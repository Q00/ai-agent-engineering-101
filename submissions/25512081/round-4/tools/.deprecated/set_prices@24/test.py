def test(run, kit):
    r = run({'median': {'x1': 100}}, kit)
    assert r['ok'] is True
    assert r['prices']['median']['x1'] == 100
    r2 = run({'median': {'x1': None}}, kit)
    assert 'x1' not in r2['prices'].get('median', {})
    r3 = run({'override': {'x2': 500}}, kit)
    assert r3['prices']['override']['x2'] == 500
    return True
