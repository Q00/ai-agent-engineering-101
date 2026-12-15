import httpx,json

def run(args,kit):
 base=kit.market.rstrip('/'); paths={'catalog':'/api/catalog','demand':'/api/demand','restock':'/api/restock','supply_prices':'/api/supply-prices','inventory':'/api/inventory'}
 selected=args.get('items',['inventory','demand','restock','supply_prices']); selected=[k for k in selected if k in paths]
 if 'inventory' in selected: selected=['inventory']+[k for k in selected if k!='inventory']
 def compact(v,depth=0):
  if depth>5: return str(v)[:160]
  if isinstance(v,dict): return {str(k)[:60]:compact(x,depth+1) for k,x in list(v.items())[:35]}
  if isinstance(v,list): return [compact(x,depth+1) for x in v[:15]]
  if isinstance(v,str): return v[:240]
  if isinstance(v,(int,float,bool)) or v is None: return v
  return str(v)[:160]
 def inventory_summary(body):
  root=body.get('body',body) if isinstance(body,dict) else body
  def find(x):
   if isinstance(x,list) and x and any(isinstance(a,dict) and any(k in a for k in ('sku','product','name','item')) for a in x): return x
   if isinstance(x,dict):
    for v in x.values():
     q=find(v)
     if q is not None:return q
   if isinstance(x,list):
    for v in x:
     q=find(v)
     if q is not None:return q
   return None
  rows=find(root); out={}
  if isinstance(root,dict):
   for k,v in root.items():
    if k not in ('items','inventory','stock','units','products','data','body') and not isinstance(v,(dict,list)):out[k]=compact(v)
  if rows is not None:
   keys=('sku','name','product','item','quantity','qty','count','available','price','list_price','cost','unit_cost','expiry','expires_at','shelf_life','unit','status','id','grade')
   items=[]
   for row in rows:
    if isinstance(row,dict):
     z={k:compact(row[k]) for k in keys if k in row}
     if not z:z=compact(row)
     items.append(z)
    else:items.append(compact(row))
   out['items']=items[:60]; out['item_count']=len(items)
  elif isinstance(root,dict):
   for k in ('items','inventory','stock','units','products','data'):
    if k in root:out[k]=compact(root[k])
  else:out['data']=compact(root)
  return out
 out={}
 with httpx.Client(timeout=20) as c:
  for k in selected:
   try:
    h={'authorization':'Bearer '+kit.token('shop')} if k=='inventory' else {}
    r=c.get(base+paths[k],headers=h); 
    try:b=r.json()
    except:b={'text':r.text[:500]}
    out[k]={'status':r.status_code,'body':inventory_summary(b) if k=='inventory' else compact(b)}
   except Exception as e:out[k]={'error':str(e)[:200]}
 # Keep the full compact inventory first and reduce ancillary results to fit the observation budget.
 encoded=json.dumps(out,ensure_ascii=False,separators=(',',':'))
 while len(encoded)>4600:
  non=[k for k in out if k!='inventory']
  if non: out.pop(non[-1])
  elif 'inventory' in out and isinstance(out['inventory'].get('body'),dict):
   b=out['inventory']['body']; rows=b.get('items',[])
   if rows: b['items']=rows[:max(1,len(rows)//2)]
   else: break
  encoded=json.dumps(out,ensure_ascii=False,separators=(',',':'))
 return out
