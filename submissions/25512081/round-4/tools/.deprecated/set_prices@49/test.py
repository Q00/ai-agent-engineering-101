def test(run, kit):
    r = run({'median': {'X': 100}, 'override': {'Y': 50}, 'dry': True}, kit)
    assert r['ok'] and r['dry'] is True
    assert r['prices']['median']['X'] == 100
    assert r['prices']['override']['Y'] == 50
    r2 = run({'override': {'Y': None}, 'dry': True}, kit)
    assert 'Y' not in r2['prices']['override']
    return True
