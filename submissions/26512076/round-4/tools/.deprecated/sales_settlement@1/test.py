def test(run,kit):
    import os, tempfile
    # sandbox working directory is isolated; verify required business rules
    r=run({'op':'quote','order_id':'t1','sku':'demo','price':20000,'cost':19800,'extra_cost':0,'market_fee_bps':100,'network_fee_credits':420,'inventory_available':True},kit)
    assert r['ok'] and r['order']['market_fee']==200 and r['order']['network_fee']==210
    assert r['order']['seller_receive']==19590 and r['order']['expected_profit']==-210
    assert run({'op':'sell','order_id':'t1'},kit)['ok']
    assert run({'op':'settle','order_id':'t1'},kit)['ok']
    assert not run({'op':'settle','order_id':'t1'},kit)['ok']
    assert run({'op':'refund','order_id':'t1','refund_amount':20000},kit)['ok']
    assert not run({'op':'refund','order_id':'t1','refund_amount':20000},kit)['ok']
    assert not run({'op':'quote','order_id':'t2','sku':'x','price':100,'cost':1,'inventory_available':False},kit)['ok']
