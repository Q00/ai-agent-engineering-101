def test(run, kit):
    r = run({'override': {'G00b8acf0': 1000}, 'median': {'G00b8acf0': 1100}, 'dry': True}, kit)
    assert r['ok'] is True
    assert r['prices']['median']['G00b8acf0'] == 1100
    assert r['prices']['override']['G00b8acf0'] == 1000
    r2 = run({'median': {'G00b8acf0': None}, 'dry': True}, kit)
    assert 'G00b8acf0' not in r2['prices'].get('median', {})
    return True
