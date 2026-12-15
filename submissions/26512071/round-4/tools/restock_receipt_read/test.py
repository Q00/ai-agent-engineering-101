def test(run,kit):
    assert kit.testing
    assert run({},kit)=={'status':'test_no_io'}
    assert run({'seq':1},kit)=={'status':'test_no_io'}
