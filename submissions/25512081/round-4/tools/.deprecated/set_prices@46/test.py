def test(run, kit):
    r = run({'dry': True, 'median': {'G08f8a849': 12300}}, kit)
    assert r['ok'] is True
    assert r['dry'] is True
    assert r['prices']['median']['G08f8a849'] == 12300
    r2 = run({'dry': True, 'override': {'G08f8a849': None}}, kit)
    assert 'G08f8a849' not in r2['prices'].get('override', {})
    return True
