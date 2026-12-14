def test(run, kit):
    res = run({}, kit)
    assert res['snap']['wanting_to_come'] == 52
    assert res['thinking_saved'] >= 1
    assert len(res['top_keywords']) >= 1
    assert len(res['top_skus']) >= 1
