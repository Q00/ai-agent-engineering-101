def test(run, kit):
    r = run({'override': {'x1': 1234}, 'median': {'x1': 2000}, 'dry': True}, kit)
    assert r['ok'] is True
    assert r['prices']['override']['x1'] == 1234
    assert r['prices']['median']['x1'] == 2000
    r2 = run({'override': {'x1': None}, 'dry': True}, kit)
    assert 'x1' not in r2['prices']['override']
    return True
