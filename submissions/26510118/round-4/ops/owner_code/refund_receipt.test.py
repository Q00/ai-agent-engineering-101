def test(run,kit):
 g=run.__globals__
 assert run({},kit)['error']=='bad_args' and run({'order':'o-1'},kit)['error']=='bad_args'
 assert run({'order':'o-a55d4a1d30f0','tx':'0x'+'1'*64},kit)['error']=='bad_args'
 class T:testing=True
 assert run({'order':'o-a55d4a1d30f0'},T())['error']=='network_disabled_in_test'
 S=g['SHOP'];C='0x3d4cb31495b354fbc51eb7523f08443b091c9606'
 txs={'0x'+'a'*64:({'from':C,'to':S,'value':hex(344162*10**15)},{'status':'0x1','blockNumber':hex(10)}),
      '0x'+'b'*64:({'from':S,'to':C,'value':hex(344162*10**15)},{'status':'0x1','blockNumber':hex(11)}),
      '0x'+'c'*64:({'from':S,'to':C,'value':hex(3688*10**15)},{'status':'0x1','blockNumber':hex(12)})}
 g['rpc']=lambda c,m,h:None if h not in txs else txs[h][0] if m=='eth_getTransactionByHash' else txs[h][1]
 g['rows']=lambda p:[{'order':'o-a55d4a1d30f0','tx':'0x'+'a'*64,'state':'sent','refund':'0x'+'b'*64},{'order':'o-a55d4a1d30f0','kind':'fee_difference','state':'sent','refund':'0x'+'c'*64}]
 r=g['order_report'](None,'o-a55d4a1d30f0')
 assert r['paid_tokrw']==344162 and r['refunded_tokrw']==347850 and all(x['to_original_payer'] for x in r['refunds']),r
 assert '환불 성공 합계 347,850원' in r['summary'] and '원래 결제 지갑으로' in r['summary']
 assert g['tx_info'](None,'0x'+'d'*64)['status']=='not_on_chain'
 return True
