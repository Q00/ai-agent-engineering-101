def test(run, kit):
    r=run({'file':'safety.json'},kit)
    assert 'content' in r
    r=run({'file':'forge_hints.md'},kit)
    assert 'content' in r
