def test(run,kit):
    assert run({},kit)['status']==200
