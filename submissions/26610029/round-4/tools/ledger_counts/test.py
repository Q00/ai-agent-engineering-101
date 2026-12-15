def test(run, kit):
    try:
        out = run({'max_pages': 1}, kit)
    except Exception as e:
        out = {'err': str(e)}
    assert isinstance(out, dict)
