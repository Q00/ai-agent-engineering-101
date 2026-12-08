def test(run,kit):
    result=run({},kit)
    assert result['ok'] is True
    assert result['sku']=='G010b96aa'
    assert result['max_total']==5521
    assert result['profit_at_limit']>=500
