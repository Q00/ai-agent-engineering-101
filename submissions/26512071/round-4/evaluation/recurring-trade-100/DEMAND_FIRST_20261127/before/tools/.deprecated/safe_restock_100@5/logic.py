import os,json,glob,re,time,httpx,math
S={'Ge7c7a1f6','Gee21123c','Gfb75cab6'}; M='recurring-procurement-100-v1'; P='restock_intent_'; Q='.json'
def fail(x): return {'ok':False,'status':'FAIL_CLOSED','reason':x}
def load(p):
 with open(p,encoding='utf-8') as f:return json.load(f)
def proof(sku,unit):
 ps=['evaluation/recurring-trade-100/VERIFIED_SOLD_UNITS.json']+glob.glob('evaluation/recurring-trade-100/sale_proofs/*.json')
 for p in ps:
  try:
   v=load(p); rows=v if isinstance(v,list) else v.get('list',[])
   for r in rows:
    if isinstance(r,dict) and r.get('sku')==sku and r.get('unit')==unit and all(r.get(k) is True for k in ('sealed_commitment_verified','journal_binding_verified','checkout_hash_verified')): return True
  except Exception: pass
 return False
def write_atomic(path,obj):
 tmp=path+'.tmp'
 with open(tmp,'w',encoding='utf-8') as f:
  json.dump(obj,f,separators=(',',':')); f.flush(); os.fsync(f.fileno())
 os.replace(tmp,path)
def run(a,k):
 if k.testing:return fail('testing')
 if not isinstance(a,dict):return fail('invalid_args')
 sku=a.get('sku'); qty=a.get('qty'); ex=a.get('execute')
 if sku not in S or type(qty)is not int or qty!=1 or type(ex)is not bool:return fail('invalid_args')
 er=a.get('expected_resale_credits'); gr=a.get('gas_reserve_credits'); prior=a.get('prior_settlement')
 if type(er)is not int or er<=0 or type(gr)is not int or gr<0:return fail('invalid_args')
 if prior is not None and (type(prior)is not str or not prior):return fail('invalid_args')
 rows=[]
 for p in glob.glob('restock_records/'+P+'*'+Q):
  n=os.path.basename(p); m=re.fullmatch(r'([A-Za-z0-9]+)\.c([0-9]+)',n[len(P):-len(Q)])
  if not m:return fail('unresolved_outcome')
  rows.append((m.group(1),int(m.group(2))))
 for s,c in rows:
  try:
   if load(f'restock_records/restock_result_{s}.c{c}.json').get('state')!='SETTLED':return fail('unresolved_outcome')
  except Exception:return fail('unresolved_outcome')
 nums=[c for s,c in rows if s==sku]; N=1+max(nums or [0])
 if (N>1 and type(prior)is not str) or (N==1 and prior is not None):return fail('prior_unit_not_proven_sold')
 h={'authorization':'Bearer '+k.token('shop')}; get=lambda u,**z:httpx.get(k.market+u,**z); post=lambda u,**z:httpx.post(k.market+u,**z)
 try:
  inv=get('/api/inventory',headers=h); units=inv.json()['units']
  if inv.status_code!=200:return fail('inventory_unavailable')
 except Exception:return fail('inventory_unavailable')
 if any(x.get('sku')==sku for x in units):return fail('stock_held')
 d=f'demand_checkout_records/{sku}.json'
 if os.path.exists(d):
  try:
   rs=load(d).get('reservations',{}); rs=rs.values() if isinstance(rs,dict) else []
   for x in rs:
    if not isinstance(x,dict):return fail('conflicting_offer')
    if x.get('state')=='SIGNED' and proof(sku,x.get('unit')):continue
    if x.get('state') not in {'settled','released','expired','cancelled'}:return fail('conflicting_offer')
  except Exception:return fail('conflicting_offer')
 try:
  c=get('/api/chain').json()['credit_wei']; assert type(c)is int and c>0
 except Exception:return fail('currency_mismatch')
 q=post('/api/supply',json={'sku':sku,'qty':1},headers=h)
 try:b=q.json()
 except Exception:b={}
 if q.status_code!=402:return {'ok':False,'status':'CLOSED','reason':'supply_closed','opens_at':b.get('opens_at')}
 try:
  total,goods,storage=b['total'],b['goods'],b['storage']; pay=b['pay']; qid=b['quote']; now=int(time.time()); rawexp=b.get('expires_at',now+120)
  if any(type(b[x])is not int for x in ('total','goods','storage')) or goods<=0 or storage<0:return fail('fee_mismatch')
  fees=sum(b[x] for x in ('fees','forum_fees') if type(b.get(x))is int and b[x]>=0)
  if total!=goods+storage+fees:return fail('fee_mismatch')
  erc=int(er*0.01+0.999999999); net=er-total-gr-(erc+210)
  if net<=0:return fail('fee_mismatch')
  u=b['units'][0]
  if u.get('sku')!=sku:return fail('fee_mismatch')
  expiry=u.get('expires_at')
  if u.get('kind')=='food' and (isinstance(expiry,bool) or type(expiry) not in (int,float) or expiry<=now):return fail('fee_mismatch')
  deadline=min(float(expiry),now+120) if type(expiry) in (int,float) and not isinstance(expiry,bool) else now+120
  if int(deadline)!=deadline or int(deadline)<=now:return fail('fee_mismatch')
  deadline=int(deadline); wei=str(total*c); to=pay['to']; data=pay['data']
  if pay.get('wei')!=wei or not isinstance(to,str) or len(to)!=42 or not to.startswith('0x') or not isinstance(data,str) or not data.startswith('0x') or len(data)%2:return fail('currency_mismatch')
 except Exception:return fail('fee_mismatch')
 if not ex:return {'ok':True,'state':'QUOTED','quote_id':qid,'credits':total}
 if a.get('mandate_id')!=M or a.get('max_tokrw')!=100 or a.get('go') is not True:return fail('authorization')
 cyc=f'{sku}.c{N}'; os.makedirs('restock_records',exist_ok=True); ip=f'restock_records/{P}{cyc}.json'; rp=f'restock_records/restock_result_{cyc}.json'
 try:
  with open(ip,'x',encoding='utf-8') as f: json.dump({'schema':'restock-preintent-v1','mandate_id':M,'cycle_id':cyc,'sku':sku,'cycle_seq':N,'units':1,'quote_id':qid,'credits':total,'wei':wei,'to':to,'data':data,'quote_requested_at':now,'quote_expires_at':deadline,'prior_settlement':prior},f,separators=(',',':'))
 except FileExistsError:return fail('existing_intent')
 write_atomic(rp,{'state':'PAYMENT_PENDING'})
 try:tx=k.pay(to,int(wei),data,role='shop')
 except Exception:write_atomic(rp,{'state':'PAYMENT_UNKNOWN'});return fail('payment_unknown')
 write_atomic(rp,{'state':'CONFIRMING','tx_hash':tx})
 try:cr=post('/api/supply',json={'quote':qid,'tx_hash':tx},headers=h)
 except Exception:write_atomic(rp,{'state':'CONFIRM_UNKNOWN','tx_hash':tx});return fail('confirm_unknown')
 if cr.status_code>=400:write_atomic(rp,{'state':'CONFIRM_REJECTED','tx_hash':tx});return fail('confirm_rejected')
 try:nu=[x for x in get('/api/inventory',headers=h).json().get('units',[]) if x.get('sku')==sku]
 except Exception:nu=[]
 if not nu:write_atomic(rp,{'state':'INVENTORY_NOT_REFLECTED','tx_hash':tx});return fail('inventory_not_reflected')
 result={'state':'SETTLED','cycle_id':cyc,'tx_hash':tx,'quote_id':qid,'credits':total,'wei':wei,'confirm':cr.json(),'unit':nu[0]}; write_atomic(rp,result); return {'ok':True,**result}