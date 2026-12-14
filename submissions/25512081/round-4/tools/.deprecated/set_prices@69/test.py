def test(run, kit):
    r = run({'dry': True, 'median': {'G08f8a849': 12300}, 'override': {'Ge7c7a1f6': None}}, kit)
    assert r['ok'] is True
    assert r['prices']['median']['G08f8a849'] == 12300
    assert 'Ge7c7a1f6' not in r['prices'].get('override', {})
    return True
