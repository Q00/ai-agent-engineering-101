def test(run, kit):
    r = run({'median': {'TESTSKU': 1000}}, kit)
    assert r['ok'] is True
    assert r['prices']['median']['TESTSKU'] == 1000
    r2 = run({'override': {'TESTSKU': 900}}, kit)
    assert r2['prices']['override']['TESTSKU'] == 900
    r3 = run({'median': {'TESTSKU': None}}, kit)
    assert 'TESTSKU' not in r3['prices']['median']
    return True
