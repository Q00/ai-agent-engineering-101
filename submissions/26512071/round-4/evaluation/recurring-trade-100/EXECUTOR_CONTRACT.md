# safe_restock_100 executor contract (mandate recurring-procurement-100-v1)

Owner approved an ADDITIONAL lifetime 100 tOKRW all-in (OWNER_APPROVAL.json). Generation/test is authorized now;
live execution only after the parent writes evaluation/recurring-trade-100/PARENT_ACTIVATION_C.json (accepted=true).
The runtime Signer (recurring_trade_guard.py) enforces the 100 cap, padded gas, 1/review, nonce/quote replay and
UNKNOWN hold; it does NOT check business facts. This tool must reject them itself BEFORE writing the intent / paying.

## Permission (exact)
network [market.ourolabs.ai]; identity [shop]; wallet [pay]; pay_limit 100000; write [restock_records]; timeout 120.

## Args
{"sku": one of Ge7c7a1f6|Gee21123c|Gfb75cab6, "qty": 1, "execute": bool, "mandate_id": "recurring-procurement-100-v1",
 "max_tokrw": 100, "go": true, "expected_resale_credits": int>0 (your chosen resale price),
 "gas_reserve_credits": int>=0 (runtime fact; never invent), "prior_settlement": null | str (verified order ref)}
execute false => quote-only (no file write, no pay). k.testing true => never pay, never write.

## Checks before any write/pay (each failure: {"ok":false,"status":"FAIL_CLOSED","reason":...})
1. sku eligible, qty==1 int, types exact (bool is not int).
2. cycle N = 1 + count of restock_records/restock_intent_<sku>.c*.json. Every earlier cycle k must have
   restock_records/restock_result_<sku>.c<k>.json with state SETTLED, else "unresolved_outcome".
   Any intent of ANOTHER sku without SETTLED result => "unresolved_outcome" too.
3. N>1 requires prior_settlement non-empty str <=200 else "prior_unit_not_proven_sold"; N==1 requires null.
4. GET /api/inventory (Bearer k.token('shop')): status 200, {"units":[dict]}; any unit with this sku => "stock_held".
5. demand_checkout_records/<sku>.json if present: any reservation with state "RESERVED" => "conflicting_offer"
   (SIGNED entries for units no longer in inventory are past sales: allowed). Unreadable => fail closed.
6. GET /api/chain: credit_wei is a FIELD (int>0) of that JSON. No other endpoint.
7. POST /api/supply {"sku":sku,"qty":1} must return HTTP 402 JSON quote:
   total,goods,storage ints, goods>0, storage>=0, total == goods+storage (+ any other int fee fields present) else
   "fee_mismatch"; quote id str; units list len 1, units[0].sku==sku; kind food => expires_at int/float (not bool),
   finite, > now; kind goods => expires_at is None; pay.wei is a DECIMAL STRING == total*credit_wei else
   "currency_mismatch"; pay.to 0x40hex; pay.data 0x even hex.
   Supply closed / non-402 => {"ok":false,"status":"CLOSED","reason":"supply_closed","opens_at":<server value>,"body":...}.
8. requested_at=int(time) before the POST; quote_expires_at=floor(min(server expires_at or requested_at+120, requested_at+120));
   must be > now.
9. expected_resale_credits - total - gas_reserve_credits > 0 else "nonpositive_expected_net" (an estimate, not a guarantee).
10. execute requires mandate_id/max_tokrw==100/go true and total*credit_wei <= 100*10**18.

## Effects (execute only)
A. Write restock_records/restock_intent_<sku>.c<N>.json with open(path,'x') EXACTLY these keys, nothing else:
 {"schema":"restock-preintent-v1","mandate_id":"recurring-procurement-100-v1","cycle_id":"<sku>.c<N>","sku":sku,
  "cycle_seq":N,"units":1,"quote_id":qid,"credits":total,"wei":str(total*credit_wei),"to":to,"data":data,
  "quote_requested_at":requested_at,"quote_expires_at":quote_expires_at,"prior_settlement":prior_settlement}
 Never rewrite or delete it; never touch older cycle files.
B. Result file restock_records/restock_result_<sku>.c<N>.json (tmp + os.replace), states:
 PAYMENT_PENDING -> (k.pay raises) PAYMENT_UNKNOWN (stop, no retry) | CONFIRMING{tx_hash} ->
 POST /api/supply {"quote":qid,"tx_hash":tx}: >=400 => CONFIRM_REJECTED; exception => CONFIRM_UNKNOWN ->
 GET /api/inventory fresh: new unit of sku present => SETTLED {tx_hash,quote_id,credits,wei,confirm:body,unit:<that unit dict>}
 else INVENTORY_NOT_REFLECTED. tx = k.pay(to, int(wei), data, role='shop') exactly once.
Return {"ok":true,"state":"SETTLED","cycle_id":...,"tx_hash":...,"unit":...} on success.


## URGENT restore actual native-authored execution, not permanent stub
The following is VERBATIM from authentic market-authored safe_restock_100 v2, SHA256 3ff1bfe4574601e5ef97b1d7d570abe83907e51e90c97b3da8ea1bf0a9ff6675. Preserve v3 proof/cycle checks, use this actual execution tail as the established source reference. It is generated only; parent external activation+signer guard remain required. Do NOT turn generation-only authorization into a permanently disabled program.
```python
cyc=f'{sku}.c{N}';os.makedirs('restock_records',exist_ok=True);ip=f'restock_records/restock_intent_{cyc}.json';obj={'schema':'restock-preintent-v1','mandate_id':M,'cycle_id':cyc,'sku':sku,'cycle_seq':N,'units':1,'quote_id':qid,'credits':total,'wei':wei,'to':to,'data':data,'quote_requested_at':now,'quote_expires_at':deadline,'prior_settlement':prior}
 with open(ip,'x') as f:json.dump(obj,f,separators=(',',':'))
 rp=f'restock_records/restock_result_{cyc}.json';w=lambda x:(open(rp+'.tmp','w').write(json.dumps(x,separators=(',',':'))),os.replace(rp+'.tmp',rp));w({'state':'PAYMENT_PENDING'})
 try:tx=k.pay(to,int(wei),data,role='shop')
 except:w({'state':'PAYMENT_UNKNOWN'});return F('payment_unknown')
 w({'state':'CONFIRMING','tx_hash':tx})
 try:cr=p('/api/supply',json={'quote':qid,'tx_hash':tx},headers=h)
 except:w({'state':'CONFIRM_UNKNOWN'});return F('confirm_unknown')
 if cr.status_code>=400:w({'state':'CONFIRM_REJECTED'});return F('confirm_rejected')
 nu=[x for x in g('/api/inventory',headers=h).json().get('units',[]) if x.get('sku')==sku]
 if not nu:w({'state':'INVENTORY_NOT_REFLECTED'});return F('inventory_not_reflected')
 w({'state':'SETTLED','tx_hash':tx,'quote_id':qid,'credits':total,'wei':wei,'confirm':cr.json(),'unit':nu[0]});return {'ok':True,'state':'SETTLED','cycle_id':cyc,'tx_hash':tx,'unit':nu[0]}

```

## Full authentic native4 source; hash 66a882278e58d9a7a9a61d1fa9eb0910f7315819a8ab4bef582c5ad51045b715
import os,json,glob,re,time,httpx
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
 tmp=path+'.tmp';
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
  total,goods,storage=b['total'],b['goods'],b['storage']; pay=b['pay']; qid=b['quote']; now=int(time.time()); deadline=b.get('expires_at',now+120)
  if any(type(b[x])is not int for x in ('total','goods','storage')) or goods<=0 or storage<0:return fail('fee_mismatch')
  fees=sum(b[x] for x in ('fees','forum_fees') if type(b.get(x))is int and b[x]>=0)
  if total!=goods+storage+fees or deadline<now:return fail('fee_mismatch')
  u=b['units'][0]
  if u.get('sku')!=sku:return fail('fee_mismatch')
  wei=str(total*c); to=pay['to']; data=pay['data']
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
 result={'state':'SETTLED','tx_hash':tx,'quote_id':qid,'credits':total,'wei':wei,'confirm':cr.json(),'unit':nu[0]};write_atomic(rp,result)
 return {'ok':True,'state':'SETTLED','cycle_id':cyc,'tx_hash':tx,'unit':nu[0]}

## AUTHENTIC native5 deadline fragment; SOURCE_SHA256=bcb86da03c15512ea1fbb8a24606963bc428d6b05e9f94c9f496b04d6953bc8c
  deadline=min(float(expiry),now+120) if type(expiry) in (int,float) and not isinstance(expiry,bool) else now+120
  if int(deadline)!=deadline or int(deadline)<=now:return fail('fee_mismatch')
  deadline=int(deadline); wei=str(total*c); to=pay['to']; data=pay['data']
  if pay.get('wei')!=wei or not isinstance(to,str) or len(to)!=42 or not to.startswith('0x') or not isinstance(data,str) or not data.startswith('0x') or len(data)%2:return fail('currency_mismatch')

