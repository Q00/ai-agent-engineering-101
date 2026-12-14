def test(run, kit):
    out=run({},kit)
    assert out.get('ok') is True
    assert out.get('wei',-1) >= 0
    assert out.get('credits') == out['wei']//10**15
