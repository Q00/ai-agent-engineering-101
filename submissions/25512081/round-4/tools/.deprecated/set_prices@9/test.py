def test(run, kit):
    r = run({'median': {'G08f8a849': 12300}}, kit)
    assert r['ok'] and r['prices']['median']['G08f8a849'] == 12300
    r2 = run({'median': {'G08f8a849': None}}, kit)
    assert 'G08f8a849' not in r2['prices']['median']
    return True
