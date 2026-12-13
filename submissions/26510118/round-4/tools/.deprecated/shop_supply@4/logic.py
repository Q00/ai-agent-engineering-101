import fcntl,hashlib,json,os,re,time
from pathlib import Path
import httpx
BASE='https://market.ourolabs.ai/api/'
LOG=Path('data/supply.jsonl'); JOURNAL=Path('data/journal.jsonl')
C=('가구/침구>','생활가전>','음향/영상/카메라>','컴퓨터>','냉방/난방>')
SKU=re.compile(r'G[0-9a-f]{8}'); MANUAL=1500000; BATCH=3500000
ERR={'closed':'창 닫힘','too_late':'창 또는 견적 마감 임박','non_a_next_window':'비A','above_max_total':'매입 상한 초과','budget':'현금 또는 진열 상한','budget_changed':'현금 또는 진열 상한 변경','quote_gap':'견적 간격','already_quoted_this_window':'이번 창에서 이미 견적','target_met':'목표 충족','surge':'할증 중','unresolved_transfer':'선행 송금 미확정','confirm_pending':'송금 후 확정 대기','confirm_mismatch':'송금 후 확정 불일치','batch_cap':'호출 결제 한도','trial_stock_limit':'수량 상한','invalid_expected_price':'예상가 또는 산식 검증 실패'}
def fail(s,**k):return dict(ok=False,error=s,**k)
def policy():return json.loads(Path('data/policy.json').read_text())
def log(f,**x):
 f.seek(0,2);f.write(json.dumps(dict(at=time.time(),**x))+'\n');f.flush();os.fsync(f.fileno())
def journal(sku,r,window,testing):
 bought=r.get('ok') is True; reason=r.get('error',''); msg='샀음' if bought else '건너뜀 ('+ERR.get(reason,reason)+')'
 row=dict(at=int(time.time()),kind='snapshot',text=f'자동 보충 {sku}: {msg}',facts=dict(window=window,sku=sku,result='bought' if bought else 'skipped',reason=reason,**{k:r[k] for k in ('total','max_total','qty') if k in r}))
 if not testing:
  b=(json.dumps(row,ensure_ascii=False,separators=(',',':'))+'\n').encode()
  fd=os.open(JOURNAL,os.O_WRONLY|os.O_APPEND|os.O_CREAT,0o600)
  try:
   if os.write(fd,b)!=len(b):raise OSError('journal_short_write')
   os.fsync(fd)
  finally:os.close(fd)
 return row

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
  log(f,state='stocked',sku=x['sku'],quote=x['quote'],tx=x['tx'],total=x['total'],units=ids)
  return dict(ok=True,sku=x['sku'],total=x['total'],qty=len(ids),units=ids,tx=x['tx'])
 def buy(sku,qty,manual_cap,p,auto=None,window=None,remaining=0):
  rr=rows(); last=rr[-1] if rr else {}
  if last.get('state') in ('sending','sent'):return fail('unresolved_transfer')
  v=p['fixed'];adj=p['adjustable'];i=get('inventory');w=i['restock']
  if w['open'] is not True or (auto is not None and (w['opens_at']!=window or w['closes_at']-time.time()<15)):return fail('closed',restock=w)
  count=sum(u['sku']==sku for u in i['units']); limit=2 if auto is None else auto['target']
  if auto is not None:
   qty=limit-count
   if qty<=0:return fail('target_met')
  if count+qty>limit:return fail('trial_stock_limit')
  if any(x['sku']==sku for x in i['surge']) and auto is None:return fail('surge')
  if any(x.get('window')==w['opens_at'] and x.get('sku')==sku for x in rr):return fail('already_quoted_this_window')
  gap=max((x['at']+v['wholesale_gap_seconds']-time.time() for x in rr[-8:] if x.get('state')=='request'),default=0)
  if gap>0:
   if auto is None or gap>v['wholesale_gap_seconds']+1 or w['closes_at']-time.time()<gap+18:return fail('quote_gap')
   time.sleep(gap+0.15)
   if w['closes_at']-time.time()<15:return fail('closed')
  chain=get('chain');start=time.monotonic()
  if auto is not None and w['closes_at']-time.time()<15:return fail('closed')
  log(f,state='request',sku=sku,window=w['opens_at']);r=post(dict(sku=sku,qty=qty))
  if r.status_code==429:
   ws=get('restock');return fail('closed' if ws['open'] is not True else 'quote_gap',status=429)
  if r.status_code!=402 or 'quote' not in r.json():return fail('no_quote',status=r.status_code)
  q=r.json();u=q['units'];total=q['total'];cost=q['goods'];pay=q['pay']
  if len(u)!=qty or len({x['unit'] for x in u})!=qty or any(x['sku']!=sku or x['kind']!='goods' or not x['category'].startswith(C) for x in u):return fail('out_of_scope')
  if any(x['grade']!=v['required_grade'] for x in u):return fail('non_a_next_window',restock=w)
  floor=adj['inquiry_min_retail' if auto is None and a.get('inquiry') is True else 'display_min_retail']
  if type(total) is not int or type(cost) is not int or any(type(x['cost']) is not int or x['cost']<=0 for x in u) or not 0<cost==sum(x['cost'] for x in u)<=total:return fail('invalid_total')
  if any(x['list_price']<floor for x in u):return fail('price_or_margin')
  if auto is not None:
   sale=auto['expected_price']; cap=sale-sale*v['fee_pct']//100-v['fee_flat']-30000
   if cap<=0 or any(sale>x['list_price'] for x in u):return fail('invalid_expected_price')
   if total>cap*qty or any(x['cost']>cap for x in u):return fail('above_max_total',total=total,max_total=cap*qty,qty=qty)
   if total>remaining:return fail('batch_cap',total=total,qty=qty)
  else:
   if total>MANUAL:return fail('invalid_total')
   if total>manual_cap:return fail('above_max_total',total=total,max_total=manual_cap)
   def net(x,pct,hours):
    held=(x['cost']*v['holding_bp_per_hour']*hours+9999)//10000
    price=(x['list_price']*pct+99)//100
    return price*(100-v['fee_pct']-v['refund_risk_pct'])//100-v['fee_flat']-x['cost']-held
   profit=min(min(net(x,adj['haggle_pct'],adj['first_markdown_hours']),net(x,100,v['clear_before_hours'])) for x in u)
   if profit<=0:return fail('price_or_margin',profit=profit)
  def budget(j,changed=False):
   if j['balance']-total<v['minimum_cash']:return 'cash_floor' if auto is not None else ('budget_changed' if changed else 'budget')
   if sum(x['cost'] for x in j['units'])+cost>adj['stock_cost_cap']:return 'stock_cost_cap' if auto is not None else ('budget_changed' if changed else 'budget')
   return None
  why=budget(i)
  if why:return fail(why)
  if pay['to'].lower()!=chain['market_address'].lower() or int(pay['wei'])!=total*int(chain['credit_wei']) or pay['data']!='0x'+hashlib.sha256(q['quote'].encode()).hexdigest():return fail('payment_mismatch')
  end=min(start+v['quote_valid_seconds'],time.monotonic()+q['expires_in'])
  j=get('inventory');w2=j['restock'];why=budget(j,True)
  if why:return fail(why)
  if sum(z['sku']==sku for z in j['units'])+qty>limit:return fail('trial_stock_limit')
  if w2['open'] is not True or w2['opens_at']!=w['opens_at'] or w2['closes_at']-time.time()<15 or end-time.monotonic()<20:return fail('too_late')
  x=dict(sku=sku,quote=q['quote'],total=total,units=[z['unit'] for z in u]);log(f,state='sending',**x)
  x['tx']=k.pay(pay['to'],int(pay['wei']),pay['data'],role='shop');log(f,state='sent',**x)
  return confirm(x)
 op=a.get('op','status'); rr=rows();last=rr[-1] if rr else {}
 if 'max_total' in a and (op!='buy' or type(a['max_total']) is not int or not 0<a['max_total']<=MANUAL):return fail('invalid_max_total')
 if op=='resume':return confirm(last) if last.get('state')=='sent' else fail('no_saved_transfer')
 if op=='status':return dict(ok=True,restock=get('restock'),latest=last)
 if op=='buy':
  sku=a.get('sku','');qty=a.get('qty',1)
  if not isinstance(sku,str) or not SKU.fullmatch(sku) or type(qty) is not int or qty not in (1,2):return fail('invalid_args')
  return buy(sku,qty,a.get('max_total',MANUAL),policy())
 if op!='auto' or set(a)!={'op'}:return fail('invalid_args')
 p=policy();v=p['fixed'];adj=p['adjustable'];targets=adj.get('restock_targets',{})
 if (v['required_grade'],v['minimum_cash'],v['fee_pct'],v['fee_flat'],v['wholesale_gap_seconds'],v['quote_valid_seconds'],adj['stock_cost_cap'])!=('A',1000000,1,210,10,120,4500000):return fail('auto_policy_guard')
 if not isinstance(targets,dict) or any(not SKU.fullmatch(s) or not isinstance(t,dict) or set(t)!={'target','expected_price'} or type(t['target']) is not int or not 1<=t['target']<=3 or type(t['expected_price']) is not int or t['expected_price']<=0 for s,t in targets.items()):return fail('invalid_targets')
 if not targets:return dict(ok=True,results=[],spent=0)
 w=get('restock');out=[];spent=0;stop=False
 for sku,t in targets.items():
  try:r=fail('unresolved_transfer') if stop else fail('closed') if w['open'] is not True else buy(sku,None,None,p,t,w['opens_at'],BATCH-spent)
  except Exception as e:r=fail(type(e).__name__);stop=True
  if r.get('ok') is True:spent+=r['total']
  if r.get('error') in ('confirm_pending','confirm_mismatch','unresolved_transfer'):stop=True
  try:j=journal(sku,r,w['opens_at'],k.testing); saved=not k.testing
  except OSError:j=None;saved=False;stop=True
  out.append(dict(sku=sku,**{x:y for x,y in r.items() if x not in ('sku','tx','restock')},journal_saved=saved,journal_text=j['text'] if j else None))
 return dict(ok=not stop,window=w,spent=spent,results=out)
ERR.update(cash_floor='현금 하한',stock_cost_cap='진열 원가 상한')
def run(args,kit):
 try:
  with LOG.open('a+',encoding='utf8') as f,httpx.Client(timeout=7,trust_env=False) as c:
   fcntl.flock(f,fcntl.LOCK_EX|fcntl.LOCK_NB);return main(args,kit,c,f)
 except Exception as e:return fail(type(e).__name__)
