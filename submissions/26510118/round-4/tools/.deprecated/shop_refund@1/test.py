import io,json,hashlib,base64
from unittest.mock import patch
import httpx
from logic import work,R

def test(run,kit):
 class K:
  shop_url='https://shop.test';n=0
  def address(self,role):return '0x'+'1'*40
  def token(self,role):return 'shop-test'
  def canon(self,d):return json.dumps(d,sort_keys=True,separators=(',',':')).encode()
  def pay(self,to,wei,data,role):
   assert (to,wei,role)==(sender,98790,'shop');self.n+=1;return '0x'+'4'*64
 k=K();mine=k.address('shop');sender='0x'+'2'*40;tx='0x'+'3'*64;digest=b'x'*32
 x=dict(order='o',shop=k.shop_url,unit='u',buyer='b',warranty_hours=72)
 y=dict(x,hours_after_sale=3,refunded=0);z=dict(x,tx_hash=tx,amount=100000,shop_fee=1210,checkout_hash=base64.urlsafe_b64encode(digest).decode().rstrip('='))
 def sealed(kind,d):return dict(kind=kind,data=d,salt='s',sealed=hashlib.sha256(b's'+k.canon(d)).hexdigest())
 t=dict(hash=tx,to=mine,**{'from':sender},value=hex(98790),input='0x'+digest.hex(),blockHash='block');r=dict(transactionHash=tx,to=mine,**{'from':sender},status='0x1',blockHash='block')
 rpc={'eth_chainId':hex(450815),'eth_getTransactionByHash':t,'eth_getTransactionReceipt':r,'eth_getBalance':hex(5000000)}
 def handler(req):
  if str(req.url).startswith(R):
   assert 'authorization' not in req.headers
   return httpx.Response(200,json={'result':rpc[json.loads(req.content)['method']]})
  if req.url.path=='/api/chain':return httpx.Response(200,json=dict(rpc=R,chain_id=450815,credit_wei=1,network_fee_credits=420))
  if req.url.path=='/api/ledger':return httpx.Response(200,json=[dict(kind='broken',seq=1,data=x)])
  assert req.url.params['order']=='o' and req.headers['authorization']=='Bearer shop-test'
  return httpx.Response(200,json=[sealed('settle',z),sealed('broken',y)])
 class F(io.StringIO):
  def fileno(self):return 1
 p=dict(warranty_hours=72,fee_pct=1,fee_flat=210,minimum_cash=1000000)
 with httpx.Client(transport=httpx.MockTransport(handler)) as c,patch('logic.policy',return_value=p),patch('logic.rows',return_value=[dict(digest=digest.hex(),id='i',price=100000)]),patch('logic.os.fsync'):
  f=F();a=dict(op='pay',order='o')
  assert work({},k,c)['orders']==['o']
  assert work(dict(op='unsettled',tx=tx),k,c)['state']=='needs_order_and_final_nonsettlement_check' and k.n==0
  r['status']='0x0';assert not work(a,k,c,f)['ok'] and k.n==0
  r['status']='0x1';y['hours_after_sale']=73;assert not work(a,k,c,f)['ok'] and k.n==0
  y['hours_after_sale']=3;rpc['eth_getBalance']=hex(1000000);assert not work(a,k,c,f)['ok'] and k.n==0
  rpc['eth_getBalance']=hex(5000000);assert work(a,k,c,f)['ok']
  assert work(a,k,c,f)['error']=='already_recorded_check_receipt' and k.n==1