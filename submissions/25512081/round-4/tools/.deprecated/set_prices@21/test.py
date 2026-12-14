def test(run, kit):
    r = run({'median': {'G08f8a849': 12300}, 'override': {'G08f8a849': 11070}}, kit)
    assert r['ok'] is True
    assert r['prices']['median']['G08f8a849'] == 12300
    assert r['prices']['override']['G08f8a849'] == 11070
    r2 = run({'median': {'G08f8a849': None}}, kit)
    assert 'G08f8a849' not in r2['prices']['median']
    return True
