import fcntl,hashlib,json,os,re,time
from pathlib import Path
import httpx
BASE='https://market.ourolabs.ai/api/'
LOG=Path('data/supply.jsonl'); JOURNAL=Path('data/journal.jsonl')
C=('가구/침구>','생활가전>','음향/영상/카메라>','컴퓨터/비디오게임>','냉방/난방>')
SKU=re.compile(r'G[0-9a-f]{8}'); MANUAL_TRANSFER=1500000; BATCH=3500000; FIRST='G4e4eabdb'
def fail(s,**k):return dict(ok=False,error=s,**k)
def policy():return json.loads(Path('data/policy.json').read_text())
def log(f,**x):
 f.seek(0,2);f.write(json.dumps(dict(at=time.time(),**x))+'\n');f.flush();os.fsync(f.fileno())
def journal(sku,r,window,testing):
 bought=r.get('ok') is True;reason=r.get('error','');msg='샀음' if bought else '건너뜀 ('+reason+')'
 row=dict(at=int(time.time()),kind='snapshot',text=f'자동 보충 {sku}: {msg}',facts=dict(window=window,sku=sku,result='bought' if bought else 'skipped',reason=reason,**{k:r[k] for k in ('goods','max_goods','total','qty','retry_at') if k in r}))
 if not testing:
  b=(json.dumps(row,ensure_ascii=False,separators=(',',':'))+'\n').encode()
  fd=os.open(JOURNAL,os.O_WRONLY|os.O_APPEND|os.O_CREAT,0o600)
  try:
   if os.write(fd,b)!=len(b):raise OSError('journal_short_write')
   os.fsync(fd)
  finally:os.close(fd)
 return row['text']
def gate(rows,sku,w,now):
 h=[x for x in rows if x.get('window')==w['opens_at'] and x.get('sku')==sku]
 retried=any(x.get('state')=='request' and x.get('retry') is True for x in h)
 if not h or h[-1]['state']=='stocked':return None,False
 last=h[-1]
 if last['state']!='non_a' or retried:return fail('already_quoted_this_window'),False
 eta=last['retry_at']
 if eta+20>=w['closes_at']:return fail('non_a_next_window'),False
 if now<eta:return fail('non_a_wait',retry_at=eta),False
 return None,True
def main(a,k,c,f):
 h={'Authorization':'Bearer '+k.token('shop')}
 def get(x):
  r=c.get(BASE+x,headers=h);r.raise_for_status();return r.json()
 def post(b):return c.post(BASE+'supply',headers=h,json=b)
 def rows():
  f.seek(0);return [json.loads(s) for s in f]
 def confirm(x):
  r=post(dict(quote=x['quote'],tx_hash=x['tx']))
  if r.status_code!=200:return fail('confirm_pending',status=r.status_code,tx=x['tx'])
  ids=[u['unit'] for u in r.json()['units']]
  if len(ids)!=len(x['units']) or set(ids)!=set(x['units']):return fail('confirm_mismatch',tx=x['tx'])
  log(f,state='stocked',**{y:x[y] for y in ('sku','quote','tx','total','goods','max_goods','units','window') if y in x})
  return dict(ok=True,sku=x['sku'],total=x['total'],qty=len(ids),units=ids,tx=x['tx'],**{y:x[y] for y in ('goods','max_goods') if y in x})
 def buy(sku,p,auto=None,window=None,remaining=0):
  rr=rows();last=rr[-1] if rr else {}
  if last.get('state') in ('sending','sent'):return fail('unresolved_transfer')
  v=p['fixed'];adj=p['adjustable'];i=get('inventory');w=i['restock'];now=time.time()
  if w['open'] is not True or (window is not None and w['opens_at']!=window):return fail('closed',restock=w)
  if w['closes_at']-now<20:return fail('too_late',restock=w)
  target=adj.get('restock_targets',{}).get(sku,{})
  limit=target.get('target',1)
  if sum(u['sku']==sku for u in i['units'])>=limit:return fail('target_met')
  if any(x['sku']==sku for x in i['surge']) and auto is None:return fail('surge')
  blocked,retry=gate(rr,sku,w,now)
  if blocked:return blocked
  gap=max((x['at']+v['wholesale_gap_seconds']+0.25-time.time() for x in rr[-24:] if x.get('state')=='request'),default=0)
  if gap>0:
   if auto is None or gap>v['wholesale_gap_seconds']+1 or w['closes_at']-time.time()<gap+20:return fail('quote_gap',retry_at=time.time()+gap)
   time.sleep(gap+0.1)
  chain=get('chain');start=time.monotonic()
  if w['closes_at']-time.time()<20:return fail('too_late')
  mark=dict(sku=sku,window=w['opens_at']);log(f,state='request',retry=retry,**mark);r=post(dict(sku=sku,qty=1))
  if r.status_code==429:
   ws=get('restock');return fail('closed' if ws['open'] is not True else 'quote_gap',status=429)
  if r.status_code!=402 or 'quote' not in r.json():return fail('no_quote',status=r.status_code)
  q=r.json();u=q['units'];total=q['total'];cost=q['goods'];pay=q['pay']
  if len(u)!=1 or any(x['sku']!=sku or x['kind']!='goods' or not x['category'].startswith(C) for x in u):return fail('out_of_scope')
  if any(z.get('quote')==q['quote'] for z in rr if z.get('state') in ('non_a','sending','sent','stocked')):return fail('duplicate_quote')
  if any(x['grade']!=v['required_grade'] for x in u):
   eta=time.time()+v['quote_valid_seconds']+0.25
   log(f,state='non_a',quote=q['quote'],retry_at=eta,**mark)
   return fail('non_a_wait',retry_at=eta) if not retry and eta+20<w['closes_at'] else fail('non_a_next_window')
  floor=adj['inquiry_min_retail' if auto is None and a.get('inquiry') is True else 'display_min_retail'];x=u[0]
  if type(total) is not int or type(cost) is not int or type(x['cost']) is not int or not 0<cost==x['cost']<=total:return fail('invalid_total')
  if type(x['list_price']) is not int or x['list_price']<floor:return fail('price_or_margin')
  sale=target.get('expected_price',x['list_price']*v['first_markdown_pct_of_retail']//100)
  cap=sale-sale*v['fee_pct']//100-v['fee_flat']-30000
  if cap<=0 or sale>x['list_price']:return fail('invalid_expected_price')
  amounts=dict(goods=cost,max_goods=cap,total=total)
  if cost>cap:return fail('above_max_goods',**amounts)
  if total>(remaining if auto is not None else MANUAL_TRANSFER):return fail('batch_cap' if auto is not None else 'transfer_limit',**amounts)
  if cost>=v['review_buy_cost'] and sku not in reviewed:return fail('expert_review_required',**amounts)
  def budget(j):
   if j['balance']-total<v['minimum_cash']:return 'cash_floor'
   if sum(z['cost'] for z in j['units'])+cost>adj['stock_cost_cap']:return 'stock_cost_cap'
  why=budget(i)
  if why:return fail(why,**amounts)
  if pay['to'].lower()!=chain['market_address'].lower() or int(pay['wei'])!=total*int(chain['credit_wei']) or pay['data']!='0x'+hashlib.sha256(q['quote'].encode()).hexdigest():return fail('payment_mismatch')
  end=min(start+v['quote_valid_seconds'],start+q['expires_in'])
  j=get('inventory');w2=j['restock'];why=budget(j)
  if why:return fail(why,rechecked=True,**amounts)
  if sum(z['sku']==sku for z in j['units'])>=limit:return fail('target_met')
  if w2['open'] is not True or w2['opens_at']!=w['opens_at'] or w2['closes_at']-time.time()<15 or end-time.monotonic()<20:return fail('too_late')
  x=dict(**mark,**amounts,quote=q['quote'],units=[z['unit'] for z in u]);log(f,state='sending',**x)
  x['tx']=k.pay(pay['to'],int(pay['wei']),pay['data'],role='shop');log(f,state='sent',**x)
  return confirm(x)
 op=a.get('op','status');rr=rows();last=rr[-1] if rr else {};reviewed=a.get('reviewed',[])
 if not isinstance(reviewed,list) or len(reviewed)>8 or any(not isinstance(s,str) or not SKU.fullmatch(s) for s in reviewed):return fail('invalid_reviewed')
 allowed={'status':{'op'},'resume':{'op'},'buy':{'op','sku','qty','inquiry','reviewed'},'auto':{'op','reviewed'}}
 if 'max_total' in a:return fail('legacy_max_total_not_supported')
 if not isinstance(op,str) or op not in allowed or set(a)-allowed[op]:return fail('invalid_args')
 if op=='resume':return confirm(last) if last.get('state')=='sent' else fail('no_saved_transfer')
 if op=='status':return dict(ok=True,restock=get('restock'),latest=last)
 p=policy();v=p['fixed'];adj=p['adjustable'];targets=adj.get('restock_targets',{});stock_cap=adj['stock_cost_cap']
 if (v['required_grade'],v['minimum_cash'],v['fee_pct'],v['fee_flat'],v['wholesale_gap_seconds'],v['quote_valid_seconds'],v['review_buy_cost'],v['first_markdown_pct_of_retail'])!=('A',1000000,1,210,10,120,500000,90) or type(stock_cap) is not int or not 2000000<=stock_cap<=10000000:return fail('supply_policy_guard')
 if not isinstance(targets,dict) or any(not isinstance(s,str) or not SKU.fullmatch(s) or not isinstance(t,dict) or set(t)!={'target','expected_price'} or type(t['target']) is not int or not 1<=t['target']<=3 or type(t['expected_price']) is not int or t['expected_price']<=0 for s,t in targets.items()):return fail('invalid_targets')
 if op=='buy':
  sku=a.get('sku','');qty=a.get('qty',1)
  if not isinstance(sku,str) or not SKU.fullmatch(sku) or type(qty) is not int or qty!=1 or type(a.get('inquiry',False)) is not bool:return fail('invalid_args')
  return buy(sku,p)
 if not targets:return dict(ok=True,results=[],spent=0)
 w=get('restock');out=[];spent=0;stop=False;etas=[]
 for sku in sorted(targets,key=lambda s:s!=FIRST):
  t=targets[sku]
  for step in range(t['target']):
   try:r=fail('unresolved_transfer') if stop else fail('closed') if w['open'] is not True else buy(sku,p,t,w['opens_at'],BATCH-spent)
   except Exception as e:r=fail(type(e).__name__);stop=True
   if r.get('ok') is True:spent+=r['total']
   if r.get('error') in ('confirm_pending','confirm_mismatch','unresolved_transfer','payment_mismatch','duplicate_quote'):stop=True
   if 'retry_at' in r:etas.append(r['retry_at'])
   try:j=journal(sku,r,w['opens_at'],k.testing);saved=not k.testing
   except OSError:j=None;saved=False;stop=True
   out.append(dict(sku=sku,**{x:y for x,y in r.items() if x not in ('sku','tx','restock')},journal_saved=saved,journal_text=j))
   if stop or not r['ok']:break
 return dict(ok=not stop,window=w,spent=spent,results=out,retry_at=min(etas) if etas and not stop else None)
def run(args,kit):
 if kit.testing:return fail('use_isolated_test')
 try:
  with LOG.open('a+',encoding='utf8') as f,httpx.Client(timeout=7,trust_env=False) as c:
   fcntl.flock(f,fcntl.LOCK_EX|fcntl.LOCK_NB);return main(args,kit,c,f)
 except Exception as e:return fail(type(e).__name__)
