def test(run, kit):
    out = run({'want': 1, 'max_pages': 1}, kit)
    assert isinstance(out, dict)
    assert 'settle_samples' in out or 'error' in out
    return True
