def test(run, kit):
    r = run({'median': {'testsku': 1234}}, kit)
    assert r.get('ok') is True
    assert r['prices']['median'].get('testsku') == 1234
    run({'median': {'testsku': None}}, kit)
    return True
