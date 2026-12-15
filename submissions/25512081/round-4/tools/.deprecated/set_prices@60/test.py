def test(run, kit):
    r = run({'dry': True, 'median': {'X1': 1234}, 'override': {'X2': 500}}, kit)
    assert r['ok'] is True
    assert r['dry'] is True
    assert r['prices']['median']['X1'] == 1234
    assert r['prices']['override']['X2'] == 500
    r2 = run({'dry': True, 'median': {'X1': None}}, kit)
    assert 'X1' not in r2['prices']['median']
    return True
