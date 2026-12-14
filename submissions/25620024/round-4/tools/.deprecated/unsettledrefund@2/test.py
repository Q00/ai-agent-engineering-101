def test(run,kit):
 c=run.__globals__['check']; shop='0x'+'1'*40; market='0x'+'2'*40; dest='0x'+'3'*40; h='0x'+'a'*64
 tx={'hash':h,'to':shop,'from':dest,'value':hex(5000)}; receipt={'status':'0x1'}
 def go(t=tx,r=receipt,es=[],bs=[]): return c(t,r,shop,market,1,es,bs,h)['decision']
 assert go()=='eligible'
 assert go(dict(tx,to=market))=='reject'
 assert go(r={'status':'0x0'})=='reject'
 assert go(es=[{'kind':'settle','data':{'tx_hash':h}}])=='reject'
 assert go(bs=[{'type':'refund_pending','source_tx':h}])=='reject'
 assert go(bs=[{'type':'refund','source_tx':h}])=='reject'
 assert go(dict(tx,value=hex(30001)))=='reject'
 assert go(dict(tx,**{'from':market}))=='reject'
 own=run.__globals__['own_sealed']; urls=['https://shop.example/']
 assert own({'kind':'settle','data':{'sealed':True,'shop':'https://shop.example'}},urls)
 assert not own({'kind':'settle','data':{'sealed':True,'shop':'https://other.example/'}},urls)
 assert not own({'kind':'settle','data':{'sealed':False,'shop':'https://shop.example'}},urls)
