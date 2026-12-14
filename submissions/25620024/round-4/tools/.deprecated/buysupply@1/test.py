def test(run,kit):
    r=run({'quote':'q-test','to':'0x0000000000000000000000000000000000000001','wei':1,'data':'0x'},kit)
    assert 'tx_hash' in r
