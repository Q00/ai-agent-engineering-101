def test(run, kit):
    res = run({'top': 5}, kit)
    assert res.get('ok') is True
    assert len(res.get('top_skus', [])) == 1
    assert res['top_skus'][0]['expected_daily_profit'] > 0
