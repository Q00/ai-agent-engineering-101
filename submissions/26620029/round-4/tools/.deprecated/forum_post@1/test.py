def test(run, kit):
    if kit.testing:
        return {'posted':False,'text':'시험 모드'}
    r=run({},kit)
    assert isinstance(r,dict)
    return r
