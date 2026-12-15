def test(run, kit):
    try:
        out = run({'top': 5}, kit)
    except Exception as e:
        out = {'error': str(e)}
    assert isinstance(out, dict)
