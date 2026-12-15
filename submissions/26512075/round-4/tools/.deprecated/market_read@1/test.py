def test(run, kit):
    try:
        run({'path':'//evil'},kit)
        assert False
    except ValueError:
        pass