def test(run, kit):
    r = run({}, kit)
    assert isinstance(r, dict)
    assert any(k.endswith('.json') or k.endswith('.md') for k in r)
    return {'files': len(r)}
