import hashlib,io,json
from types import SimpleNamespace
from unittest.mock import patch
import httpx
from logic import main
P={'fixed':dict(required_grade='A',minimum_cash=1000000,fee_pct=1,fee_flat=210,refund_risk_pct=3,holding_bp_per_hour=50,clear_before_hours=48,wholesale_gap_seconds=10,quote_valid_seconds=120),'adjustable':dict(stock_cost_cap=2000000,display_min_retail=100000,inquiry_min_retail=40000,haggle_pct=80,first_markdown_hours=24)}
SKU='G84e88e11'
class Buf(io.StringIO):
 def fileno(self):return 1

def test(run,kit):
 def scenario(grade='A',price=800000,balance=5000000,existing=0,opened=True,ttl=120,badpay=False,pending=False,prior='',args=None,recheck=None):
  f=Buf(prior);calls=[];ts=1000;reads=0
  w=dict(open=opened,opens_at=990,closes_at=1150)
  i=dict(balance=balance,units=[dict(sku='other',cost=existing)] if existing else [],restock=w,surge=[])
  u=dict(sku=SKU,kind='goods',category='생활가전>건조기',grade=grade,list_price=price,cost=510000,unit='u1')
  data='0x'+hashlib.sha256(b'q').hexdigest();n=510210
  q=dict(quote='q',units=[u],total=n,goods=u['cost'],expires_in=ttl,pay=dict(to='market' if not badpay else 'other',wei=n*100,data=data))
  def req(r):
   nonlocal reads
   path=r.url.path
   if path=='/api/inventory':
    reads+=1
    return httpx.Response(200,json=dict(i,balance=recheck) if reads>1 and recheck is not None else i)
   if path=='/api/restock':return httpx.Response(200,json=w)
   if path=='/api/chain':return httpx.Response(200,json=dict(market_address='market',credit_wei=100))
   assert path=='/api/supply'
   b=json.loads(r.content)
   if 'sku' in b:
    assert b==dict(sku=SKU,qty=1);calls.append('quote');return httpx.Response(402,json=q)
   calls.append('confirm');assert b==dict(quote='q',tx_hash='tx');return httpx.Response(409 if pending else 200,json=dict(units=[u]))
  def pay(to,wei,got,role):
   assert (to,wei,got,role)==('market',n*100,data,'shop');calls.append('pay');return 'tx'
  fake=SimpleNamespace(token=lambda role:'mock',pay=pay)
  with patch('logic.policy',return_value=P),patch('logic.time.time',return_value=ts),patch('logic.time.monotonic',return_value=ts),patch('logic.os.fsync'),httpx.Client(transport=httpx.MockTransport(req)) as c:
   result=main(dict(op='buy',sku=SKU,**(args or {})) if not args or 'op' not in args else args,fake,c,f)
  return result,calls,f.getvalue()
 success=['quote','pay','confirm']
 for args in ({},dict(max_total=510210),dict(max_total=600000)):
  r,c,rows=scenario(args=args);assert r['ok'] and r['total']==510210 and c==success and 'stocked' in rows
 r,c,rows=scenario(args=dict(max_total=510209));assert r['error']=='above_max_total' and r['total']==510210 and c==['quote'] and 'sending' not in rows
 for cap in (None,True,'510210',510210.0,0,-1,1500001):
  r,c,rows=scenario(args=dict(max_total=cap));assert r['error']=='invalid_max_total' and not c and not rows
 for opts,err in [(dict(grade='B'),'non_a_next_window'),(dict(price=515000),'price_or_margin'),(dict(balance=1510209),'budget'),(dict(existing=1490001),'budget'),(dict(opened=False),'closed'),(dict(ttl=19),'too_late'),(dict(badpay=True),'payment_mismatch'),(dict(recheck=1510209),'budget_changed')]:
  r,c,_=scenario(**opts);assert r['error']==err and 'pay' not in c,(opts,r,c)
 r,c,rows=scenario(pending=True);assert r['error']=='confirm_pending' and c==success
 r,c,_=scenario(prior=rows);assert r['error']=='unresolved_transfer' and not c
 r,c,_=scenario(prior=rows,args=dict(op='resume'));assert r['ok'] and c==['confirm']
 r,c,_=scenario(args=dict(op='status'));assert r['ok'] and not c
 return True
