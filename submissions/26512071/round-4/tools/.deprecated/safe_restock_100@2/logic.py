import os,json,glob,time,math,httpx
S={'Ge7c7a1f6','Gee21123c','Gfb75cab6'}; M='recurring-procurement-100-v1'
def F(r): return {'ok':False,'status':'FAIL_CLOSED','reason':r}
def J(p):
 with open(p,encoding='utf-8') as f:return json.load(f)
def run(a,k):
 if k.testing:return F('testing')
 if not isinstance(a,dict):return F('invalid_args')
 sku,qty,ex=a.get('sku'),a.get('qty'),a.get('execute')
 if sku not in S or type(qty)is not int or qty!=1 or type(ex)is not bool:return F('invalid_args')
 er,gr=a.get('expected_resale_credits'),a.get('gas_reserve_credits')
 if type(er)is not int or er<=0 or type(gr)is not int or gr<0:return F('invalid_args')
 prior=a.get('prior_settlement')
 if prior is not None and(type(prior)is not str or not prior or len(prior)>200):return F('invalid_args')
 fs=glob.glob('restock_records/restock_intent_*.c*.json'); nums=[]
 for p in fs:
  try:nums.append(int(os.path.basename(p).split('.c')[1].split('.')[0]))
  except:return F('unresolved_outcome')
 for p in fs:
  b=os.path.basename(p)[14:-5]; s,c=b.rsplit('.c',1); rp=f'restock_records/restock_result_{s}.c{c}.json'
  try:
   if not os.path.exists(rp) or J(rp).get('state')!='SETTLED':return F('unresolved_outcome')
  except:return F('unresolved_outcome')
 N=1+max([n for n in nums if n>=0] or [0])
 if (N>1 and not isinstance(prior,str)) or (N==1 and prior is not None):return F('prior_unit_not_proven_sold')
 h={'authorization':'Bearer '+k.token('shop')}; g=lambda u,**z:httpx.get(k.market+u,**z); p=lambda u,**z:httpx.post(k.market+u,**z)
 r=g('/api/inventory',headers=h)
 try:us=r.json()['units']
 except:return F('inventory_unavailable')
 if r.status_code!=200 or not isinstance(us,list) or any(x.get('sku')==sku for x in us):return F('stock_held')
 d=f'demand_checkout_records/{sku}.json'
 if os.path.exists(d):
  try:
   rs=J(d).get('reservations',{}); rs=rs.values() if isinstance(rs,dict) else []
   for x in rs:
    if not isinstance(x,dict):return F('conflicting_offer')
    good=x.get('sealed_commitment_verified') is True and x.get('journal_binding_verified') is True and x.get('checkout_hash_verified') is True and x.get('sku')==sku and x.get('unit')==x.get('unit')
    if x.get('state')=='SIGNED' and good:continue
    if x.get('state') not in {'settled','released','expired','cancelled'}:return F('conflicting_offer')
  except:return F('conflicting_offer')
 try:c=g('/api/chain').json()['credit_wei'];assert type(c)is int and c>0
 except:return F('currency_mismatch')
 now=int(time.time());q=p('/api/supply',json={'sku':sku,'qty':1},headers=h)
 try:b=q.json()
 except:b={}
 if q.status_code!=402:return {'ok':False,'status':'CLOSED','reason':'supply_closed','opens_at':b.get('opens_at'),'body':b}
 try:
  total,goods,storage=b['total'],b['goods'],b['storage'];qid=b['quote'];u=b['units'][0];pay=b['pay']
  if any(type(b.get(x)) is not int for x in ('total','goods','storage')) or goods<=0 or storage<0:raise ValueError()
  fees=sum(b[x] for x in ('fees','forum_fees') if type(b.get(x)) is int and b[x]>=0)
  if total!=goods+storage+fees:raise ValueError()
  if u.get('sku')!=sku or (u.get('kind')=='food' and (type(u.get('expires_at')) not in(int,float) or u['expires_at']<=time.time())):raise ValueError()
  wei=str(total*c);to=pay['to'];data=pay['data']
  if pay.get('wei')!=wei or len(to)!=42 or not to.startswith('0x') or len(data)%2 or not data.startswith('0x'):raise RuntimeError()
 except RuntimeError:return F('currency_mismatch')
 except:return F('fee_mismatch')
 deadline=math.floor(min(b.get('expires_at',now+120),now+120))
 if deadline<=int(time.time()):return F('supply_closed')
 seller_fee=math.ceil(er/100)+210
 if er-total-gr-seller_fee<=0:return F('nonpositive_expected_net')
 if ex and (a.get('mandate_id')!=M or a.get('max_tokrw')!=100 or a.get('go') is not True or total*c>100*10**18):return F('authorization')
 if not ex:return {'ok':True,'state':'QUOTED','quote_id':qid,'credits':total,'quote_expires_at':deadline}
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
