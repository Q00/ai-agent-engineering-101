def test(run, kit):
    r = run({'override': {'X1': 1234}, 'median': {'X1': 2000}, 'dry': True}, kit)
    assert r['ok'] and r['dry']
    assert r['prices']['override']['X1'] == 1234
    assert r['prices']['median']['X1'] == 2000
    r2 = run({'override': {'X1': None}, 'dry': True}, kit)
    assert 'X1' not in r2['prices']['override']
    return True
