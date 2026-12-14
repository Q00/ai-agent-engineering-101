def test(run, kit):
    r = run({'override': {'x': 100}, 'median': {'x': 120}, 'dry': True}, kit)
    assert r['ok'] and r['prices']['override']['x'] == 100
    assert r['prices']['median']['x'] == 120
    r2 = run({'median': {'x': None}, 'dry': True}, kit)
    assert 'x' not in (r2['prices'].get('median') or {})
    return True
