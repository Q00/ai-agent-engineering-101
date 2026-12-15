def test(run, kit):
    r = run({'_t': {'f': '_cg', 'a': [[{'grade': 'A', 'expires_at': 1}], {'shelf_hours': 100}, 'X']}}, kit)
    assert 'error' not in r, r