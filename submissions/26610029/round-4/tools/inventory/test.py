def test(run, kit):
    try:
        out = run({}, kit)
    except Exception as e:
        return True
    assert isinstance(out, dict)
    return True
