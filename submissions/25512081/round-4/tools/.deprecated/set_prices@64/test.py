def test(run, kit):
    r = run({'override': {'X1': 5}, 'median': {'X1': 9}, 'dry': True}, kit)
    assert r['ok'] is True
    assert r['prices']['override']['X1'] == 5
    assert r['prices']['median']['X1'] == 9
    r2 = run({'median': {'X1': None}, 'dry': True}, kit)
    assert 'X1' not in r2['prices'].get('median', {})
    return True
