import json,time,statistics,httpx,os

def run(args,kit):
 now=time.time(); hours=max(1,min(6,float(args.get('hours',3)))); limit=max(1,min(100,int(args.get('limit',20)))); fn='sales_analysis_state.json'
 try:
  with open(fn,encoding='utf-8') as f: state=json.load(f)
 except Exception: state={'seq':0,'rows':[]}
 seq=int(state.get('seq',0)); rows=state.get('rows',[]); errors=[]
 with httpx.Client(timeout=15) as c:
  for _ in range(500):
   try:
    r=c.get(kit.market+'/api/ledger',params={'after':seq}); r.raise_for_status(); v=r.json()
    batch=v if isinstance(v,list) else next((v[k] for k in ('ledger','items','data','records') if isinstance(v.get(k),list)),[])
    if not batch: break
    nxt=max(int(x.get('seq',0)) for x in batch)
    if nxt<=seq: errors.append('cursor stalled'); break
    rows.extend(x for x in batch if x.get('kind')=='settle' and float(x.get('ts',0))>=now-21600); seq=nxt
   except Exception as e: errors.append(str(e)[:100]); break
  try:
   r=c.get(kit.market+'/api/inventory',headers={'authorization':'Bearer '+kit.token('shop')}); r.raise_for_status(); units=r.json().get('units',[])
  except Exception as e: units=[]; errors.append('inventory: '+str(e)[:80])
 rows=list({x['seq']:x for x in rows if float(x.get('ts',0))>=now-21600}.values())
 with open(fn,'w',encoding='utf-8') as f: json.dump({'seq':seq,'rows':rows},f,ensure_ascii=False)
 stock={}
 for u in units:
  key=(u.get('sku'),u.get('grade')); stock[key]=stock.get(key,0)+1
 stats={}; total=0; private=0
 for x in rows:
  if float(x.get('ts',0))<now-hours*3600: continue
  total+=1; d=x.get('data') or {}; sku=d.get('sku'); grade=d.get('grade'); price=d.get('amount')
  if not sku or not grade or not isinstance(price,(int,float)): private+=1; continue
  key=(sku,grade); s=stats.setdefault(key,{'sku':sku,'name':d.get('name'),'grade':grade,'prices':[],'mine':0}); s['prices'].append(price)
  if str(d.get('shop','')).rstrip('/')==kit.shop_url.rstrip('/'): s['mine']+=1
 out=[]
 for key,s in sorted(stats.items(),key=lambda z:-len(z[1]['prices']))[:limit]:
  p=sorted(s['prices']); out.append({'sku':s['sku'],'name':s['name'],'grade':s['grade'],'count':len(p),'min':p[0],'median':statistics.median(p),'max':p[-1],'mine_sold':s['mine'],'stock':stock.get(key,0)})
 return {'hours':hours,'seq':seq,'settlements':total,'unclassified_private':private,'items':out,'errors':errors}
