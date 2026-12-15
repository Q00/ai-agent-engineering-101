def test(run, kit):
    r = run({'median': {'TESTSKU': 100}}, kit)
    assert r['ok'] is True
    assert r['prices']['median']['TESTSKU'] == 100
    r2 = run({'override': {'TESTSKU': 90}}, kit)
    assert r2['prices']['override']['TESTSKU'] == 90
    assert r2['prices']['median']['TESTSKU'] == 100
    r3 = run({'median': {'TESTSKU': None}, 'override': {'TESTSKU': None}}, kit)
    assert 'TESTSKU' not in r3['prices']['median']
    assert 'TESTSKU' not in r3['prices']['override']
    return True
