import os,json,time,fcntl,httpx
S={'Gbdf2bd7b':(2057,2842),'G045659e8':(8331,9180)}
def validate(q,sku,chain,now,received,end):
 try:
  cap,price=S[sku]; u=q['units']; p=q['pay']; total=int(q['total']); ttl=int(q['expires_in'])
  if ttl!=120 or now>=min(received+ttl,end)-5: return None
  if len(u)!=1 or u[0]['sku']!=sku or u[0]['grade']!='B' or not u[0]['unit'] or float(u[0]['expires_at'])<now+25200: return None
  if 'sku' in q and q['sku']!=sku or 'qty' in q and int(q['qty'])!=1: return None
  if not q['quote'] or total<=0 or total>cap or total!=int(q['goods'])+int(q['storage'])+int(q['forum_fees']): return None
  if min(int(q['goods']),int(q['storage']),int(q['forum_fees']))<0: return None
  if int(chain['market_fee_bps'])!=100 or int(chain['network_fee_credits'])!=420: return None
  if not chain['market_address'] or int(chain['credit_wei'])<=0 or p['to'].lower()!=chain['market_address'].lower() or int(p['wei'])!=total*int(chain['credit_wei']): return None
  net=price-total-(price*100//10000+210)-247
  return net if net>=300 else None
 except (KeyError,TypeError,ValueError,IndexError,OverflowError): return None

def execute(env):
 now=env.now(); marker=env.marker()
 if not marker or not marker['start']<=now<=marker['end']: return {'error':'window or approval marker invalid'}
 start,end=marker['start'],marker['end']
 if env.exists(): return {'error':'prior state prevents payment'}
 try:
  chain=env.get('/api/chain'); window=env.get('/api/restock'); inv=env.get('/api/inventory')
  if not window['open'] or window['opens_at']!=start or window['closes_at']!=end: return {'error':'restock mismatch'}
  if int(chain['market_fee_bps'])!=100 or int(chain['network_fee_credits'])!=420: return {'error':'fee mismatch'}
  if not isinstance(inv['units'],list) or any(x.get('sku') in S for x in inv['units']): return {'error':'candidate inventory exists or invalid'}
  quotes=[]; reports=[]
  for i,sku in enumerate(S):
   if i: env.pause(10)
   if env.now()>=end-5: break
   status,q=env.post({'sku':sku,'qty':1}); received=env.now()
   if status==402:
    net=validate(q,sku,chain,received,received,end); reports.append({'sku':sku,'net':net,'status':status})
    if net is not None: quotes.append((net,sku,q,received))
   else: reports.append({'sku':sku,'status':status})
  quotes.sort(key=lambda x:x[0],reverse=True)
  for net,sku,q,received in quotes:
   now=env.now()
   if not start<=now<=end or env.marker()!=marker or env.exists(): return {'error':'approval, window or state changed','quotes':reports}
   if validate(q,sku,chain,now,received,end)!=net: continue
   pending={'status':'pending','sku':sku,'unit':q['units'][0]['unit'],'quote':q['quote'],'total':q['total'],'started_at':now}
   env.save(pending)
   try:
    p=q['pay']; tx=env.pay(p['to'],int(p['wei']),p.get('data','0x'))
    if not isinstance(tx,str) or not tx.startswith('0x') or len(tx)!=66: return {'error':'ambiguous payment; pending retained','quotes':reports}
    pending['tx_hash']=tx; env.save(pending)
    status,body=env.post({'quote':q['quote'],'tx_hash':tx})
    if status!=200: return {'error':'registration failed; pending retained','tx_hash':tx,'status':status,'quotes':reports}
    units=body['units']; got=units[0]; wanted=q['units'][0]
    if len(units)!=1 or any(got[k]!=wanted[k] for k in ('unit','sku','grade','expires_at')) or not got.get('cert'): return {'error':'registration mismatch; pending retained','tx_hash':tx,'quotes':reports}
    env.save({'status':'registered','sku':sku,'unit':got['unit'],'tx_hash':tx,'total':q['total'],'net':net})
    return {'status':'registered','sku':sku,'unit':got['unit'],'tx_hash':tx,'total':q['total'],'net':net,'quotes':reports}
   except Exception as e: return {'error':'payment or registration ambiguous; pending retained','detail':str(e),'quotes':reports}
  return {'error':'no eligible unexpired quote','quotes':reports}
 except Exception as e: return {'error':'verification failed; no further payment','detail':str(e)}

class Live:
 def __init__(self,kit): self.kit=kit; self.h={'authorization':'Bearer '+kit.token('shop')}
 def now(self): return time.time()
 def pause(self,n): time.sleep(n)
 def marker(self):
  try:
   with open('seq-rebuy-live.json') as f: m=json.load(f)
   if m.get('approved') is not True or type(m.get('start')) is not int or type(m.get('end')) is not int or m['start']>=m['end']: return None
   return {'start':m['start'],'end':m['end']}
  except Exception: return None
 def exists(self): return os.path.exists('seq_rebuy_state.json')
 def get(self,path):
  r=httpx.get(self.kit.market+path,headers=self.h,timeout=15); r.raise_for_status(); return r.json()
 def post(self,data):
  r=httpx.post(self.kit.market+'/api/supply',json=data,headers=self.h,timeout=30); return r.status_code,r.json()
 def save(self,obj):
  path='seq_rebuy_state.json.tmp'
  try:
   with open(path,'w') as f: json.dump(obj,f); f.flush(); os.fsync(f.fileno())
   os.replace(path,'seq_rebuy_state.json')
  finally:
   if os.path.exists(path): os.unlink(path)
 def pay(self,to,wei,data): return self.kit.pay(to,wei,data,'shop')

def run(args,kit):
 if kit.testing: return {'error':'tests exercise common functions directly'}
 with open('seq_rebuy.lock','a+') as lock:
  fcntl.flock(lock,fcntl.LOCK_EX)
  return execute(Live(kit))