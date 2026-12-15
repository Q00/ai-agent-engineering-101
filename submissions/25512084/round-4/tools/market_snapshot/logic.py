import httpx,json,time,datetime
PATHS={'catalog':'/api/catalog','demand':'/api/demand','restock':'/api/restock','supply_prices':'/api/supply-prices','inventory':'/api/inventory'}
def compact(v,d=0):
 if d>4:return str(v)[:100]
 if isinstance(v,dict):return {str(k)[:50]:compact(x,d+1) for k,x in list(v.items())[:20]}
 if isinstance(v,list):return [compact(x,d+1) for x in v[:10]]
 return v[:180] if isinstance(v,str) else v
def expires(v):
 try:
  try:
   n=float(v);return n/1000 if n>100000000000 else n
  except (TypeError,ValueError):
   dt=datetime.datetime.fromisoformat(str(v).replace('Z','+00:00'));return (dt if dt.tzinfo else dt.replace(tzinfo=datetime.timezone.utc)).timestamp()
 except (ValueError,TypeError,OverflowError):return None
def inventory(raw,args):
 root=raw.get('body',raw) if isinstance(raw,dict) else raw
 def find(x):
  if isinstance(x,list):return x if all(isinstance(a,dict) for a in x) else None
  if isinstance(x,dict):
   for k in ('units','items','inventory','stock','products','data','body'):
    if k in x:
     y=find(x[k]);
     if y is not None:return y
  return None
 rows=find(root)
 if rows is None:return {'error':'inventory_shape_unrecognized'}
 groups={};now=time.time()
 for u in rows:
  sku=str(u.get('sku') or u.get('product') or u.get('name') or 'unknown');g=groups.setdefault(sku,{'sku':sku,'name':compact(u.get('name') or u.get('product') or sku),'quantity':0})
  try:g['quantity']+=int(u.get('quantity',u.get('qty',1)) or 0)
  except (ValueError,TypeError):g['quantity']+=1
  if u.get('list_price') is not None:g['list_price']=u['list_price']
 matched=[u for u in rows if not args.get('sku') or str(u.get('sku','')).casefold()==str(args['sku']).casefold()];size=max(1,min(50,int(args.get('page_size',20) or 20)));page=max(0,int(args.get('page',0) or 0));offset=max(0,int(args.get('offset',page*size)));details=[]
 for u in matched[offset:offset+size]:
  z={k:compact(u[k]) for k in ('sku','name','product','item','unit','quantity','qty','count','price','list_price','cost','grade','claim','status','expires_at') if k in u};ex=expires(u.get('expires_at'))
  if ex is not None and 0<=ex<1e12:z['remaining_shelf_seconds']=max(0,int(ex-now))
  details.append(z)
 out={k:compact(v) for k,v in root.items() if not isinstance(v,(dict,list))} if isinstance(root,dict) else {};out.update(item_count=len(rows),total_count=len(rows),matched_count=len(matched),offset=offset,page=page,page_size=size,sku_count=len(groups),sku_summary=list(groups.values()),items=details);return out
def run(args,kit):
 base=kit.market.rstrip('/');selected=list(dict.fromkeys(k for k in args.get('items',['inventory','demand','restock','supply_prices']) if k in PATHS));selected.sort(key=lambda k:k!='inventory');out={}
 with httpx.Client(timeout=5) as c:
  for k in selected:
   try:
    h={'authorization':'Bearer '+kit.token('shop')} if k=='inventory' else {};r=c.get(base+PATHS[k],headers=h)
    try:b=r.json()
    except Exception:b={'text':r.text[:400]}
    out[k]={'status':r.status_code,'body':inventory(b,args) if k=='inventory' and r.status_code==200 else compact(b)}
   except Exception as e:out[k]={'error':str(e)[:160]}
 b=out.get('inventory',{}).get('body',{});inv=isinstance(b,dict) and 'matched_count' in b
 def refresh():
  if inv:
   n=len(b['items']);b['returned_count']=n;end=b['offset']+n;b['next_offset']=end if n and end<b['matched_count'] else None;b['summary_returned_count']=len(b['sku_summary'])
 def length():return len(json.dumps(out,ensure_ascii=False,separators=(',',':')).encode('utf-8'))
 refresh()
 while length()>4500:
  others=[k for k in out if k!='inventory' and not out[k].get('omitted')]
  if others and (inv or len(others)>1):
   k=others[-1];out[k]={'status':out[k].get('status'),'omitted':True};continue
  if inv:
   if len(b['items'])>1:b['items'].pop()
   elif any('name' in row for row in b['sku_summary']):
    for row in b['sku_summary']:row.pop('name',None)
   elif b['sku_summary']:b['sku_summary'].pop()
   elif b['items'] and any(k in b['items'][0] for k in ('name','product','item','claim')):
    for k in ('name','product','item','claim'):b['items'][0].pop(k,None)
   else:break
   refresh();continue
  break
 return out