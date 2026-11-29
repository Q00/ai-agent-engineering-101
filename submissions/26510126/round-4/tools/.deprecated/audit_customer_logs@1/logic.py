import json,re,httpx,time

def run(args,kit):
 h={'authorization':'Bearer '+kit.token('shop')}
 raw={}
 for url in (kit.market+'/api/inventory',kit.shop_url+'/api/inventory',kit.shop_url+'/api/stock'):
  try:
   r=httpx.get(url,headers=h,timeout=15)
   if r.status_code<300: raw=r.json(); break
  except: pass
 def walk(x):
  if isinstance(x,dict):
   yield x
   for v in x.values(): yield from walk(v)
  elif isinstance(x,list):
   for v in x: yield from walk(v)
 rows=list(walk(raw)); inv=[]
 for x in rows:
  if not isinstance(x,dict): continue
  sku=str(x.get('sku',x.get('item_sku',x.get('product_sku','')))); name=str(x.get('name',x.get('title',x.get('product_name',x.get('item_name',''))))).lower(); uid=x.get('unit',x.get('unit_id',x.get('id')))
  if sku and name and uid: inv.append((sku,name,str(uid)))
 logs=[]
 for path in ('logs/talk.jsonl','/logs/talk.jsonl'):
  try:
   for line in open(path):
    try:
     z=json.loads(line)
     if float(z.get('ts',0))>=1795867200: logs.append(z)
    except: pass
   break
  except: pass
 details=[]; missing=0; wrong=0
 for z in logs:
  text=str(z.get('text',z.get('message',z.get('content','')))); words=re.findall(r'[가-힣A-Za-z]{2,}',text.lower()); found=[(s,n) for s,n,u in inv if any(w in n or n in w for w in words)]
  out=z.get('checkout') or z.get('data',{}).get('checkout') if isinstance(z.get('data',{}),dict) else z.get('checkout')
  if found and not out: missing+=1; details.append({'text':text,'found':[n for s,n in found],'kind':'missing'})
  if out and isinstance(out,dict) and found and str(out.get('sku')) not in [s for s,n in found]: wrong+=1; details.append({'text':text,'found':[s for s,n in found],'checkout':out,'kind':'wrong'})
 result={'since':1795867200,'lines':len(logs),'missing':missing,'wrong':wrong,'details':details}
 open('o11_audit.json','w').write(json.dumps(result,ensure_ascii=False,indent=2)); return result
