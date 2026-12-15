def test(run, kit):
    out = run({'limit': 3}, kit)
    assert isinstance(out, dict)
    assert out['count'] >= 0
    assert len(out['rows']) <= 3
    return True
