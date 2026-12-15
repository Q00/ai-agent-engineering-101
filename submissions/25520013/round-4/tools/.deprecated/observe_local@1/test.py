def test(run, kit):
    result=run({},kit)
    assert 'stock' in result and 'refund_check' in result
