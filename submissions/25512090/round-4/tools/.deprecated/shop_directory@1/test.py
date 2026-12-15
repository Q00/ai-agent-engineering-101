def test(run, kit):
    out = run({'max_pages': 1}, kit)
    assert isinstance(out, dict)
    assert 'agents' in out or 'error' in out
    return True
