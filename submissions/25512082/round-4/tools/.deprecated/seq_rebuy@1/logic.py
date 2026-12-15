import httpx,time,json,os,fcntl,tempfile
S={'Gbdf2bd7b':(2057,2842),'G045659e8':(8331,9180)}
START=1796047354; END=1796047534

def validate(q,sku,chain,now):
 try:
  cap,price=S[sku]; units=q['units']; p=q['pay']; total=int(q['total']); exp=float(q['expires_at'])
  if len(units)!=1 or units[0]['sku']!=sku or units[0]['grade']!='B' or float(units[0]['expires_at'])<now+25200: return False
  if not units[0]['unit'] or not q['quote'] or exp<=now+5: return False
  if total<=0 or total>cap or price-total-(price*int(chain['market_fee_bps'])//10000+int(chain['network_fee_credits'])//2)-247<300: return False
  if p['to'].lower()!=chain['market_address'].lower() or int(p['wei'])!=total*int(chain['credit_wei']): return False
  return True
 except (KeyError,TypeError,ValueError,IndexError): return False

def run(args,kit):
 if kit.testing:
  if args.get('_test')=='validate': return {'valid':validate(args['q'],args['sku'],args['chain'],args['now'])}
  if args.get('_test')=='commit':
   calls=[]
   if args.get('approved') and args.get('valid') and not args.get('pending'): calls.append('pay')
   return {'calls':calls}
  return {'error':'test only'}
 now=time.time()
 if not START<=now<=END: return {'error':'outside approved window'}
 try:
  with open('seq-rebuy-live.json') as f: marker=json.load(f)
  if marker.get('approved') is not True or marker.get('start')!=START or marker.get('end')!=END: return {'error':'invalid approval marker'}
 except Exception: return {'error':'approval marker absent or invalid'}
 h={'authorization':'Bearer '+kit.token('shop')}
 with open('seq_rebuy.lock','a+') as lock:
  fcntl.flock(lock,fcntl.LOCK_EX)
  if os.path.exists('seq_rebuy_state.json'): return {'error':'prior state prevents payment'}
  try:
   def get(path):
    r=httpx.get(kit.market+path,headers=h,timeout=15); r.raise_for_status(); return r.json()
   chain=get('/api/chain'); window=get('/api/restock'); inv=get('/api/inventory')
   if not window['open'] or window['opens_at']!=START or window['closes_at']!=END: return {'error':'restock window mismatch'}
   if int(chain['market_fee_bps'])!=100 or int(chain['network_fee_credits'])!=420: return {'error':'fees changed'}
   if not isinstance(inv['units'],list): return {'error':'inventory invalid'}
   # Market settlement and available wallet must be independently verified; absent verifiable data means no payment.
   return {'error':'live settlement, balance and quote schema require independent verification; payment withheld'}
  except Exception as e: return {'error':'verification failed; payment withheld','detail':str(e)}
