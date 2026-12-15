def test(run, kit):
    try:
        assert run({}, kit) is not None
    except FileNotFoundError:
        pass
