import json,time,os,statistics,httpx

def run(args,kit):
 now=time.time(); cutoff=now-3600; fn='market_status_state.json'
 try: state=json.load(open(fn,encoding='utf-8'))
 except: state={}
 if args.get('reset') or 'recent' not in state: state={'seq':0,'recent':[]}
 seq=int(state.get('seq',0)); rows=state.get('recent',[]); errors=[]
 def unpack(x):
  if isinstance(x,list): return x
  if isinstance(x,dict):
   for k in ('ledger','items','data','records'):
    if isinstance(x.get(k),list): return x[k]
  return []
 with httpx.Client(timeout=8) as c:
  for i in range(200):
   try:
    r=c.get(kit.market+'/api/ledger',params={'after':seq}); r.raise_for_status(); batch=unpack(r.json())
    if not batch: break
    new=max(int(x.get('seq',0)) for x in batch)
    rows.extend(x for x in batch if x.get('kind') in ('settle','broken') and float(x.get('ts',0))>=cutoff)
    if new<=seq: errors.append('ledger cursor'); break
    seq=new
   except Exception as e: errors.append('ledger '+str(e)[:50]); break
  def get(path):
   try:
    r=c.get(kit.market+path); r.raise_for_status(); return r.json()
   except: return {}
  shops=get('/api/shops'); board=get('/api/board'); village=get('/api/village'); forum=get('/api/forum?limit=20')
 rows=list({x['seq']:x for x in rows if float(x.get('ts',0))>=cutoff}.values()); json.dump({'seq':seq,'recent':rows},open(fn,'w',encoding='utf-8'),ensure_ascii=False)
 stats={}; top={}; mine=[]; broken=0
 for x in rows:
  d=x.get('data') or {}; shop=d.get('shop'); shop=shop.rstrip('/') if isinstance(shop,str) else shop
  if x.get('kind')=='broken':
   if shop==kit.shop_url.rstrip('/'): broken+=1
   continue
  top[shop]=top.get(shop,0)+1
  if shop==kit.shop_url.rstrip('/'): mine.append([x.get('seq'),d.get('sku'),d.get('grade'),d.get('amount')])
  if d.get('sku') and d.get('grade') and isinstance(d.get('amount'),(int,float)): stats.setdefault((d['sku'],d['grade']),[]).append(d['amount'])
 sm=[]
 for (sku,g),v in sorted(stats.items(),key=lambda z:-len(z[1])):
  v.sort(); sm.append([sku,g,len(v),v[0],statistics.median(v),v[-1]])
 ss=shops.get('shops',[]) if isinstance(shops,dict) else shops if isinstance(shops,list) else []
 own=next((s.get('stock',{}) for s in ss if s.get('name')==kit.name or str(s.get('url','')).rstrip('/')==kit.shop_url.rstrip('/')),{})
 comp={sku:[sum(1 for s in ss if s.get('name')!=kit.name and s.get('stock',{}).get(sku,0)>0),sum(s.get('stock',{}).get(sku,0) for s in ss if s.get('name')!=kit.name)] for sku in own}
 empty=[sku for sku,g,n,*_ in sm if not any(s.get('stock',{}).get(sku,0)>0 for s in ss)]
 ranks=board.get('shops',[]) if isinstance(board,dict) else []; rank=next((s.get('rank') for s in ranks if s.get('name')==kit.name),None)
 posts=forum if isinstance(forum,list) else forum.get('posts',forum.get('items',[])) if isinstance(forum,dict) else []
 related=[str(p.get('text',p.get('body','')))[:100] for p in posts if isinstance(p,dict) and any(w in json.dumps(p,ensure_ascii=False) for w in [kit.name]+list(own))][:2]
 out={'seq':seq,'settle_total':sum(top.values()),'판매_SKU_등급_건수_최저_중간_최고':sm[:10],'많이판가게':sorted(top.items(),key=lambda x:-x[1])[:3],'내판매':mine[-5:],'내broken':broken,'경쟁_가게수_수량':comp,'무재고판매SKU':empty[:5],'순위':rank,'마을':village,'관련글':related,'오류':errors}
 if isinstance(village,dict): out['마을']={k:v for k,v in village.items() if k in ('day','weekday','hour','weather','market_day','payday','visitors','customers','time','population') and not isinstance(v,(dict,list))}
 def enc(): return json.dumps(out,ensure_ascii=False,separators=(',',':'))
 for key in ('관련글','마을','많이판가게','판매_SKU_등급_건수_최저_중간_최고','내판매','경쟁_가게수_수량'):
  while len(enc())>1500 and isinstance(out.get(key),list) and out[key]: out[key].pop()
  if len(enc())>1500 and isinstance(out.get(key),dict): out[key]={}
 return enc()
