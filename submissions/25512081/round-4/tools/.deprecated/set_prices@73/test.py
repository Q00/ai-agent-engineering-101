def test(run, kit):
    r = run({'override': {'G1': 5}, 'median': {'G1': 7}, 'dry': True}, kit)
    assert r['ok'] is True
    assert r['prices']['median']['G1'] == 7
    assert r['prices']['override']['G1'] == 5
    r2 = run({'median': {'G1': None}, 'dry': True}, kit)
    assert 'G1' not in r2['prices'].get('median', {})
    return True
