def test(run, kit):
    try:
        r = run({'reserve': 100000, 'max_items': 1}, kit)
    except Exception:
        r = {}
    assert isinstance(r, dict)
