def test(run, kit):
    assert kit.testing
    assert run({},kit)=={'status':'test_no_io'}
