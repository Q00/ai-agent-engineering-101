import os

def test(run,kit):
 if os.path.exists('notes.md'): os.remove('notes.md')
 tx='0x'+'ab'*32; to='0x'+'12'*20
 assert not run({'to':to,'amount':7,'tx_hash':'0xabc'},kit)['ok']
 a=run({'to':to,'amount':7,'tx_hash':tx},kit);assert a['ok']
 b=run({'to':to,'amount':7,'tx_hash':'0x'+('AB'*32)},kit);assert b['already_refunded_or_pending']
