def test(run, kit):
    first=run({'op':'refund_pending','order':'o1','customer':'c1','tx_hash':'0xabc','amount':4169,'item':'티슈'},kit)
    assert first['state']=='completed'
    assert '확인 중' in first['reply']
    second=run({'op':'refund_pending','order':'o1','customer':'c1','tx_hash':'0xabc','amount':4169,'item':'티슈'},kit)
    assert second['state']=='completed'
    assert '중복' in second['reply'] or '기존' in second['reply']