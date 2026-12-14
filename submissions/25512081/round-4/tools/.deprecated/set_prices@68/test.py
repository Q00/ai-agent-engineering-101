def test(run, kit):
    r = run({'override': {'TEST_X': 5}, 'median': {'TEST_X': 7}, 'dry': True}, kit)
    assert r['ok'] is True and r['dry'] is True
    assert r['prices']['median']['TEST_X'] == 7
    assert r['prices']['override']['TEST_X'] == 5
    r2 = run({'median': {'TEST_X': None}, 'dry': True}, kit)
    assert 'TEST_X' not in r2['prices']['median']
    return True
