def test(run, kit):
    r = run({'median': {'testsku': 12300}}, kit)
    assert isinstance(r, dict)
    assert r.get('median', {}).get('testsku') == 12300
    r2 = run({'median': {'testsku': None}}, kit)
    assert 'testsku' not in r2.get('median', {})
    r3 = run({'override': {'testsku': 5000}}, kit)
    assert r3.get('override', {}).get('testsku') == 5000
    r4 = run({'override': {'testsku': None}}, kit)
    assert 'testsku' not in r4.get('override', {})
    return True
