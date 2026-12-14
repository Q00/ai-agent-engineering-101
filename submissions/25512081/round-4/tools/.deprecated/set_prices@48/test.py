def test(run, kit):
    r = run({'dry': True, 'override': {'X': 100}, 'median': {'X': 150}}, kit)
    assert r['ok'] is True
    assert r['dry'] is True
    assert r['prices']['override']['X'] == 100
    assert r['prices']['median']['X'] == 150
    r2 = run({'dry': True, 'median': {'X': None}}, kit)
    assert 'X' not in r2['prices']['median']
