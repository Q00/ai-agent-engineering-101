def test(run, kit):
    assert not kit.testing or callable(run)
