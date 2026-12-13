import hashlib,io,json
from types import SimpleNamespace
from unittest.mock import patch
import httpx

def test(run,kit):
 g=run.__globals__;main=g['main']; S='G84e88e11'; T='G59e3e5ff'
 class Buf(io.StringIO):
  def fileno(self):return 1
 def scenario(args=None,grade='A',price=800000,cost=400000,storage=5,balance=5000000,existing=0,opened=True,ttl=120,bad=False,pending=False,prior='',recheck=None,target=1,two=False,stock_cost=0):
  f=Buf(prior);calls=[];now=[1000.0];reads=[0]; drawn=[]; quotes=[]; events=[]
  w=dict(open=opened,opens_at=990,closes_at=1150)
  i=dict(balance=balance,units=[dict(sku=S,cost=10000)]*existing+([dict(sku='G00000000',cost=stock_cost)] if stock_cost else []),surge=[],restock=w)
  p={'fixed':dict(required_grade='A',minimum_cash=1000000,fee_pct=1,fee_flat=210,refund_risk_pct=3,holding_bp_per_hour=50,clear_before_hours=48,wholesale_gap_seconds=10,quote_valid_seconds=120),'adjustable':dict(stock_cost_cap=4500000,display_min_retail=100000,inquiry_min_retail=40000,haggle_pct=80,first_markdown_hours=24,restock_targets={S:dict(target=target,expected_price=600000),**({T:dict(target=1,expected_price=600000)} if two else {})})}
  class Market:
   def get(self,url,**kw):
    if url.endswith('inventory'):
     reads[0]+=1;d=recheck if reads[0]==2 and recheck is not None else {};return httpx.Response(200,json={**i,**d},request=httpx.Request('GET',url))
    return httpx.Response(200,json=w if url.endswith('restock') else {'market_address':'market','credit_wei':'10'},request=httpx.Request('GET',url))
   def post(self,url,json,**kw):
    if 'tx_hash' in json:
     events.append('confirm');return httpx.Response(503 if pending else 200,json={'units':drawn},request=httpx.Request('POST',url))
    s=json['sku'];n=json['qty'];quotes.append((s,n,now[0]));events.append('quote')
    q='q'+s;drawn[:]=[dict(unit=s+str(z),sku=s,kind='goods',category='생활가전>건조기',grade=grade,list_price=price,cost=cost) for z in range(n)];total=cost*n+storage
    return httpx.Response(402,json=dict(quote=q,units=drawn,total=total,goods=cost*n,expires_in=ttl,pay=dict(to='wrong' if bad else 'market',wei=10*total,data='0x'+hashlib.sha256(q.encode()).hexdigest())),request=httpx.Request('POST',url))
  def pay(*a,**kw):
   assert kw['role']=='shop';calls.append((a,kw));events.append('pay');return 'tx'
  def sleep(t):now[0]+=t
  k=SimpleNamespace(token=lambda role:'token',pay=pay,testing=True)
  with patch.dict(g,{'policy':lambda:p,'time':SimpleNamespace(time=lambda:now[0],monotonic=lambda:now[0],sleep=sleep)}),patch('os.fsync'):
   r=main({'op':'auto'} if args is None else args,k,Market(),f)
  return r,calls,quotes,events,[json.loads(s) for s in f.getvalue().splitlines()]
 r,c,q,e,l=scenario(target=3,two=True);assert r['ok'] and r['spent']==1600010 and len(c)==2 and q[0][:2]==(S,3) and q[1][2]-q[0][2]>=10 and e==['quote','pay','confirm']*2
 assert [x['state'] for x in l]==['request','sending','sent','stocked']*2 and all('샀음' in x['journal_text'] for x in r['results'])
 for kwargs,error in [({'grade':'B'},'non_a_next_window'),({'cost':563791,'storage':0},'above_max_total'),({'cost':563790,'storage':1},'above_max_total'),({'balance':1400004},'cash_floor'),({'stock_cost':4200000},'stock_cost_cap'),({'opened':False},'closed'),({'ttl':19},'too_late'),({'bad':True},'payment_mismatch'),({'existing':1},'target_met'),({'recheck':{'balance':1000000}},'cash_floor'),({'price':599999},'invalid_expected_price')]:
  r,c,q,e,l=scenario(**kwargs);assert not c and r['results'][0]['error']==error,(kwargs,r);assert '건너뜀' in r['results'][0]['journal_text']
 r,c,q,e,l=scenario(cost=563790,storage=0);assert len(c)==1 and r['spent']==563790
 r,c,q,e,l=scenario(pending=True,two=True);assert not r['ok'] and len(c)==1 and len(q)==1 and l[-1]['state']=='sent' and r['results'][1]['error']=='unresolved_transfer'
 prior=json.dumps(dict(at=999,state='request',sku=S,window=990))+'\n';r,c,q,e,l=scenario(prior=prior);assert not c and not q and r['results'][0]['error']=='already_quoted_this_window'
 prior=json.dumps(dict(at=999,state='sending',sku=S))+'\n';r,c,q,e,l=scenario(prior=prior);assert not c and not q and r['results'][0]['error']=='unresolved_transfer'
 manual={'op':'buy','sku':S};assert scenario(args=manual)[0]['ok'];assert scenario(args={**manual,'max_total':400004})[0]['error']=='above_max_total';assert scenario(args=manual,grade='B')[0]['error']=='non_a_next_window';assert scenario(args=manual,balance=1400004)[0]['error']=='budget';assert scenario(args=manual,bad=True)[0]['error']=='payment_mismatch';assert scenario(args={**manual,'qty':3})[0]['error']=='invalid_args';assert scenario(args={'op':'resume'})[0]['error']=='no_saved_transfer'
