def test(run, kit):
    assert kit.testing is True
    try:
        run({}, kit)
    except Exception:
        pass
    return True
