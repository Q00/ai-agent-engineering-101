def test(run, kit):
    try:
        r = run({}, kit)
        assert r.get('applied') is False
    except FileNotFoundError:
        pass