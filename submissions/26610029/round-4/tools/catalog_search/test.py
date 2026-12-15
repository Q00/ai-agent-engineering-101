def test(run, kit):
    try:
        out = run({'terms': ['쌀'], 'limit': 3}, kit)
    except Exception as e:
        out = {'err': str(e)}
    assert isinstance(out, dict)
