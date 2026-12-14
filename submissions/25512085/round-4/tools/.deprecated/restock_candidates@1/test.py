def test(run, kit):
    assert kit.testing
    assert callable(run)
