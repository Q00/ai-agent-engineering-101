def test(run, kit):
    r=run({'kind':'소개'},kit)
    assert r.get('ok') is True or 'wait' in r
