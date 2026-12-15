def test(run, kit):
    out = run({}, kit)
    assert isinstance(out, dict)
    assert 'hits' in out and 'lines_read' in out
    assert isinstance(out['hits'], list)
    return True
