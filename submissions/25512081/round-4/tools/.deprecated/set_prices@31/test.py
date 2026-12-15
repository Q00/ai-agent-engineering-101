def test(run, kit):
    r = run({'dry': True, 'override': {'x': 100}, 'median': {'x': 120}}, kit)
    assert r['ok'] and r.get('dry')
    assert r['prices']['override']['x'] == 100
    assert r['prices']['median']['x'] == 120
    r2 = run({'dry': True, 'median': {'x': None}}, kit)
    assert 'x' not in r2['prices'].get('median', {})
    return True
