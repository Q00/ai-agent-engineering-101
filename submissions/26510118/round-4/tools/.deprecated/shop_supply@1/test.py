import hashlib,io,json,time
from unittest.mock import patch
import httpx
from logic import main
P={'fixed':dict(required_grade='A',minimum_cash=1000000,fee_pct=1,fee_flat=210,refund_risk_pct=3,holding_bp_per_hour=50,clear_before_hours=48,review_buy_cost=500000,wholesale_gap_seconds=10,quote_valid_seconds=120),'adjustable':dict(stock_cost_cap=2000000,display_min_retail=100000,inquiry_min_retail=40000)}
def test(run,kit):
 import tempfile
 from logic import LOG
 LOG.parent.mkdir(exist_ok=True)
 class K:
  n=0
  def token(self,r):return 'shop-test'
  def pay(self,to,wei,data,role):
   assert to=='market' and role=='shop' and wei==q['total']*10 and data==q['pay']['data'];self.n+=1;return 'test-tx'
 sku='G4e4eabdb';now=int(time.time());u=dict(sku=sku,unit='u',kind='goods',grade='A',category='생활가전>냉장고',cost=400000,list_price=900000)
 i=dict(restock=dict(open=True,opens_at=now-10,closes_at=now+140),surge=[],balance=5000000,units=[])
 q=dict(quote='Q1',total=400000,goods=400000,expires_in=119,units=[u],pay=dict(to='market',wei=4000000,data='0x'+hashlib.sha256(b'Q1').hexdigest()))
 k=K();ok=False;approve=False
 def ep(r):
  if r.url.host=='127.0.0.1':return httpx.Response(200,json={'choices':[{'message':{'content':json.dumps(dict(approve=approve))}}]})
  if r.url.path.endswith('/inventory'):return httpx.Response(200,json=i)
  if r.url.path.endswith('/chain'):return httpx.Response(200,json=dict(credit_wei=10,market_address='market'))
  b=json.loads(r.content)
  if b.get('sku'):return httpx.Response(402,json=q)
  assert b==dict(quote='Q1',tx_hash='test-tx');return httpx.Response(200 if ok else 503,json=dict(units=[u]))
 with patch('logic.policy',return_value=P),patch('logic.os.fsync'),httpx.Client(transport=httpx.MockTransport(ep)) as c:
  class F(io.StringIO):
   def fileno(self):return 0
  a=dict(op='buy',sku=sku)
  def go(f=None):return main(a,k,c,f if f is not None else F())
  i['restock']['open']=False;assert go()['error']=='closed';i['restock']['open']=True
  f=F();u['grade']='B';assert go(f)['error']=='non_a_next_window';u['grade']='A';assert go(f)['error']=='already_quoted_this_window'
  i['balance']=1300000;assert go()['error']=='budget';i['balance']=5000000
  i['units']=[dict(sku='other',cost=1800000)];assert go()['error']=='budget';i['units']=[]
  u['cost']=q['total']=q['goods']=500000;q['pay']['wei']=5000000
  assert go()['error']=='review_not_approved' and k.n==0;approve=True
  f=F();assert go(f)['error']=='confirm_pending' and k.n==1
  assert go(f)['error']=='unresolved_transfer';ok=True
  assert main(dict(op='resume'),k,c,f)['ok'] and k.n==1