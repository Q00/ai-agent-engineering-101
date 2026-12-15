import os

def test(run,kit):
    p='notes.md'
    if os.path.exists(p): os.remove(p)
    a=run({'to':'0x0000000000000000000000000000000000000001','amount':7,'reason':'test','tx_hash':'0xabc'},kit)
    assert a['ok'] is True
    b=run({'to':'0x0000000000000000000000000000000000000001','amount':7,'reason':'test','tx_hash':'0xabc'},kit)
    assert b.get('already_refunded') is True
