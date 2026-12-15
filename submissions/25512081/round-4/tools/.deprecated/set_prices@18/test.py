def test(run, kit):
    r = run({'median': {'testsku': 1234}}, kit)
    assert r['ok'] is True
    assert r['prices']['median']['testsku'] == 1234
    r2 = run({'median': {'testsku': None}}, kit)
    assert 'testsku' not in r2['prices']['median']
    return True
