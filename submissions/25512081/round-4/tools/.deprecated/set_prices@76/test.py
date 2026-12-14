def test(run, kit):
    r = run({'override': {'A1': 1000}, 'median': {'A1': 1200}, 'dry': True}, kit)
    assert r['ok'] is True
    assert r['prices']['median']['A1'] == 1200
    assert r['prices']['override']['A1'] == 1000
    r2 = run({'median': {'A1': None}, 'dry': True}, kit)
    assert r2['ok'] is True
    assert 'A1' not in r2['prices'].get('median', {})
    return True
