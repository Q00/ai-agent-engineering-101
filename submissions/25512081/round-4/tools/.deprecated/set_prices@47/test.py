def test(run, kit):
    r = run({'override': {'X1': 1000}, 'median': {'X1': 1200}, 'dry': True}, kit)
    assert r.get('ok') is True
    assert r['prices']['override']['X1'] == 1000
    assert r['prices']['median']['X1'] == 1200
    r2 = run({'median': {'X1': None}, 'dry': True}, kit)
    assert 'X1' not in r2['prices'].get('median', {})
    return True
