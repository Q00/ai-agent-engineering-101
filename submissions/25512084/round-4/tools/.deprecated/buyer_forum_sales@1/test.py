def test(run, kit):
    assert kit.testing
    assert isinstance(run({'limit':10},kit), dict)
