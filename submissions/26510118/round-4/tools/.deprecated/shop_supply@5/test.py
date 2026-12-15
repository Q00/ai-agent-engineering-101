import hashlib,io,json
from types import SimpleNamespace
from unittest.mock import patch
import httpx

def test(run,kit):
 g=run.__globals__;main=g['main'];gate=g['gate'];S='G4e4eabdb';T='G59e3e5ff'
 class Buf(io.StringIO):
  def fileno(self):return 1
 def scenario(args=None,grades='AAA',price=800000,cost=400000,storage=5,balance=5000000,opened=True,ttl=120,bad=False,pending=False,prior='',recheck=None,target=1,two=False,stock_cost=0,at=1000):
  f=Buf(prior);calls=[];now=[float(at)];reads=[0];drawn=[];quotes=[];events=[]
  w=dict(open=opened,opens_at=990,closes_at=1170)
  i=dict(balance=balance,units=([dict(sku='G00000000',cost=stock_cost)] if stock_cost else []),surge=[],restock=w)
  p={'fixed':dict(required_grade='A',minimum_cash=1000000,fee_pct=1,fee_flat=210,refund_risk_pct=3,holding_bp_per_hour=50,clear_before_hours=48,wholesale_gap_seconds=10,quote_valid_seconds=120,review_buy_cost=500000),'adjustable':dict(stock_cost_cap=4500000,display_min_retail=100000,inquiry_min_retail=40000,haggle_pct=80,first_markdown_hours=24,restock_targets={**({T:dict(target=1,expected_price=600000)} if two else {}),S:dict(target=target,expected_price=600000)})}
  class Market:
   def get(self,url,**kw):
    if url.endswith('inventory'):
     reads[0]+=1;d=recheck if reads[0]==2 and recheck is not None else {};return httpx.Response(200,json={**i,**d},request=httpx.Request('GET',url))
    return httpx.Response(200,json=w if url.endswith('restock') else {'market_address':'market','credit_wei':'10'},request=httpx.Request('GET',url))
   def post(self,url,json,**kw):
    if 'tx_hash' in json:
     events.append('confirm')
     if not pending:i['units'].extend(drawn);i['balance']-=cost+storage
     return httpx.Response(503 if pending else 200,json={'units':drawn},request=httpx.Request('POST',url))
    s=json['sku'];n=json['qty'];assert n==1;quotes.append((s,n,now[0]));events.append('quote');idx=len(quotes)-1
    q='q'+s+str(idx)+str(at);grade=grades[min(idx,len(grades)-1)]
    drawn[:]=[dict(unit=q,sku=s,kind='goods',category='생활가전>가전',grade=grade,list_price=price,cost=cost)];total=cost+storage
    return httpx.Response(402,json=dict(quote=q,units=drawn,total=total,goods=cost,expires_in=ttl,pay=dict(to='wrong' if bad else 'market',wei=10*total,data='0x'+hashlib.sha256(q.encode()).hexdigest())),request=httpx.Request('POST',url))
  def pay(*a,**kw):
   assert kw['role']=='shop';calls.append((a,kw));events.append('pay');return 'tx'
  def sleep(t):now[0]+=t
  k=SimpleNamespace(token=lambda role:'token',pay=pay,testing=True)
  with patch.dict(g,{'policy':lambda:p,'time':SimpleNamespace(time=lambda:now[0],monotonic=lambda:now[0],sleep=sleep)}),patch('os.fsync'):
   r=main({'op':'auto'} if args is None else args,k,Market(),f)
  return r,calls,quotes,events,f.getvalue()
 r,c,q,e,l=scenario(target=3,two=True);assert r['ok'] and r['spent']==1600020 and [z[0] for z in q]==[S,S,S,T] and all(b[2]-a[2]>=10 for a,b in zip(q,q[1:])) and e==['quote','pay','confirm']*4,(r,q,e)
 r,c,q,e,prior=scenario(grades='BA',two=True);assert len(q)==2 and len(c)==1 and r['retry_at']>1120 and r['results'][0]['error']=='non_a_wait',r
 r,c,q,e,l=scenario(prior=prior,at=1120);assert not q and not c and r['retry_at']>1120,r
 r,c,q,e,used=scenario(prior=prior,at=1121,grades='B');assert len(q)==1 and not c and r['retry_at'] is None,r
 r,c,q,e,l=scenario(prior=used,at=1122);assert not q and not c and r['results'][0]['error']=='already_quoted_this_window',r
 r,c,q,e,l=scenario(prior=prior,at=1121,grades='A');assert len(q)==len(c)==1 and r['spent']==400005,r
 for kwargs,error in [({'cost':563791,'storage':0},'above_max_total'),({'cost':563790,'storage':1},'above_max_total'),({'balance':1400004},'cash_floor'),({'stock_cost':4200000},'stock_cost_cap'),({'opened':False},'closed'),({'ttl':19},'too_late'),({'bad':True},'payment_mismatch'),({'recheck':{'balance':1000000}},'cash_floor'),({'price':599999},'invalid_expected_price'),({'cost':510000},'expert_review_required')]:
  r,c,q,e,l=scenario(**kwargs);assert not c and r['results'][0]['error']==error,(kwargs,r)
 r,c,q,e,l=scenario(cost=563790,storage=0,args={'op':'auto','reviewed':[S]});assert len(c)==1 and r['spent']==563790
 r,c,q,e,l=scenario(pending=True,two=True);assert not r['ok'] and len(c)==1 and len(q)==1 and json.loads(l.splitlines()[-1])['state']=='sent'
 old=json.dumps(dict(at=999,state='request',sku=S,window=990))+'\n';assert not scenario(prior=old)[2]
 manual={'op':'buy','sku':S};assert scenario(args=manual)[0]['ok'];assert scenario(args={**manual,'max_total':400004})[0]['error']=='above_max_total';assert scenario(args={**manual,'qty':2})[0]['error']=='invalid_args';assert scenario(args={'op':'resume'})[0]['error']=='no_saved_transfer'
 assert gate([{'sku':S,'window':990,'state':'non_a','retry_at':1155}],S,{'opens_at':990,'closes_at':1170},1130)[0]['error']=='non_a_next_window'
 return True