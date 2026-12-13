import base64,hashlib,io,json
from unittest.mock import patch
import httpx
import logic
from logic import work,R
def test(run,kit):
 class K:
  shop_url='https://shop.test';n=0
  def address(self,role):return '0x'+'1'*40
  def token(self,role):return 't'
  def canon(self,d):return json.dumps(d,sort_keys=True,separators=(',',':')).encode()
  def pay(self,to,wei,data,role):
   assert (to,wei,role)==(src,98790,'shop');self.n+=1;return 'refund'
 class F(io.StringIO):
  def fileno(self):return 42
 k=K();mine=k.address('shop');src='0x'+'2'*40;other='0x'+'a'*40;tx='0x'+'3'*64;stx='0x'+'4'*64;dh=b'x'*32;sh=b'y'*32
 enc=lambda d:base64.urlsafe_b64encode(d).decode().rstrip('=')
 ck=dict(id='ck',unit='u',sku='G59e3e5ff',price=100000,digest=dh.hex());stock=[{'unit':'u'}]
 x=dict(order='o',shop=k.shop_url,unit='u',sku=ck['sku'],buyer='b',warranty_hours=72,tx_hash=stx,amount=100000,shop_fee=1210,checkout_hash=enc(sh))
 def sealed(kind,d):return dict(kind=kind,data=d,salt='s',sealed=hashlib.sha256(b's'+k.canon(d)).hexdigest())
 def trow(h,who,digest):return dict(hash=h,to=mine,**{'from':who},value=hex(98790),input='0x'+digest.hex(),blockHash='block')
 ts={tx:trow(tx,src,dh),stx:trow(stx,other,sh)}
 def handler(req):
  if str(req.url).startswith(R):
   q=json.loads(req.content);m=q['method'];a=q['params']
   if m=='eth_getTransactionByHash':v=ts[a[0]]
   elif m=='eth_getTransactionReceipt':
    z=ts[a[0]];v=dict(transactionHash=z['hash'],to=mine,**{'from':z['from']},status='0x1',blockHash='block')
   elif m=='eth_getBlockByNumber':v={'transactions':list(ts.values())}
   else:v={'eth_chainId':'0x1','eth_getBalance':hex(5000000),'eth_blockNumber':'0x5'}[m]
   return httpx.Response(200,json={'result':v})
  path=req.url.path
  if path.endswith('/chain'):v=dict(rpc=R,chain_id=1,credit_wei=1,network_fee_credits=210)
  elif path.endswith('/inventory'):v={'units':stock}
  elif path.endswith('/ledger/sealed'):v=[sealed('settle',x),sealed('broken',dict(x,hours_after_sale=3,refunded=0))]
  else:raise AssertionError(path)
  return httpx.Response(200,json=v)
 p=dict(minimum_cash=1000000,fee_pct=1,fee_flat=210,warranty_hours=72)
 with httpx.Client(transport=httpx.MockTransport(handler)) as c,patch.object(logic,'policy',lambda:p),patch.object(logic,'rows',lambda path:[ck]),patch.object(logic.os,'fsync',lambda fd:None):
  f=F();a=dict(op='pay_unsettled',tx=tx,proof_order='o')
  assert work(a,k,c,f)['state']=='hold_unit_in_stock' and k.n==0
  stock.clear();assert work(dict(a,proof_order=None),k,c,f)['state']=='hold_need_sealed_settlement'
  x['tx_hash']=tx;assert work(a,k,c,f)['state']=='already_settled_no_unsettled_refund';x['tx_hash']=stx
  assert work(dict(a,op='unsettled'),k,c)['state']=='eligible' and k.n==0
  assert work(a,k,c,f)['refund']=='refund' and k.n==1
  assert not work(a,k,c,f)['ok'] and k.n==1
  assert work(dict(op='inspect',order='o'),k,c)['to']==other
  assert work(dict(op='inbound',block=4,limit=1),k,c)['candidates'][0]['tx']==tx
