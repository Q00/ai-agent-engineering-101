def test(run,kit):
    assert kit.testing is True
    assert callable(run)