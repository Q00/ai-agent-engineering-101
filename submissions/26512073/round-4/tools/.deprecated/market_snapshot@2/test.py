def test(run,kit):
    assert 'error' in run({'kind':'bad'},kit)
    assert run.__globals__['filtered']([{'name':'Samsung DV90'},{'name':'Other'}],'dv90')==[{'name':'Samsung DV90'}]