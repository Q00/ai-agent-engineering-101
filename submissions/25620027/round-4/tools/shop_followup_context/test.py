def test(run,kit):
    assert run({},kit)['mode']=='same-task product facts without checkout'
