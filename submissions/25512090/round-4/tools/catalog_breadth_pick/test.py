def test(run, kit):
    out = run({'categories': ['김치'], 'per_category': 2}, kit)
    if isinstance(out, str):
        import json
        out = json.loads(out)
    assert 'picks' in out and 'count' in out
    return {'ok': True}
