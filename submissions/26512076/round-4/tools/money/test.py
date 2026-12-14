def test(run, kit):
    a=run({'op':'calculate','credit_wei':10**15,'tok_rw':'5000'},kit)
    assert a['wei']==str(5000*10**18) and a['credits']=='5000000'
    b=run({'op':'calculate','credit_wei':10**15,'credits':'5000000','price':20000,'cost':19800,'market_fee_bps':100,'network_fee_credits':420},kit)
    assert b['tok_rw']=='5000' and b['seller_fee']==410 and b['net']==19590 and b['profit']==-210
