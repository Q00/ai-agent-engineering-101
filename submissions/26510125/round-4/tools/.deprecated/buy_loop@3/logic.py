import httpx,time,json,os

def run(a,k):
 sku=a['sku']; want=int(a.get('want',1)); tries=int(a.get('tries',4)); lim=int(a.get('inventory_limit',80)); slim=int(a.get('sku_limit',5)); reserve=int(a.get('reserve',0)); caps=a.get('max_cost',{}); out=[]
 def log(x):
  os.makedirs('logs',exist_ok=True)
  with open('logs/quotes.jsonl','a',encoding='utf8') as f:f.write(json.dumps(x,ensure_ascii=False)+'\n')
 h={'authorization':'Bearer '+k.token('shop'),'content-type':'application/json','cache-control':'no-cache'}
 for i in range(tries):
  try:
   inv=httpx.get(k.market+'/api/inventory',headers=h,params={'_':time.time_ns()},timeout=8).json(); units=inv.get('units',[]); total_count=len(units); sku_count=sum(1 for x in units if x.get('sku')==sku)
   if total_count+reserve>=lim: rec={'sku':sku,'try':i+1,'result':'inventory_limit','count':total_count}; out.append(rec); log(rec); break
   if sku_count+reserve>=slim: rec={'sku':sku,'try':i+1,'result':'sku_limit','sku_count':sku_count}; out.append(rec); log(rec); break
   rs=inv.get('restock',{})
   if rs.get('open') is False: rec={'sku':sku,'try':i+1,'result':'closed','opens_at':rs.get('opens_at')}; out.append(rec); log(rec); break
   r=httpx.post(k.market+'/api/supply',headers=h,json={'sku':sku,'qty':1},timeout=8)
   if r.status_code!=402: rec={'sku':sku,'try':i+1,'result':'supply_not_402','status':r.status_code}; out.append(rec); log(rec); break
   q=r.json(); u=(q.get('units') or [{}])[0]; cost=u.get('cost',q.get('total')); grade=u.get('grade'); rec={'sku':sku,'grade':grade,'cost':cost,'try':i+1}
   if cost is None: rec['result']='no_price'; out.append(rec); log(rec); continue
   if grade not in caps or cost>caps[grade]: rec['result']='too_expensive'; out.append(rec); log(rec); continue
   kind=u.get('kind',q.get('kind','food'))
   if kind=='food' and grade=='C': rec['result']='poor_food_grade'; out.append(rec); log(rec); continue
   pay=q.get('pay') or q.get('payment'); total=q.get('total',cost)
   if not isinstance(pay,dict) or pay.get('to') is None or pay.get('wei') is None: rec['result']='no_pay_data'; out.append(rec); log(rec); continue
   tx=k.pay(pay['to'],int(pay['wei']),pay.get('data','0x'),role='shop'); c=httpx.post(k.market+'/api/supply',headers=h,json={'quote':q,'tx_hash':tx},timeout=12)
   rec.update({'result':'bought' if c.status_code<300 else 'confirm_failed','tx_hash':tx,'total':total}); out.append(rec); log(rec)
   if rec['result']=='bought' and sum(x.get('result')=='bought' for x in out)>=want: break
  except Exception as e:
   rec={'sku':sku,'try':i+1,'result':'error','error':str(e)}; out.append(rec); log(rec)
 return {'sku':sku,'bought':sum(x.get('result')=='bought' for x in out),'attempts':out}
