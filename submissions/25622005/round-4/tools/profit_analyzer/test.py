def test(run, kit):
    res = run({'top': 5}, kit)
    assert res['ok'] is True
    assert res['sku_count'] >= 1
    assert len(res['top_skus']) == 1
