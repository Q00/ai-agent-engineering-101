def test(run,kit):
    assert run({'mode':'selftest'},kit)['ok']
    assert run({'mode':'checkout'},kit)['error']=='unit and iat required'
    assert run({'mode':'checkout','unit':'u-test','iat':123,'until':3724},kit)['error']=='until must be within one hour of iat'
