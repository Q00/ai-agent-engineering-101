def test(run, kit):
    r = run({'median': {'testsku': 100}}, kit)
    assert r['ok'] is True
    assert r['prices']['median']['testsku'] == 100
    r2 = run({'median': {'testsku': None}}, kit)
    assert 'testsku' not in r2['prices']['median']
    r3 = run({'override': {'testsku': 90}}, kit)
    assert r3['prices']['override']['testsku'] == 90
    r4 = run({'override': {'testsku': None}}, kit)
    assert 'testsku' not in r4['prices']['override']
    return True
