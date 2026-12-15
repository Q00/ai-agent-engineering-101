import hashlib,io,json
from unittest.mock import patch
import httpx
from logic import main
P={'fixed':dict(required_grade='A',minimum_cash=1000000,fee_pct=1,fee_flat=210,refund_risk_pct=3,holding_bp_per_hour=50,clear_before_hours=48,wholesale_gap_seconds=10,quote_valid_seconds=120),'adjustable':dict(stock_cost_cap=2000000,display_min_retail=100000,inquiry_min_retail=40000,haggle_pct=80,first_markdown_hours=24)}
SKU='G84e88e11'
class Buf(io.StringIO):
 def fileno(self):return 1

def test(run,kit):
 def scenario(grade='A',price=800000,balance=5000000,existing=0,opened=True,ttl=120,badpay=False,pending=False,prior=''):
  f=Buf(prior);calls=[];ts=1000
  w=dict(open=opened,opens_at=990,closes_at=1150)
  i=dict(balance=balance,units=[dict(sku='other',cost=existing)] if existing else [],restock=w,surge=[])
  u=dict(sku=SKU,kind='goods',category='생활가전>건조기',grade=grade,list_price=price,cost=510000,unit='u1')
  data='0x'+hashlib.sha256(b'q').hexdigest();n=510210
  q=dict(quote='q',units=[u],total=n,goods=u['cost'],expires_in=ttl,pay=dict(to='market' if not badpay else 'other',wei=n*10,data=data))
  class K:
   def token(self,r):assert r=='shop';return 'test'
   def pay(self,to,wei,d,role):
    assert (to,wei,d,role)==('market',n*10,data,'shop');calls.append('pay');return '0xabc'
  def serve(r):
   assert r.url.host=='market.ourolabs.ai'
   path=r.url.path
   if path.endswith('/inventory'):return httpx.Response(200,json=i)
   if path.endswith('/restock'):return httpx.Response(200,json=w)
   if path.endswith('/chain'):return httpx.Response(200,json=dict(market_address='market',credit_wei=10))
   assert path.endswith('/supply')
   b=json.loads(r.content)
   if 'sku' in b:
    assert b==dict(sku=SKU,qty=1);calls.append('quote');return httpx.Response(402,json=q)
   assert b==dict(quote='q',tx_hash='0xabc');calls.append('confirm')
   return httpx.Response(503 if pending and calls.count('confirm')==1 else 200,json=dict(units=[u]))
  with patch('logic.policy',return_value=P),patch('logic.os.fsync'),patch('logic.time.time',return_value=ts),patch('logic.time.monotonic',return_value=ts),httpx.Client(transport=httpx.MockTransport(serve)) as c:
   assert main({'op':'status'},K(),c,f)['ok'] and not calls
   a=dict(op='buy',sku=SKU,inquiry=True);r=main(a,K(),c,f)
   if pending:
    assert r['error']=='confirm_pending' and main(a,K(),c,f)['error']=='unresolved_transfer'
    r=main(dict(op='resume'),K(),c,f)
   if r['ok']:
    assert main(a,K(),c,f)['error']=='already_quoted_this_window'
    assert json.loads(f.getvalue().splitlines()[-1])['state']=='stocked'
   return r,calls
 r,c=scenario();assert r['ok'] and c==['quote','pay','confirm']
 r,c=scenario(pending=True);assert r['ok'] and c==['quote','pay','confirm','confirm']
 for opts,error in [(dict(grade='B'),'non_a_next_window'),(dict(price=700000),'price_or_margin'),(dict(balance=1510209),'budget'),(dict(existing=1490001),'budget'),(dict(opened=False),'closed'),(dict(ttl=10),'too_late'),(dict(badpay=True),'payment_mismatch'),(dict(prior='{"state":"request","at":999,"sku":"other"}\n'),'quote_gap')]:
  r,c=scenario(**opts);assert r['error']==error and 'pay' not in c,(r,c)
