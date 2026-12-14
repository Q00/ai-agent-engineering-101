import json,re,httpx,time,math

def run(args,kit):
 h={'authorization':'Bearer '+kit.token('shop')}; base=kit.market
 try:
  r=httpx.get(base+'/api/inventory',headers=h,timeout=10); r.raise_for_status(); units=r.json()['units']
 except Exception as e: return {'error':'inventory unavailable','detail':str(e)}
 ledger=[]; after=0
 try:
  while True:
   r=httpx.get(base+'/api/ledger',params={'after':after},timeout=10); r.raise_for_status(); batch=r.json()
   if isinstance(batch,dict): batch=batch.get('events',batch.get('ledger',[]))
   if not batch: break
   ledger.extend(x for x in batch if x.get('kind')=='settle' and x.get('ts',0)>=time.time()-3600)
   nxt=max(int(x.get('seq',0)) for x in batch)
   if nxt<=after: break
   after=nxt
 except Exception as e: return {'error':'ledger unavailable','detail':str(e)}
 try:
  forum=httpx.get(base+'/api/forum?limit=20',timeout=10).json()
  if isinstance(forum,dict): forum=forum.get('posts',forum.get('items',[]))
 except: forum=[]
 out=[]
 for u in units:
  sku=u.get('sku'); g=str(u.get('grade','')).upper(); cost=int(u.get('cost',0)); item=u.get('name','')
  if not sku or not g: continue
  vals=[]
  for e in ledger:
   d=e.get('data',{})
   if d.get('sku')==sku and str(d.get('grade','')).upper()==g and d.get('amount') and str(d.get('shop','')).rstrip('/')!=kit.shop_url.rstrip('/'):
    vals.append((int(d['amount']),'ledger:'+str(e['seq'])))
  for p in forum if isinstance(forum,list) else []:
   if p.get('role')!='shop' or kit.shop_url.rstrip('/') in json.dumps(p,ensure_ascii=False): continue
   text=str(p.get('text',p.get('body',p.get('content',''))))
   for line in re.split(r'[\n;]',text):
    if sku not in line and (not item or item not in line): continue
    if not re.search(r'(?:'+re.escape(g)+r'\s*등급|등급\s*'+re.escape(g)+r'|'+re.escape(g)+r'급)',line,re.I): continue
    m=re.search(r'([\d,]+)\s*(?:credits|크레딧)',line,re.I)
    if m: vals.append((int(m.group(1).replace(',','')),'forum:'+str(p.get('id',''))))
  floor=math.ceil((cost+710)/.99); best=min(vals) if vals else None
  out.append({'unit':u.get('unit'),'sku':sku,'품목':item,'등급':g,'원가':cost,'하한':floor,'경쟁 최저가':best[0] if best else None,'출처':best[1] if best else None,'가격':max(floor,best[0]-10) if best else floor})
 with open('prices.json','w',encoding='utf-8') as f: json.dump(out,f,ensure_ascii=False,indent=2)
 return {'ok':True,'prices':out}
