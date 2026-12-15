import json,time,os,fcntl,uuid,httpx,copy,math
POLICY={'enabled':True,'per_unit_limit_milli':4000000,'max_loss_bps':6000,'total_limit_milli':8000000}
MILK_EXCEPTION = ('u-ac6598d51658', 'G0011e806', 'C', 7500, 1796187820)

def load(p):
 with open(p,encoding='utf-8') as f:return json.load(f)
def save(p,obj):
 with open(p+'.tmp','w',encoding='utf-8') as f:json.dump(obj,f,ensure_ascii=False);f.flush();os.fsync(f.fileno())
 os.replace(p+'.tmp',p)
class Lock:
 def __enter__(self):
  self.f=open('offers.json.lock','a+');fcntl.flock(self.f,fcntl.LOCK_EX)
 def __exit__(self,*a):
  fcntl.flock(self.f,fcntl.LOCK_UN);self.f.close()
def remote(kit,p,auth):
 r=httpx.get(kit.market+p,headers={'authorization':'Bearer '+kit.token('shop')} if auth else {},timeout=20);r.raise_for_status();return r.json()
def execute(a,kit,read,write,fetch,lock,now,management=None):
 try:
  def clock():
   t=now() if callable(now) else now
   if type(t) not in (int,float) or not math.isfinite(t):raise ValueError('clock')
   return t
  def cutoff():
   t=clock()
   if not 0<e['expires_at']-3600-t<=86400:raise ValueError('cutoff')
   return t
  with lock():
   policy=read('expiry-general-policy.json');ev=read('expiry-general-evidence.json');ledger=read('expiry-general-loss.json');offers=read('offers.json');archive=read('offers.archive.json');card=read('card.json')
   if type(policy)!=dict or policy!=POLICY or any(type(policy[k])!=type(v) for k,v in POLICY.items()):raise ValueError('policy')
   if type(ev)!=dict or ev.get('schema_version')!=1 or type(ev.get('units'))!=dict:raise ValueError('evidence')
   if type(ledger)!=dict or ledger.get('schema_version')!=1 or type(ledger.get('entries'))!=dict:raise ValueError('ledger')
   if type(offers)!=dict or any(type(k)!=str or type(v)!=int for k,v in offers.items()):raise ValueError('offers')
   if type(archive)!=dict or any(type(k)!=str or type(v)!=dict for k,v in archive.items()):raise ValueError('archive')
   total=0
   for k,v in ledger['entries'].items():
    if type(k)!=str or type(v)!=dict or v.get('status') not in ('pending','issued','settled') or type(v.get('loss_milli'))!=int or v['loss_milli']<0 or type(v.get('sku'))!=str or type(v.get('price'))!=int or v['price']<=0:raise ValueError('ledger entry')
    # Keep the one separately approved loss out of the regular discount budget.
    if (k,v['sku'],v['price']) != (MILK_EXCEPTION[0],MILK_EXCEPTION[1],MILK_EXCEPTION[3]):
     total+=v['loss_milli']
   unit=a['unit'];sku=a['sku'];grade=a['grade'];p=a['price'];mode=a['mode']
   if type(unit)!=str or not unit or type(sku)!=str or not sku or grade not in ('A','B','C') or type(p)!=int or p<=0 or mode not in ('preview','issue'):raise ValueError('request')
   chain=fetch(kit,'/api/chain',True);inv=fetch(kit,'/api/inventory',True)
   bps=chain['market_fee_bps'];network=chain['network_fee_credits']
   if type(bps)!=int or not 0<=bps<=10000 or type(network)!=int or network<0:raise ValueError('chain')
   rows=[x for x in inv['units'] if x.get('unit')==unit]
   if len(rows)!=1:raise ValueError('inventory')
   row=rows[0];e=ev['units'][unit]
   if type(e)!=dict or e.get('sku')!=sku or e.get('kind')!='food' or row.get('sku')!=sku or row.get('grade')!=grade or row.get('kind')!='food':raise ValueError('identity')
   for k in ('cost_credits','gas_milli','expires_at','base_price'):
    if type(e.get(k))!=int or e[k]<0:raise ValueError('evidence numbers')
   if e['cost_credits']<=0 or e['base_price']<=0 or type(e.get('supply_ledger')) not in (int,str) or not e['supply_ledger'] or type(e.get('tx_hash'))!=str or not e['tx_hash'].startswith('0x') or len(e['tx_hash'])!=66:raise ValueError('evidence reference')
   exp=row.get('expires_at')
   if row.get('cost')!=e['cost_credits'] or type(row.get('cost'))!=int or type(exp) not in (int,float) or not math.isfinite(exp) or exp!=int(exp) or exp!=e['expires_at'] or not row.get('cert'):raise ValueError('inventory evidence mismatch')
   cutoff()
   if unit in offers or unit in archive or unit in ledger['entries']:raise ValueError('reserved or consumed')
   managed_state=management['journal']() if management else None
   managed_entry=managed_state['units'].get(unit) if management else None
   if managed_entry and (managed_entry['phase']!='held' or managed_entry['route']!='expiry'):raise ValueError('reserved or consumed')
   fee=p*bps//10000+network//2;recovery=p-fee;cost=e['cost_credits']*1000+e['gas_milli'];loss=max(0,cost-recovery*1000)
   exception=(unit,sku,grade,p,e['expires_at'])==MILK_EXCEPTION
   if exception:
    if recovery<7215 or loss>7570254:raise ValueError('approved milk recovery or loss limit')
   elif recovery<=0 or loss>min(POLICY['per_unit_limit_milli'],cost*POLICY['max_loss_bps']//10000) or total+loss>POLICY['total_limit_milli']:raise ValueError('loss limit')
   if mode=='preview':
    return {'ok':True,'loss_milli':loss,'total_after_milli':total+(0 if exception else loss),'cutoff':e['expires_at']-3600,
            'recovery_credits':recovery,'unit_exception':exception}
   if a.get('confirmed') is not True or type(a.get('budget'))!=int or a['budget']<p or type(a.get('quantity'))!=int or a['quantity']!=1:raise ValueError('purchase conditions')
   products=card['products']; matches=[x for x in products if x.get('unit')==unit and x.get('sku')==sku and x.get('grade')==grade and type(x.get('price'))==int and x['price']==p and type(x.get('quantity'))==int and (x['quantity']>=1 or (managed_entry and x['quantity']==0))]
   if len(matches)!=1:raise ValueError('public price')
   if management:
    if not managed_entry:raise ValueError('matching temporary reservation required')
    management['begin_issuance'](managed_state,unit,managed_entry,a.get('hold_ref'),p,'expiry',a,int(cutoff()))
   ledger=copy.deepcopy(ledger);offers=copy.deepcopy(offers);ledger['entries'][unit]={'status':'pending','loss_milli':loss,'sku':sku,'price':p};write('expiry-general-loss.json',ledger)
   offers[unit]=int(cutoff());write('offers.json',offers)
   ident=str(uuid.uuid4());payload={'id':ident,'shop':kit.name,'shop_url':kit.shop_url,'item':sku,'price':p,'task':ident,'currency':'credits','iat':int(cutoff()),'unit':unit,'cert':row['cert'],'claim':grade,'warranty_hours':0}
   cutoff()
   if managed_entry and clock()>=managed_entry['until']:raise ValueError('temporary reservation expired before signature')
   jwt=kit.sign_jwt(payload,'shop')
   if management:management['finish_issuance'](managed_state,unit,jwt,kit.address('shop'),int(clock()))
   ledger['entries'][unit]['status']='issued';write('expiry-general-loss.json',ledger)
   return {'checkout_jwt':jwt,'payload':payload,'loss_milli':loss}
 except Exception as e:return {'error':'verification or issuance failed','detail':str(e)}
def run(args,kit):
 from runpy import run_path
 return execute(args,kit,load,save,remote,Lock,time.time,run_path('tools/reservation_safety/logic.py'))