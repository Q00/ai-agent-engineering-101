def test(run, kit):
    out=run({'to':'0x0000000000000000000000000000000000000001','amount':7206,'reason':'test'},kit)
    assert out['ok'] is True
    assert out['amount']==7206
