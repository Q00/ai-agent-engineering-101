def test(run,kit):
 import os,json
 tx='0x'+'ab'*32; to='0x'+'12'*20
 assert not run({'to':to,'amount':7,'tx_hash':'bad'},kit)['ok']
 with open('refunds.json','w') as f: json.dump([{'original_tx_hash':tx,'to':to,'amount':7,'state':'sent','refund_tx_hash':'0x123'}],f)
 assert run({'to':to,'amount':7,'tx_hash':tx},kit)['already_refunded_or_pending']
 assert run({'to':to,'amount':7,'tx_hash':'0x'+'cd'*32},kit)['already_refunded_or_pending']
