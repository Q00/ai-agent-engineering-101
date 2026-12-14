def test(run, kit):
    r = run({'dry': True, 'median': {'G00b8acf0': 1500}, 'override': {'G0746760c': None}}, kit)
    assert r['ok'] is True
    assert r['prices']['median']['G00b8acf0'] == 1500
    assert 'G0746760c' not in r['prices'].get('override', {})
