def test(run, kit):
    r = run({'median': {'__test__': 100}}, kit)
    assert r['ok'] is True
    assert r['prices']['median']['__test__'] == 100
    r2 = run({'median': {'__test__': None}}, kit)
    assert '__test__' not in r2['prices'].get('median', {})
    return True
