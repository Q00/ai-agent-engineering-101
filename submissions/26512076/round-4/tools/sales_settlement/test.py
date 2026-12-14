def test(run,kit):
 r=run({'op':'quote','order_id':'l2','sku':'x','price':20000,'cost':19800,'market_fee_bps':100,'network_fee_credits':420},kit);assert r['error']=='loss_expected'
 r=run({'op':'quote','order_id':'k2','sku':'x','price':30000,'cost':10000},kit);assert r['ok'];assert run({'op':'sell','order_id':'k2'},kit)['ok']
 bad=run({'op':'settle','order_id':'k2','order':{'id':'k2'},'checkout_mandate':{'id':'m','order_id':'k2'},'payment_mandate':{'tx_hash':'0x1','fee_tx_hash':'0x2'}},kit);assert bad['error']=='buyer_signature required'
 r=run({'op':'settle','order_id':'k2','order':{'id':'k2'},'checkout_mandate':{'id':'m','order_id':'k2'},'payment_mandate':{'tx_hash':'0x1','fee_tx_hash':'0x2'},'buyer_signature':'0x'+'1'*64},kit);assert r['status']=='simulated' and r['result']['status']=='simulated'
 r=run({'op':'refund','order_id':'k2','refund_amount':100},kit);assert r['status']=='pending'
