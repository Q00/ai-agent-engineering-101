def test(run, kit):
    r = run({'file':'forge_hints.md'}, kit)
    assert isinstance(r, dict)
    assert 'content' in r or 'raw' in r
    s = run({'file':'safety.json'}, kit)
    assert isinstance(s, (dict,list))