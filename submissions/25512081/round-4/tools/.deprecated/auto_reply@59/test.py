def test(run, kit):
    r = run({'text': 'test', 'data': {}}, kit)
    assert isinstance(r, dict)
    assert r.get('defer') is True
    return True
