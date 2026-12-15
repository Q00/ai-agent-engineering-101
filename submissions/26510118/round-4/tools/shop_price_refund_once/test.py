def test(run,kit):
 g=run.__globals__
 assert g['AMOUNT']==64900 and g['PRICE']-g['QUOTE']==64900 and g['NET']==649000-6700 and g['ORDER']=='o-a7154d6cd71b'
 assert run({'op':'pay','order':g['ORDER'],'amount':1},kit)['error']=='bad_args'
 assert run({'op':'pay','order':'o-000000000000','amount':g['AMOUNT']},kit)['error']=='bad_args'
 assert run({'op':'pay','order':g['ORDER'],'amount':g['AMOUNT'],'to':'0x0'},kit)['error']=='bad_args'
 class T:testing=True
 assert run({'op':'pay','order':g['ORDER'],'amount':g['AMOUNT']},T())['error']=='writes_disabled_in_test'
 W=10**15;S=g['SHOP'];P='0x'+'c'*40
 txs={g['PAY_TX']:({'from':P,'to':S,'value':hex(g['NET']*W)},{'status':'0x1','blockNumber':'0xa'})}
 def rpc(c,m,*p):
  if m=='eth_getBlockByNumber':return {'timestamp':hex(1000)}
  t=txs.get(p[0]);return None if not t else t[0] if m=='eth_getTransactionByHash' else t[1]
 g['rpc']=rpc
 assert g['payer'](None,W,1050)==(P,None)
 assert g['payer'](None,W,1500)==(None,'payment_time_mismatch')
 txs[g['PAY_TX']]=({'from':P,'to':S,'value':hex(649000*W)},{'status':'0x1','blockNumber':'0xa'})
 assert g['payer'](None,W,1000)==(None,'payment_mismatch')
 txs[g['PAY_TX']]=({'from':P,'to':S,'value':hex(g['NET']*W)},{'status':'0x0','blockNumber':'0xa'})
 assert g['payer'](None,W,1000)==(None,'payment_not_successful')
 return True
