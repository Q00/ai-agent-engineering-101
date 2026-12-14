def test(run, kit):
    try:
        r = run({}, kit)
        assert r.get('ok')
    except FileNotFoundError:
        pass