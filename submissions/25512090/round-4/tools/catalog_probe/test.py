def test(run, kit):
    out = run({}, kit)
    assert isinstance(out, dict)
    assert 'content_type' in out and 'head_hex' in out
