def test(run, kit):
    r = run({'override': {'g08f8a849': 13230}, 'median': {'g08f8a849': 14700}}, kit)
    assert r.get('ok') is True
    assert 'median' in r['prices']
    assert 'override' in r['prices']
    r2 = run({'median': {'x_test': None}}, kit)
    assert 'x_test' not in r2['prices']['median']
    return True
