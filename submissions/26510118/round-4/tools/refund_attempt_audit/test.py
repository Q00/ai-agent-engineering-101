import io,json,httpx
from logic import audit,local,payload,C,R

def test(run,kit):
 t='0x'+'1'*64;h='0x'+'2'*64;m='0x'+'a'*40;y='0x'+'b'*40;o='o-123456789abc'
 class File:
  def open(self):return io.StringIO(json.dumps(dict(order=o,state='sending'))+'\n')
 assert local(o,t,File())['matches']==[dict(state='sending',refund=None)]
 class Missing:
  def open(self):raise FileNotFoundError()
 assert local(o,t,Missing())['status']=='missing'
 def handle(req):
  if str(req.url)==C:return httpx.Response(200,json=dict(rpc=R,chain_id=8,credit_wei=10))
  assert str(req.url)==R
  x=json.loads(req.content);method=x['method'];p=x['params']
  if method=='eth_chainId':result='0x8'
  elif method=='eth_blockNumber':result='0x2'
  elif method=='eth_getTransactionReceipt':result=dict(transactionHash=h,blockHash='b',status='0x1',**{'from':m,'to':y})
  else:
   assert method=='eth_getBlockByNumber';n=int(p[0],16)
   result=dict(number=p[0],timestamp=hex(n+10),hash='b',transactions=[dict(hash=h,input=payload(t),value='0x14',**{'from':m,'to':y})] if n==2 and p[1] else [])
  return httpx.Response(200,json={'result':result})
 with httpx.Client(transport=httpx.MockTransport(handle)) as c:
  a=dict(order=o,tx=t,to=y,amount=2,since=12);r=audit(a,m,c,13)
  assert r['ok'] and r['from_block']==1 and not r['more'] and r['matches']==[dict(hash=h,block=2,exact=True,status=1)]
  r=audit(dict(a,block=3),m,c,13);assert not r['matches'] and not r['absence_proves_no_payment']
  assert not audit(dict(a,tx='bad'),m,c,13)['ok']