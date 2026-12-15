def test(run, kit):
    import json
    r = run({'text': 'test', 'data': {}}, kit)
    assert isinstance(r, dict)
    return True
