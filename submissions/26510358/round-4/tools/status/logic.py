import json,time
from pathlib import Path
import httpx

LIMITS=('max_loss_per_day','max_pay_per_call','max_pay_per_day','min_balance','round_end_estimate')

def norm(x):return str(x or '').rstrip('/').lower()
def ts(x):
 try:return float(x.get('ts',x.get('at',0)))
 except (TypeError,ValueError):return 0

def run(a,k):
 try:
  now=float(a['now']) if k.testing else time.time()
  errors=[]
  def get(p,auth=False):
   if k.testing:return a['fixture'][p]
   r=httpx.get(k.market.rstrip('/')+p,headers={'Authorization':'Bearer '+k.token('shop')} if auth else {},timeout=6);r.raise_for_status();return r.json()
  def file(p,default):
   if k.testing:return a['files'].get(p,default)
   try:return json.loads(Path(p).read_text(encoding='utf8'))
   except FileNotFoundError:return default
  inv=get('/api/inventory',True);units=[u for u in inv['units'] if not(u.get('sold') or u.get('sold_at'))];bal=int(inv['balance']);cost=sum(int(u['cost']) for u in units)
  live=[u for u in units if not u.get('expires_at') or float(u['expires_at'])>now];soon=sum(u.get('kind')=='food' and now<float(u.get('expires_at') or 0)<=now+43200 for u in live)
  rest={}
  try:rest=get('/api/restock',True)
  except Exception:errors.append('restock unavailable')
  own={norm(k.name),norm(k.shop_url)}
  try:own.add(norm(k.address('shop')))
  except Exception:pass
  day=now-(now+32400)%86400
  m=s=today=0;after=-5000;seen=set()
  try:
   for _ in range(16):
    raw=get('/api/ledger?after='+str(after));rows=raw if isinstance(raw,list) else raw.get('entries',raw.get('ledger'))
    if not isinstance(rows,list):raise ValueError('invalid ledger rows')
    if not rows:break
    for row in rows:
     seq=row['seq']
     if seq in seen:continue
     seen.add(seq);at=ts(row)
     if row.get('kind')!='settle' or row.get('round',4)!=4 or at>now+10:continue
     d=row.get('data') or {}
     identities=(d.get('shop_url'),d.get('shop'),d.get('wallet'),d.get('shop_wallet'),d.get('seller_wallet'),d.get('seller'))
     ours=any(norm(v) in own for v in identities)
     if at>=now-3600:m+=1;s+=ours
     if at>=day:today+=ours
    new=max(r['seq'] for r in rows)
    if new<=after:raise ValueError('ledger cursor stalled')
    after=new
   else:raise ValueError('ledger page cap')
  except Exception:errors.append('ledger incomplete');m=s=today=None
  i=c=0
  def count(rows):
   nonlocal i,c
   for x in rows:
    text=x.get('text');d=x.get('data') or {}
    if not(now-3600<=ts(x)<=now+10) or not isinstance(text,str) or not text.strip() or '연결점검' in text or x.get('testing') or x.get('test') or any(key in d for key in ('tx_hash','fee_tx_hash','payment_mandate','checkout_mandate')):continue
    i+=1;r=x.get('reply');parts=(x,x.get('response_data'),r.get('data') if isinstance(r,dict) else None)
    c+=any(isinstance(p,dict) and any(p.get(key) for key in ('checkout_jwt','checkout','checkouts')) for p in parts)
  def decode(lines):
   for line in lines:
    try:
     x=json.loads(line)
     if isinstance(x,dict):yield x
    except ValueError:continue
  if k.testing:count(a.get('customers',[]))
  else:
   try:
    with Path('customers.jsonl').open(encoding='utf8') as f:count(decode(f))
   except FileNotFoundError:pass
  harness=file('harness_check.json',{});problems=harness.get('problems',[])
  def compact(p):
   x=file(p,{})
   return {f:x[f] for f in LIMITS if f in x and isinstance(x[f],(str,int,float))}
  result={'ok':True,'m':m,'i':i,'c':c,'s':s,'today':today,'credits':bal,'book':bal-5000000+cost,'stock':{'lines':len({u['sku'] for u in live}),'units':len(live),'cost':cost,'expires_12h':soon},'agent_limits':compact('agent_limits.json'),'ceilings':compact('owner_limits.json'),'supply':{x:rest[x] for x in ('open','opens_at','closes_at') if x in rest},'harness_at':harness.get('at'),'problems':[str(p)[:110] for p in problems[:5]],'problem_count':len(problems),'owner_messages':'앱 수신함은 호출자에게 별도 전달'}
  if not harness:errors.append('harness unavailable')
  if errors:result.update(ok=False,error='; '.join(errors))
  while len(json.dumps(result,ensure_ascii=False))>1450 and result['problems']:result['problems'].pop()
  return result
 except Exception as e:return {'ok':False,'error':str(e)[:180]}
