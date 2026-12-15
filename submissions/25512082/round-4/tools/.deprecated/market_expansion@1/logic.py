import os,json,time,fcntl,httpx
S={'Gab7c8b3d':('A',8054,8900),'G00c60e91':('B',5194,6011),'G3c4127d8':('A',4478,5287)}
BASE='u-d8da0e6d2477'
START=1796051059
END=1796051239

def validate(q,sku,chain,now,received):
 try:
  grade,cap,price=S[sku]; u=q['units']; p=q['pay']; total=int(q['total']); ttl=int(q['expires_in'])
  if ttl!=120 or now>=min(received+ttl,END)-5: return None
  if len(u)!=1 or u[0]['sku']!=sku or u[0]['grade']!=grade or not u[0]['unit'] or float(u[0]['expires_at'])<now+25200: return None
  if ('sku' in q and q['sku']!=sku) or ('qty' in q and int(q['qty'])!=1): return None
  if not q['quote'] or total<=0 or total>cap or total!=int(q['goods'])+int(q['storage'])+int(q['forum_fees']): return None
  if min(int(q['goods']),int(q['storage']),int(q['forum_fees']))<0: return None
  if int(chain['market_fee_bps'])!=100 or int(chain['network_fee_credits'])!=420: return None
  if not chain['market_address'] or int(chain['credit_wei'])<=0 or p['to'].lower()!=chain['market_address'].lower() or int(p['wei'])!=total*int(chain['credit_wei']): return None
  net=price-total-(price*100//10000+210)-247
  return net if net>=300 else None
 except (KeyError,TypeError,ValueError,IndexError,OverflowError): return None

def gate(env,state,sku=None):
 if not isinstance(state,list) or len(state)>=2 or any(x.get('status')!='registered' for x in state): return False
 if sum(int(x['total'])+247 for x in state)>15000: return False
 inv=env.get('/api/inventory')['units']
 if not isinstance(inv,list) or any(not isinstance(x,dict) or not x.get('unit') or not x.get('sku') for x in inv): return False
 tracked={BASE}|{x['unit'] for x in state}
 if len([x for x in inv if x['unit'] in tracked])>=2: return False
 if sku and any(x['sku']==sku for x in inv): return False
 return True

def execute(env):
 try:
  if not env.marker() or not START<=env.now()<=END: return {'error':'window or approval marker invalid'}
  state=env.load()
  if not gate(env,state): return {'error':'inventory or journal gate'}
  chain=env.get('/api/chain'); window=env.get('/api/restock')
  if not window['open'] or window['opens_at']!=START or window['closes_at']!=END: return {'error':'restock mismatch'}
  quotes=[]; reports=[]
  for i,sku in enumerate(S):
   if i: env.pause(10)
   if env.now()>=END-5: break
   if not gate(env,state,sku): reports.append({'sku':sku,'error':'inventory gate'}); continue
   status,q=env.post({'sku':sku,'qty':1}); received=env.now()
   net=validate(q,sku,chain,received,received) if status==402 else None
   reports.append({'sku':sku,'status':status,'net':net})
   if net is not None and sum(int(x['total'])+247 for x in state)+int(q['total'])+247<=15000: quotes.append((net,sku,q,received))
  for net,sku,q,received in sorted(quotes,key=lambda x:x[0],reverse=True):
   now=env.now()
   if not env.marker() or not START<=now<=END or env.load()!=state: return {'error':'approval or journal changed','quotes':reports}
   if not gate(env,state,sku): continue
   if validate(q,sku,chain,now,received)!=net: continue
   entry={'status':'pending','sku':sku,'unit':q['units'][0]['unit'],'quote':q['quote'],'total':int(q['total']),'started_at':now}
   env.save(state+[entry])
   try:
    p=q['pay']; tx=env.pay(p['to'],int(p['wei']),p.get('data','0x'))
    if not isinstance(tx,str) or not tx.startswith('0x') or len(tx)!=66: return {'error':'ambiguous payment; pending retained','quotes':reports}
    entry['tx_hash']=tx; env.save(state+[entry])
    status,body=env.post({'quote':q['quote'],'tx_hash':tx})
    if status!=200: return {'error':'registration failed; pending retained','tx_hash':tx,'quotes':reports}
    units=body['units']; got=units[0]; wanted=q['units'][0]
    if len(units)!=1 or any(got[k]!=wanted[k] for k in ('unit','sku','grade','expires_at')) or not got.get('cert'): return {'error':'registration mismatch; pending retained','tx_hash':tx,'quotes':reports}
    entry['status']='registered'; entry['net']=net; env.save(state+[entry])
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
   with open('market-expansion-live.json') as f: m=json.load(f)
   return m.get('approved') is True and m.get('start')==START and m.get('end')==END
  except Exception: return False
 def load(self):
  if not os.path.exists('market_expansion_state.json'): return []
  with open('market_expansion_state.json') as f: return json.load(f)
 def get(self,path):
  r=httpx.get(self.kit.market+path,headers=self.h,timeout=15); r.raise_for_status(); return r.json()
 def post(self,data):
  r=httpx.post(self.kit.market+'/api/supply',json=data,headers=self.h,timeout=30); return r.status_code,r.json()
 def save(self,obj):
  p='market_expansion_state.json.tmp'
  try:
   with open(p,'w') as f: json.dump(obj,f); f.flush(); os.fsync(f.fileno())
   os.replace(p,'market_expansion_state.json')
   d=os.open('.',os.O_RDONLY)
   try: os.fsync(d)
   finally: os.close(d)
  finally:
   if os.path.exists(p): os.unlink(p)
 def pay(self,to,wei,data): return self.kit.pay(to,wei,data,'shop')

def run(args,kit):
 if kit.testing: return {'error':'tests use execute directly'}
 with open('market_expansion.lock','a+') as lock:
  fcntl.flock(lock,fcntl.LOCK_EX)
  return execute(Live(kit))