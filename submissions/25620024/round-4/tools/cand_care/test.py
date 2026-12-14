def test(run,kit):
 tx='0x'+'a'*64
 a=run({'op':'refund_pending','tx_hash':tx,'customer':'시험'},kit)
 assert a['state']=='input_required' and '확인' in a['reply']
 b=run({'op':'refund_pending','tx_hash':tx,'customer':'시험'},kit)
 assert b['data']['tx_hash']==tx
 assert run({'op':'refund_pending','tx_hash':'bad','customer':'시험'},kit)['state']=='input_required'
