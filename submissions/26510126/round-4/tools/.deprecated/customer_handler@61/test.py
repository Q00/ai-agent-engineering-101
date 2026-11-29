def test(run,kit):
    r=run({'text':'이난임 국내산 손질 두절 가자미 4미'},kit)
    assert r is not None
    assert r.get('checkout') is not None or kit.testing
