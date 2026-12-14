def test(run,kit):
    r=run({'op':'quote','order_id':'loss','sku':'x','price':20000,'cost':19800,'market_fee_bps':100,'network_fee_credits':420},kit)
    assert not r['ok'] and r['error']=='loss_expected'
    r=run({'op':'quote','order_id':'ok','sku':'x','price':30000,'cost':10000,'market_fee_bps':100,'network_fee_credits':420},kit);assert r['ok']
    assert not run({'op':'settle','order_id':'ok'},kit)['ok']
    assert run({'op':'sell','order_id':'ok'},kit)['ok']
    r=run({'op':'settle','order_id':'ok','checkout_mandate':{'id':'m'},'payment_mandate':{'tx_hash':'0x1','fee_tx_hash':'0x2'}},kit);assert r['ok'] and r['result']['status']=='test_only'
    assert not run({'op':'settle','order_id':'ok','checkout_mandate':{},'payment_mandate':{'tx_hash':'0x1','fee_tx_hash':'0x2'}},kit)['ok']