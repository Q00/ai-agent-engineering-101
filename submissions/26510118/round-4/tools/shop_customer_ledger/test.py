from logic import customer,append,digest,ours,SEED,JOIN
from io import StringIO

def test(run,kit):
 h='0c'*32;tx='0x'+'3'*64;mine='0x'+'1'*40;src='0x'+'2'*40;bh='0x'+'4'*64;o='o-123456789abc';sku='G12345678'
 d=dict(order=o,checkout_hash=digest(h),tx_hash=tx,amount=10000,shop_fee=310,unit='u',sku=sku,warranty_hours=72,name='시험 냉장고');r={'ts':1800};z=dict(digest=h,price=10000,unit='u',sku=sku,at=1799,claimed_name='시험 손님');t=dict(hash=tx,**{'from':src},to=mine,blockHash=bh,input='0x'+h,value=hex(96900));v=dict(transactionHash=tx,to=mine,**{'from':src},blockHash=bh,status='0x1')
 f=lambda d=d,z=z,t=t,v=v:customer(d,r,z,t,v,10,mine)
 row=f();assert row['name']=='시험 손님' and row['price']==10000 and row['order']==o and tx not in str(row)
 for parts in ({'v':dict(v,status='0x0')},{'t':dict(t,input='0x'+'0'*64)},{'t':dict(t,value=hex(97000))},{'z':dict(z,claimed_name='')},{'d':dict(d,unit='other')},{'d':dict(d,checkout_hash=digest('ab'*32))}):
  try:f(**parts)
  except ValueError:pass
  else:raise AssertionError(parts)
 x=StringIO();sync=lambda _:None
 assert append(x,row,sync) and not append(x,row,sync)
 for bad in [dict(row,order='o-000000000000'),dict(row,name='다른 이름')]:
  try:append(x,bad,sync)
  except ValueError:pass
  else:raise AssertionError('replay')
 assert len(x.getvalue().splitlines())==1 and not run({'after':True},kit)['ok']
 K=type('K',(),{'shop_url':'https://new-shop.trycloudflare.com/.well-known/agent-card.json'})()
 u=ours(K);assert 'https://new-shop.trycloudflare.com' in u and all(s in u for s in SEED)
 assert JOIN.findall('[market] shop joined as Kiro at https://a-b.trycloudflare.com, round 4')==['https://a-b.trycloudflare.com']
 return {'ok':True}