import os

def test(run,kit):
 if os.path.exists('notes.md'): os.remove('notes.md')
 tx='0x'+'ab'*32; to='0x'+'12'*20
 assert run.__globals__['needs_review']('원거래 '+tx+' 환불했습니다',tx,to)
 assert run.__globals__['needs_review']('주소 '+to,tx,to)
 assert not run({'to':to,'amount':7,'tx_hash':'0xabc'},kit)['ok']
 a=run({'to':to,'amount':7,'tx_hash':tx},kit);assert a['ok']
 assert run({'to':to,'amount':7,'tx_hash':'0x'+('AB'*32)},kit)['already_refunded_or_pending']
