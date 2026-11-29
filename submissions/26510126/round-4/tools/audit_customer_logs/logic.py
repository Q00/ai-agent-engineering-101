import json,re,httpx

def toks(s):
 return [x for x in re.findall(r'[가-힣A-Za-z0-9]{2,}',str(s).lower()) if x not in {'상품','실제','재고','가격','등급','확인','조건','오늘','현재','판매','가능','구매','결제','서명','유효','최종','알려','주세요','있나요','있으면','부탁','가족','반찬','신선한','상품명','개별','소비기한','남은','수량','상태','생선','과일','간식','제품','품목','한품목','물건'}]
def run(args,kit):
 h={'authorization':'Bearer '+kit.token('shop')}; raw={}
 for u in (kit.market+'/api/inventory',kit.shop_url+'/api/inventory',kit.shop_url+'/api/stock'):
  try:
   r=httpx.get(u,headers=h,timeout=15)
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
  if isinstance(x,dict):
   sku=str(x.get('sku',x.get('item_sku',x.get('product_sku','')))); name=str(x.get('name',x.get('title',x.get('product_name',x.get('item_name','')))))
   uid=x.get('unit',x.get('unit_id',x.get('id')))
   if sku and name and uid: inv.append((sku,name.lower(),str(uid)))
 logs=[]; since=float(args.get('after',1795867200))
 for p in ('logs/talk.jsonl','/logs/talk.jsonl'):
  try:
   for line in open(p):
    try:
     z=json.loads(line)
     if float(z.get('ts',0))>=since: logs.append(z)
    except: pass
   break
  except: pass
 details=[]; missing=wrong=0
 for z in logs:
  text=str(z.get('text',z.get('message',z.get('content','')))); wt=set(toks(text)); found=[]
  for s,n,u in inv:
   nt=[q for q in toks(n) if len(q)>=2]
   if nt and any(q in wt or q in text.lower() for q in nt): found.append((s,n))
  d=z.get('data',{}); out=z.get('checkout') or (d.get('checkout') if isinstance(d,dict) else None)
  if found and not out: missing+=1; details.append({'text':text,'found':[n for s,n in found],'kind':'missing'})
  if out and isinstance(out,dict) and found and str(out.get('sku','')) not in [s for s,n in found]: wrong+=1; details.append({'text':text,'found':[s for s,n in found],'checkout':out,'kind':'wrong'})
 res={'since':since,'lines':len(logs),'missing':missing,'wrong':wrong,'details':details}
 open('o11_audit.json','w').write(json.dumps(res,ensure_ascii=False,indent=2)); return res
