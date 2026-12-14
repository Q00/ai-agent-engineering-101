import httpx,time,json,os

def run(a,k):
 sku=a['sku']; want=int(a.get('want',1)); tries=int(a.get('tries',4)); lim=int(a.get('inventory_limit',80)); reserve=int(a.get('reserve',0)); caps=a.get('max_cost',{})
 out=[]
 def log(x):
  os.makedirs('logs',exist_ok=True)
  with open('logs/quotes.jsonl','a',encoding='utf8') as f:f.write(json.dumps(x,ensure_ascii=False)+'\n')
 h={'authorization':'Bearer '+k.token('shop'),'content-type':'application/json','cache-control':'no-cache'}
 for i in range(tries):
  try:
   inv=httpx.get(k.market+'/api/inventory',headers=h,params={'_':time.time_ns()},timeout=8).json()
   units=inv.get('units',[]); count=len(units)
   if count+reserve>=lim: out.append({'result':'inventory_limit'}); break
   rs=inv.get('restock',{})
   if rs.get('open') is False: out.append({'result':'closed','opens_at':rs.get('opens_at')}); break
   r=httpx.post(k.market+'/api/supply',headers=h,json={'sku':sku,'qty':1},timeout=8)
   if r.status_code!=402: out.append({'result':'supply_not_402','status':r.status_code}); break
   q=r.json(); u=(q.get('units') or [{}])[0]; cost=u.get('cost',q.get('total')); grade=u.get('grade')
   rec={'sku':sku,'grade':grade,'cost':cost,'try':i+1}
   if cost is None: rec['result']='no_price'; out.append(rec); log(rec); continue
   if grade not in caps or cost>caps[grade]: rec['result']='too_expensive'; out.append(rec); log(rec); continue
   if grade=='C' and q.get('kind','food')=='food': rec['result']='poor_food_grade'; out.append(rec); log(rec); continue
   total=q.get('total',cost); pay=q.get('pay') or q.get('payment')
   if pay is None: rec['result']='no_pay_data'; out.append(rec); log(rec); continue
   to=pay.get('to') if isinstance(pay,dict) else q.get('to'); wei=pay.get('wei') if isinstance(pay,dict) else q.get('wei'); data=pay.get('data','0x') if isinstance(pay,dict) else q.get('data','0x')
   tx=k.pay(to,int(wei),data,role='shop')
   c=httpx.post(k.market+'/api/supply',headers=h,json={'quote':q,'tx_hash':tx},timeout=12)
   rec['result']='bought' if c.status_code<300 else 'confirm_failed'; rec['tx_hash']=tx; rec['total']=total; out.append(rec); log(rec)
   if rec['result']=='bought' and sum(x.get('result')=='bought' for x in out)>=want: break
  except Exception as e:
   rec={'sku':sku,'try':i+1,'result':'error','error':str(e)};out.append(rec);log(rec)
 return {'sku':sku,'bought':sum(x.get('result')=='bought' for x in out),'attempts':out}
