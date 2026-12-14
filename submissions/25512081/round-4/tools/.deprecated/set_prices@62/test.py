def test(run, kit):
    r = run({'override': {'X1': 100}, 'median': {'X1': 120}, 'dry': True}, kit)
    assert r['ok'] is True
    assert r['prices']['override']['X1'] == 100
    assert r['prices']['median']['X1'] == 120
    r2 = run({'override': {'X1': None}, 'median': {'X1': None}, 'dry': True}, kit)
    assert 'X1' not in r2['prices']['override']
    assert 'X1' not in r2['prices']['median']
    return True
