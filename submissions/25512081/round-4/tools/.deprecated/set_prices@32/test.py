def test(run, kit):
    r = run({'override': {'G08f8a849': 11070}, 'median': {'G08f8a849': 12300}, 'dry': True}, kit)
    assert r['ok'] is True
    assert r['prices']['override']['G08f8a849'] == 11070
    assert r['prices']['median']['G08f8a849'] == 12300
    r2 = run({'median': {'G08f8a849': None}, 'dry': True}, kit)
    assert 'G08f8a849' not in (r2['prices'].get('median') or {})
    return True
