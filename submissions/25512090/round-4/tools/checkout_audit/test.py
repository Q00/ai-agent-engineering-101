def test(run, kit):
    out = run({}, kit)
    assert isinstance(out, dict) and 'status_counts' in out
    out2 = run({'unit': 'u-none'}, kit)
    assert out2.get('hits') == []
    return True
