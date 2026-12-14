def test(run, kit):
    r = run({'override': {'G08f8a849': 11070}, 'median': {'G08f8a849': 12300}, 'dry': True}, kit)
    assert r['ok'] is True and r['dry'] is True
    assert r['prices']['override']['G08f8a849'] == 11070
    assert r['prices']['median']['G08f8a849'] == 12300
    r3 = run({'median': {'ZZ': None}, 'dry': True}, kit)
    assert 'ZZ' not in r3['prices']['median']
