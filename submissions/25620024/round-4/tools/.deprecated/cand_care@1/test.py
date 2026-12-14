def test(run, kit):
    r=run({'op':'refund_pending','order':'o1','customer':'c1','tx_hash':'0xabc','amount':4169,'item':'티슈'},kit)
    assert r['ok'] and r['status']=='pending'
    r2=run({'op':'refund_pending','order':'o1','customer':'c1','tx_hash':'0xabc','amount':4169,'item':'티슈'},kit)
    assert r2['status']=='already_recorded'
