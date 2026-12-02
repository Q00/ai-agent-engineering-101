import hashlib,io,json
from types import SimpleNamespace as N
from unittest.mock import patch
S='G4e4eabdb';T='G11111111'
class R:
 def __init__(self,x,s=200):self.x=x;self.status_code=s
 def json(self):return self.x
 def raise_for_status(self):assert self.status_code==200
def test(run,kit):
 g=run.__globals__;assert run({},N(testing=True))['error']=='use_isolated_test'
 assert '컴퓨터/비디오게임>컴퓨터/비디오게임>컴퓨터'.startswith(g['C']) and not '식품>과자'.startswith(g['C']) and '컴퓨터>' not in g['C']
 def scene(*,cost=400000,extra=130000,retail=808200,expected=558140,cap=6000000,existing=0,latest=None,balance=5000000,grade='A',open_=True,ttl=120,bad=False,pending=False,manual=False,review=False,multi=False,guard=None):
  t=[101.];w=dict(open=open_,opens_at=100,closes_at=280);units=[dict(sku='G00000000',cost=existing)] if existing else [];reads=[0];pays=[];quotes=[];confirm=[];pending_units={};f=io.StringIO()
  v=dict(required_grade='A',minimum_cash=1000000,fee_pct=1,fee_flat=210,wholesale_gap_seconds=10,quote_valid_seconds=120,review_buy_cost=500000,first_markdown_pct_of_retail=90);v.update(guard or {})
  targets={S:dict(target=3 if multi else 1,expected_price=expected)}
  if multi:targets={T:dict(target=1,expected_price=expected),**targets}
  adj=dict(stock_cost_cap=cap,display_min_retail=100000,inquiry_min_retail=40000,restock_targets=targets)
  p=dict(fixed=v,adjustable=adj)
  class C:
   def get(self,path,**kw):
    x=path.rsplit('/',1)[-1]
    if x=='restock':return R(w)
    if x=='chain':return R(dict(market_address='market',credit_wei=10))
    assert x=='inventory';reads[0]+=1
    inv=dict(balance=balance,units=list(units),restock=w,surge=[])
    if reads[0]==2 and latest is not None:inv.update(latest)
    return R(inv)
   def post(self,path,json,**kw):
    if 'tx_hash' in json:
     confirm.append(json['quote']);u=pending_units[json['quote']]
     if pending and len(confirm)==1:return R({},503)
     units.append(u);return R(dict(units=[u]))
    assert json['qty']==1;sku=json['sku'];quotes.append((sku,t[0]));q='q'+str(len(quotes));u=dict(sku=sku,unit=q,kind='goods',category='생활가전>냉장고',grade=grade,cost=cost,list_price=retail);pending_units[q]=u
    total=cost+extra;return R(dict(quote=q,units=[u],goods=cost,total=total,expires_in=ttl,pay=dict(to='wrong' if bad else 'market',wei=10*total,data='0x'+hashlib.sha256(q.encode()).hexdigest())),402)
  c=C()
  def pay(to,wei,data,role):
   assert to=='market' and wei==10*(cost+extra) and role=='shop';pays.append(wei);return 'tx'+str(len(pays))
  k=N(token=lambda role:'fake',pay=pay,testing=True)
  def call(args=None):
   args=args or dict(op='buy' if manual else 'auto',**({'sku':T} if manual else {}),**({'reviewed':[T if manual else S]} if review else {}))
   def write(out,**x):out.seek(0,2);out.write(json.dumps(dict(at=t[0],**x))+'\n')
   with patch.dict(g,{'policy':lambda:p,'log':write,'time':N(time=lambda:t[0],monotonic=lambda:t[0],sleep=lambda sec:t.__setitem__(0,t[0]+sec))}),patch.object(g['Path'],'open',side_effect=AssertionError('file')):
    return g['main'](args,k,c,f)
  return call,pays,quotes,t,confirm
 def result(r):return r.get('results',[r])[0]
 def check(reason,**kw):
  f,p,q,_,_=scene(**kw);r=result(f());assert r['error']==reason and not p,r;return r,q
 f,p,q,_,_=scene(existing=5600000);r=result(f());assert r['ok'] and r['total']==530000 and r['goods']==400000 and len(p)==1,r
 check('stock_cost_cap',existing=5600001)
 r,_=check('stock_cost_cap',existing=5600000,latest={'units':[dict(sku='G00000000',cost=5600001)]});assert r['rechecked']
 check('cash_floor',balance=1529999)
 r,_=check('cash_floor',latest={'balance':1529999});assert r['rechecked']
 f,p,_,_,_=scene(balance=1530000);assert result(f())['ok'] and p
 for x in (True,6000000.0,1999999,10000001):
  _,q=check('supply_policy_guard',cap=x);assert not q
 for x in (2000000,8000000,10000000):
  f,p,_,_,_=scene(cap=x);assert result(f())['ok'] and p
 _,q=check('supply_policy_guard',guard={'minimum_cash':999999});assert not q
 f,p,_,_,_=scene(cost=522349,review=True);r=result(f());assert r['ok'] and r['max_goods']==522349 and r['total']>r['max_goods'] and len(p)==1,r
 check('above_max_goods',cost=522350,review=True)
 f,p,_,_,_=scene(manual=True,cost=537125,review=True);r=f();assert r['ok'] and r['max_goods']==689897 and len(p)==1,r
 check('above_max_goods',manual=True,cost=689898,review=True)
 check('expert_review_required',manual=True,cost=500000)
 check('closed',open_=False);check('payment_mismatch',bad=True);check('too_late',ttl=19)
 f,p,q,t,_=scene(grade='B');r=result(f());assert r['error']=='non_a_wait' and len(q)==1;assert result(f())['error']=='non_a_wait' and len(q)==1;t[0]=r['retry_at'];assert result(f())['error']=='non_a_next_window' and len(q)==2;assert result(f())['error']=='already_quoted_this_window' and len(q)==2 and not p
 f,p,q,_,_=scene(multi=True);r=f();assert r['ok'] and [x[0] for x in q]==[S,S,S,T] and all(b[1]-a[1]>=10 for a,b in zip(q,q[1:])) and len(p)==4 and r['spent']==2120000,r
 f,p,q,_,confirm=scene(pending=True);assert result(f())['error']=='confirm_pending';assert result(f())['error']=='unresolved_transfer';assert f({'op':'resume'})['ok'] and len(p)==1 and len(q)==1 and len(confirm)==2
 f,p,q,_,_=scene(manual=True);assert f(dict(op='buy',sku=T,max_total=480000))['error']=='legacy_max_total_not_supported' and not p and not q
