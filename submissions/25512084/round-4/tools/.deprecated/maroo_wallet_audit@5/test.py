def test(run,kit):
    assert run({'mode':'selftest'},kit)=={'ok':True}
    assert not run({'mode':'checkout','iat':123},kit)['ok']
    assert not run({'mode':'checkout','iat':123,'unit':'u-never-issued-test'},kit)['ok']