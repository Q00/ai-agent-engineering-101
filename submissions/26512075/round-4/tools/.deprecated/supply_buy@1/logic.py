import os,json,httpx,time
P='supply_state.json'
def save(x):
 with open('supply_state.tmp','w') as f: json.dump(x,f,ensure_ascii=False); f.flush(); os.fsync(f.fileno())
 os.replace('supply_state.tmp',P)
def load():
 if not os.path.exists(P): return None
 with open(P) as f: return json.load(f)
def run(a,kit):
 mode=a.get('mode'); qty=a.get('qty')
 if mode not in ('buy','recover') or (mode=='buy' and (type(qty)!=int or not 1<=qty<=3)): raise ValueError('invalid request')
 state=load()
 if mode=='buy' and state and state.get('status') not in ('completed','rejected_before_payment'): return {'error':'previous payment pending; do not repay','state':state}
 if mode=='recover' and not state: return {'error':'no saved transaction'}
 if kit.testing: return {'test':True}
 with httpx.Client(timeout=25) as c:
  h={'Authorization':'Bearer '+kit.token('shop')}
  if mode=='recover':
   inv=c.get(kit.market+'/api/inventory',headers=h); inv.raise_for_status(); inventory=inv.json(); ids={u['unit'] for u in inventory.get('units',[])}
   if set(state.get('units',[]))<=ids and state.get('units'):
    state['status']='completed'; save(state); return {'state':state,'inventory':inventory}
   if not state.get('tx_hash'): return {'error':'payment outcome unknown; investigate chain before any further payment','state':state,'inventory':inventory}
  else:
   chain=c.get(kit.market+'/api/chain'); chain.raise_for_status(); chain=chain.json()
   r=c.post(kit.market+'/api/supply',headers=h,json={'sku':'G08f8a849','qty':qty})
   if r.status_code!=402: return {'error':'quote unavailable','status':r.status_code,'body':r.text}
   q=r.json(); pay=q['pay']; total=q['total']; units=q['units']; scale=int(chain['credit_wei'])
   if type(total)!=int or total<=0 or total>50000 or int(pay['wei'])!=total*scale or pay['to'].lower()!=chain['market_address'].lower() or len(units)!=qty or any(u.get('sku')!='G08f8a849' or type(u.get('cost'))!=int or u['cost']<0 or u.get('expires_at',0)<=time.time() for u in units): return {'error':'unsafe quote','quote':q}
   state={'status':'payment_initiated','quote':q['quote'],'total':total,'units':[u['unit'] for u in units],'pay':pay,'quoted_units':units,'created':time.time()}; save(state)
   try: tx=kit.pay(pay['to'],int(pay['wei']),pay['data'],role='shop')
   except Exception as e: return {'error':'payment uncertain; do not repay','detail':str(e),'state':state}
   state['tx_hash']=tx; state['status']='payment_submitted'; save(state)
  try:
   r=c.post(kit.market+'/api/supply',headers=h,json={'quote':state['quote'],'tx_hash':state['tx_hash']})
   try: body=r.json()
   except Exception: body=r.text
   if r.status_code==200:
    state['status']='completed'; state['result']=body; save(state)
   return {'status':r.status_code,'body':body,'state':state}
  except Exception as e: return {'error':'settlement uncertain; recover without another transfer','detail':str(e),'state':state}
