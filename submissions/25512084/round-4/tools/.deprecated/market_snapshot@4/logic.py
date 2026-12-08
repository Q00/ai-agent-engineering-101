import httpx,json,time,datetime

def run(args,kit):
 base=kit.market.rstrip('/');paths={'catalog':'/api/catalog','demand':'/api/demand','restock':'/api/restock','supply_prices':'/api/supply-prices','inventory':'/api/inventory'};selected=args.get('items',['inventory','demand','restock','supply_prices']);selected=[k for k in selected if k in paths]
 if 'inventory' in selected:selected=['inventory']+[k for k in selected if k!='inventory']
 page=max(0,int(args.get('page',0) or 0));size=max(1,min(50,int(args.get('page_size',20) or 20)));now=time.time()
 def compact(v,d=0):
  if d>4:return str(v)[:100]
  if isinstance(v,dict):return {str(k)[:50]:compact(x,d+1) for k,x in list(v.items())[:20]}
  if isinstance(v,list):return [compact(x,d+1) for x in v[:10]]
  if isinstance(v,str):return v[:180]
  if isinstance(v,(int,float,bool)) or v is None:return v
  return str(v)[:100]
 def expiry(v):
  if v is None:return None
  try:
   if isinstance(v,(int,float)):n=float(v);return n/1000 if n>100000000000 else n
   s=str(v).strip()
   try:return float(s)/1000 if float(s)>100000000000 else float(s)
   except ValueError:
    dt=datetime.datetime.fromisoformat(s.replace('Z','+00:00'))
    if dt.tzinfo is None:dt=dt.replace(tzinfo=datetime.timezone.utc)
    return dt.timestamp()
  except Exception:return None
 def inv(body):
  root=body.get('body',body) if isinstance(body,dict) else body
  def find(x):
   if isinstance(x,list) and (not x or any(isinstance(a,dict) and any(k in a for k in ('sku','product','name','item')) for a in x)):return x
   if isinstance(x,dict):
    for k in ('units','items','inventory','stock','products','data','body'):
     if k in x:
      y=find(x[k])
      if y is not None:return y
    for v in x.values():
     y=find(v)
     if y is not None:return y
   return None
  rows=find(root);rows=rows if isinstance(rows,list) else [];groups={}
  for u in rows:
   if not isinstance(u,dict):continue
   sku=str(u.get('sku') or u.get('product') or u.get('name') or 'unknown');g=groups.setdefault(sku,{'sku':sku,'name':u.get('name') or u.get('product') or sku,'quantity':0})
   qty=u.get('quantity',u.get('qty',1));
   try:g['quantity']+=int(qty or 0)
   except Exception:g['quantity']+=1
   if u.get('list_price') is not None:g['list_price']=u['list_price']
  start=page*size;subset=rows[start:start+size];details=[]
  for u in subset:
   if not isinstance(u,dict):continue
   z={k:compact(u[k]) for k in ('sku','name','product','item','unit','quantity','qty','count','price','list_price','cost','grade','claim','status','expires_at') if k in u};ex=expiry(u.get('expires_at'))
   if ex is not None:z['remaining_shelf_seconds']=max(0,int(ex-now))
   details.append(z)
  out={}
  if isinstance(root,dict):
   for k,v in root.items():
    if k not in ('items','inventory','stock','units','products','data','body') and not isinstance(v,(dict,list)):out[k]=compact(v)
  out.update({'item_count':len(rows),'total_count':len(rows),'returned_count':len(details),'page':page,'page_size':size,'sku_count':len(groups),'sku_summary':list(groups.values()),'items':details})
  return out
 out={}
 with httpx.Client(timeout=20) as c:
  for k in selected:
   try:
    h={'authorization':'Bearer '+kit.token('shop')} if k=='inventory' else {};r=c.get(base+paths[k],headers=h); 
    try:b=r.json()
    except Exception:b={'text':r.text[:400]}
    out[k]={'status':r.status_code,'body':inv(b) if k=='inventory' else compact(b)}
   except Exception as e:out[k]={'error':str(e)[:160]}
 # Keep the complete SKU summary; reduce only unit details and ancillary payloads to stay within the observation limit.
 def enc():return json.dumps(out,ensure_ascii=False,separators=(',',':'))
 while len(enc())>4500:
  non=[k for k in out if k!='inventory']
  if non:out.pop(non[-1]);continue
  b=out.get('inventory',{}).get('body',{});items=b.get('items',[])
  if items:b['items']=items[:max(1,len(items)//2)];b['returned_count']=len(b['items']);continue
  summary=b.get('sku_summary',[])
  if summary:
   for row in summary:row.pop('name',None)
   if len(enc())>4500 and len(summary)>1:b['sku_summary']=summary[:max(1,len(summary)//2)];b['summary_returned_count']=len(b['sku_summary']);b['sku_summary_total_count']=len(summary)
   else:break
  else:break
 return out