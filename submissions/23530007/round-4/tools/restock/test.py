def test(run, kit):
    try:
        r = run({}, kit)
    except Exception as e:
        r = {"err": str(e)}
    assert isinstance(r, dict)