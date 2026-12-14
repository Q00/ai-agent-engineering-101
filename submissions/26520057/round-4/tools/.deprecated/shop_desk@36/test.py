def test(run, kit):
    assert callable(run)
    assert run.__name__ == 'run'