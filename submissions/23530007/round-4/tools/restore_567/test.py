def test(run, kit):
    try:
        r = run({'apply': False}, kit)
        assert r.get('ok')
    except FileNotFoundError:
        pass