def test(run,kit):
 from eth_utils import to_checksum_address
 assert to_checksum_address('0x8cf2c9ba64413130e40d0a1d625d1eb855c8562b')=='0x8cF2c9Ba64413130e40d0A1d625D1EB855C8562b' or len(to_checksum_address('0x8cf2c9ba64413130e40d0a1d625d1eb855c8562b'))==42
 c=run.__globals__['check']; shop='0x'+'1'*40; market='0x'+'2'*40; dest='0x'+'3'*40; h='0x'+'a'*64
 tx={'hash':h,'to':shop,'from':dest,'value':hex(5000)}; receipt={'status':'0x1'}
 def go(t=tx,r=receipt,es=None,bs=None,retry=False): return c(t,r,shop,market,1,es or [],bs or [],h,retry)['decision']
 assert go()=='eligible'
 assert go(dict(tx,to=market))=='reject'
 assert go(r={'status':'0x0'})=='reject'
 assert go(es=[{'kind':'settle','data':{'tx_hash':h}}])=='reject'
 p={'type':'refund_pending','source_tx':h}; fail={'type':'refund_failed','source_tx':h}; done={'type':'refund','source_tx':h}
 assert go(bs=[p])=='reject'
 assert go(bs=[done])=='reject'
 assert go(dict(tx,value=hex(30001)))=='reject'
 assert go(bs=[p,fail])=='eligible'
 assert go(bs=[p],retry=True)=='eligible'
 assert go(bs=[p,fail,done],retry=True)=='reject'
 assert go(bs=[p,fail,p])=='reject'
 assert go(dict(tx,hash='0x'+'b'*64))=='reject'
 assert go(dict(tx,from_=dest))=='eligible'
 assert go(dict(tx,value='0x0'))=='reject'
 assert go(dict(tx,**{'from':shop}))=='reject'
 assert run.__globals__['own_sealed']({'kind':'settle','data':{'sealed':True,'shop':'https://x/'}},['https://x'])
