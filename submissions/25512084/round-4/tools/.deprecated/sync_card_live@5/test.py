def test(run,kit):
    out=run({'caps_only':True},kit)
    assert isinstance(out,dict) and out.get('ok') is True, out
    assert 'grade_cap' in out
    print('ok',len(out.get('grade_cap',{})))
