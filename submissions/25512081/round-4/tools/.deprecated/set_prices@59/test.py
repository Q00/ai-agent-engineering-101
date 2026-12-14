def test(run, kit):
    r = run({'dry': True, 'median': {'X1': 100}, 'override': {'X1': None}}, kit)
    assert r['ok'] and r['dry']
    assert r['prices']['median']['X1'] == 100
    assert 'X1' not in r['prices'].get('override', {})
    return True
